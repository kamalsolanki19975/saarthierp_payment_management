"""Phase 1.6: portal entry, home-button boot flag, portal API enforcement, adoption, uninstall guard.

Kinds: pure unit (access rules, schema comparison) and mocked Frappe (fake frappe module; engine calls patched where
the test is about the portal layer). NOT real Frappe / database tests.
"""

import unittest

from saarthierp_payment_management import tests  # noqa: F401

import frappe  # the fake module installed by tests/__init__.py

from saarthierp_payment_management import access, adoption, boot, install, portal
from saarthierp_payment_management.constants import (
	AUDIT_DOCTYPE,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_PLATFORM_SUPER_ADMIN,
	ROLE_VERIFIER,
	STATE_DOCTYPE,
)
from saarthierp_payment_management.tests.test_frappe_layer import Reset
from saarthierp_payment_management.workflow import engine, errors
from saarthierp_payment_management.workflow import states as S

ALL_ROLES = [ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER, ROLE_PLATFORM_SUPER_ADMIN, "System Manager"]


class Patch:
	"""Set attributes on a module for one test and restore (or delete) them afterwards."""

	def __init__(self, test):
		self.saved = []
		test.addCleanup(self.restore)

	def set(self, obj, name, value):
		self.saved.append((obj, name, getattr(obj, name, Patch), hasattr(obj, name)))
		setattr(obj, name, value)

	def restore(self):
		for obj, name, old, had in reversed(self.saved):
			if had:
				setattr(obj, name, old)
			else:
				delattr(obj, name)


def user(name, roles, user_type="System User", enabled=1):
	frappe.db.values[("User", name)] = {"user_type": user_type, "enabled": enabled}
	frappe._roles[name] = list(roles)


class World(Reset):
	def setUp(self):
		super().setUp()
		frappe.db.values.clear()
		self.p = Patch(self)
		self.p.set(frappe, "utils", type("U", (), {"get_fullname": staticmethod(lambda u=None: f"Full {u}")}))
		self.get_list_calls = []
		self.headers = {}

		def get_list(doctype, filters=None, fields=None, **kw):
			self.get_list_calls.append((doctype, filters, kw))
			if doctype == "Payment Entry":
				names = (filters or {}).get("name", [None, []])[1] if isinstance((filters or {}).get("name"), list) else None
				if names is not None:
					return [frappe._dict(self.headers[n]) for n in names if n in self.headers]
			return []

		self.p.set(frappe, "get_list", get_list)
		user("admin.like@example.invalid", [])
		user("Administrator", ALL_ROLES)  # Administrator holds every role in Frappe
		user("creator@example.invalid", [ROLE_CREATOR])
		user("verifier@example.invalid", [ROLE_VERIFIER])
		user("approver@example.invalid", [ROLE_APPROVER])
		user("super@example.invalid", [ROLE_PLATFORM_SUPER_ADMIN])
		user("sysman@example.invalid", ["System Manager", "Accounts Manager", "Verify", "Verify 2", "Verify PI"])
		user("website@example.invalid", [ROLE_CREATOR], user_type="Website User")
		user("disabled@example.invalid", [ROLE_APPROVER], enabled=0)

	def as_user(self, name):
		frappe.session.user = name

	def assert_denied(self, result):
		self.assertEqual(result["ok"], False)
		self.assertEqual(result["error"]["code"], "ACCESS_DENIED")
		self.assertEqual(frappe.local.response.get("http_status_code"), 403)
		self.assertNotIn("items", result)


# ---------------------------------------------------------------- access rules (pure)

class TestPortalAccessRules(unittest.TestCase):
	def ids(self, d):
		return [v["id"] for v in d["views"]]

	def test_guest_refused_and_administrator_allowed_even_with_every_role(self):
		for u in ("Guest", None, ""):
			self.assertIsNone(access.portal_access(u, "System User", 1, ALL_ROLES), u)
		d = access.portal_access("Administrator", "System User", 1, ALL_ROLES)
		self.assertIsNotNone(d)
		self.assertTrue(d["payment_access"])
		self.assertTrue(d["super_admin"])

	def test_non_system_or_disabled_refused(self):
		self.assertIsNone(access.portal_access("w@x", "Website User", 1, [ROLE_CREATOR]))
		self.assertIsNone(access.portal_access("d@x", "System User", 0, [ROLE_APPROVER]))

	def test_generic_roles_never_admit(self):
		roles = ["System Manager", "Accounts Manager", "Accounts User", "Verify", "Verify 2", "Verify PI"]
		self.assertIsNone(access.portal_access("u@x", "System User", 1, roles))

	def test_views_per_role(self):
		self.assertEqual(self.ids(access.portal_access("c@x", "System User", 1, [ROLE_CREATOR])),
			["dashboard", "create", "rejected", "history"])
		self.assertEqual(self.ids(access.portal_access("v@x", "System User", 1, [ROLE_VERIFIER])),
			["dashboard", "verification", "rejected", "history"])
		self.assertEqual(self.ids(access.portal_access("a@x", "System User", 1, [ROLE_APPROVER])),
			["dashboard", "approval", "rejected", "history"])

	def test_super_admin_gets_role_view_only_and_no_payment_access(self):
		d = access.portal_access("s@x", "System User", 1, [ROLE_PLATFORM_SUPER_ADMIN])
		self.assertEqual(self.ids(d), ["roles"])
		self.assertFalse(d["payment_access"])
		self.assertTrue(d["super_admin"])

	def test_views_are_unique(self):
		d = access.portal_access("x@x", "System User", 1, ALL_ROLES)
		self.assertEqual(len(self.ids(d)), len(set(self.ids(d))))


# ---------------------------------------------------------------- boot flag (home button)

class TestBootFlag(World):
	def boot_for(self, name):
		self.as_user(name)
		info = {}
		boot.extend_bootinfo(info)
		return info.get(boot.BOOT_KEY)

	def test_flag_only_for_admitted_users(self):
		for name in ("Administrator", "creator@example.invalid", "verifier@example.invalid",
			"approver@example.invalid", "super@example.invalid"):
			entry = self.boot_for(name)
			self.assertEqual(entry, {"route": "/payment-management", "page": "payment-management",
				"label": "SaarthiERP Payments"}, name)
		for name in ("Guest", "sysman@example.invalid", "website@example.invalid",
			"disabled@example.invalid", "admin.like@example.invalid"):
			self.assertIsNone(self.boot_for(name), name)

	def test_boot_never_raises(self):
		def broken(*a, **k):
			raise RuntimeError("db down")

		self.p.set(access, "current_access", broken)
		info = {}
		boot.extend_bootinfo(info)  # must not raise: Desk always boots
		self.assertNotIn(boot.BOOT_KEY, info)
		self.assertIn("SaarthiERP Payment Management: boot entry failed", frappe._error_logs)

	def test_apps_screen_permission(self):
		self.as_user("approver@example.invalid")
		self.assertTrue(access.has_app_permission())
		self.as_user("Administrator")
		self.assertTrue(access.has_app_permission())
		self.as_user("Guest")
		self.assertFalse(access.has_app_permission())


# ---------------------------------------------------------------- portal API enforcement

class TestPortalEntry(World):
	def test_context_refused_for_unauthorised(self):
		for name in ("Guest", "sysman@example.invalid", "website@example.invalid",
			"disabled@example.invalid", "admin.like@example.invalid"):
			frappe.local.response = frappe._dict()
			self.as_user(name)
			self.assert_denied(portal.get_portal_context())

	def test_context_for_creator_has_no_payment_data(self):
		self.as_user("creator@example.invalid")
		r = portal.get_portal_context()
		self.assertTrue(r["ok"])
		self.assertEqual(set(r), {"ok", "user", "full_name", "roles", "views", "payment_access", "super_admin",
			"financial_writes_enabled", "home_route", "new_payment_route"})
		self.assertFalse(r["financial_writes_enabled"])  # default OFF
		self.assertEqual(r["home_route"], "/desk")

	def test_every_endpoint_allows_administrator_and_refuses_guest(self):
		self.as_user("Administrator")
		ctx = portal.get_portal_context()
		self.assertTrue(ctx["ok"])
		self.assertTrue(ctx["payment_access"])
		self.assertTrue(ctx["super_admin"])
		self.assertTrue(portal.get_role_overview()["ok"])

		self.as_user("Guest")
		calls = [portal.get_dashboard, portal.get_role_overview, portal.list_my_payments,
			lambda: portal.list_payments("history"), lambda: portal.get_payment("PE-1")]
		for call in calls:
			frappe.local.response = frappe._dict()
			self.assert_denied(call())

	def test_view_specific_roles_enforced_on_server(self):
		self.as_user("creator@example.invalid")
		self.assert_denied(portal.list_payments("verification"))
		frappe.local.response = frappe._dict()
		self.assert_denied(portal.list_payments("approval"))
		frappe.local.response = frappe._dict()
		self.assert_denied(portal.get_role_overview())
		self.as_user("verifier@example.invalid")
		frappe.local.response = frappe._dict()
		self.assert_denied(portal.list_my_payments())  # Payment Creation is Creator-only

	def test_super_admin_gets_no_payment_records(self):
		self.as_user("super@example.invalid")
		for call in (portal.get_dashboard, portal.list_my_payments, lambda: portal.list_payments("history"),
			lambda: portal.list_payments("rejected"), lambda: portal.get_payment("PE-1")):
			frappe.local.response = frappe._dict()
			self.assert_denied(call())

	def test_unknown_view_rejected(self):
		self.as_user("approver@example.invalid")
		r = portal.list_payments("everything")
		self.assertFalse(r["ok"])
		self.assertEqual(r["error"]["code"], "INVALID_INPUT")


class TestPortalLists(World):
	def setUp(self):
		super().setUp()
		self.calls = []

		def fake_list(store, actor, stage=None, limit=20, start=0, submission_status=None):
			self.calls.append((actor, stage, limit, start))
			return [{"payment_entry": f"PE-{i}", "stage": stage or S.PENDING_VERIFICATION, "creator": "c@x"}
				for i in range(start, start + min(limit, self.available - start))]

		self.available = 3
		self.p.set(engine, "list_workflows", fake_list)
		self.headers = {f"PE-{i}": {"name": f"PE-{i}", "party_name": f"Supplier {i}", "paid_amount": 10 * i}
			for i in range(100)}

	def test_view_maps_to_stage_through_engine(self):
		self.as_user("approver@example.invalid")
		r = portal.list_payments("approval")
		self.assertTrue(r["ok"])
		self.assertEqual(self.calls, [("approver@example.invalid", S.PENDING_APPROVAL, 21, 0)])
		self.assertEqual([i["payment_entry"] for i in r["items"]], ["PE-0", "PE-1", "PE-2"])
		self.assertFalse(r["has_more"])
		self.assertNotIn("total", r)  # no counts of anything

	def test_has_more_and_paging_clamped(self):
		self.available = 100
		self.as_user("verifier@example.invalid")
		r = portal.list_payments("history", start=-5, limit=999)
		self.assertEqual(self.calls[-1], ("verifier@example.invalid", None, 51, 0))  # limit clamped to 50, start >= 0
		self.assertEqual(len(r["items"]), 50)
		self.assertTrue(r["has_more"])

	def test_rows_without_permitted_header_are_dropped(self):
		del self.headers["PE-1"]
		self.as_user("verifier@example.invalid")
		r = portal.list_payments("verification")
		self.assertEqual([i["payment_entry"] for i in r["items"]], ["PE-0", "PE-2"])
		(doctype, _filters, _kw) = self.get_list_calls[-1]
		self.assertEqual(doctype, "Payment Entry")  # permission-scoped list API, not get_all

	def test_history_stage_validated(self):
		self.as_user("verifier@example.invalid")
		r = portal.list_payments("history", stage="Nonsense")
		self.assertEqual(r["error"]["code"], "INVALID_INPUT")
		r = portal.list_payments("history", stage=S.REJECTED)
		self.assertEqual(self.calls[-1][1], S.REJECTED)

	def test_dashboard_returned_section_shows_only_own(self):
		user("both@example.invalid", [ROLE_CREATOR, ROLE_VERIFIER])
		self.as_user("both@example.invalid")
		r = portal.get_dashboard()
		returned = next(s for s in r["sections"] if s["key"] == "returned")
		self.assertEqual(returned["items"], [])  # rows belong to creator c@x, not to this user


class TestPortalPaymentDetail(World):
	def test_engine_not_found_is_returned_without_reading_the_payment(self):
		def nf(*a, **k):
			raise errors.NotFound("Payment not found.")

		self.p.set(engine, "get_workflow", nf)
		self.p.set(frappe, "get_doc", lambda *a, **k: self.fail("Payment Entry must not be loaded"))
		self.as_user("verifier@example.invalid")
		r = portal.get_payment("PE-OTHER-COMPANY")
		self.assertEqual(r["error"]["code"], "NOT_FOUND")
		self.assertEqual(frappe.local.response["http_status_code"], 404)

	def test_draft_submit_action_only_for_owner_creator_in_scope(self):
		doc = frappe._dict(owner="creator@example.invalid", docstatus=0, payment_type="Pay", party_type="Supplier")
		wf = {"stage": S.DRAFT, "version": 0, "allowed_actions": []}
		self.assertEqual(portal._allowed_actions(wf, "creator@example.invalid", {ROLE_CREATOR}, doc),
			[S.SUBMIT_FOR_VERIFICATION])
		self.assertEqual(portal._allowed_actions(wf, "other@example.invalid", {ROLE_CREATOR}, doc), [])
		self.assertEqual(portal._allowed_actions(wf, "creator@example.invalid", {ROLE_VERIFIER}, doc), [])
		receipt = frappe._dict(doc, payment_type="Receive", party_type="Customer")
		self.assertEqual(portal._allowed_actions(wf, "creator@example.invalid", {ROLE_CREATOR}, receipt), [])
		started = {"stage": S.DRAFT, "version": 2, "allowed_actions": []}
		self.assertEqual(portal._allowed_actions(started, "creator@example.invalid", {ROLE_CREATOR}, doc), [])


class TestRoleOverview(World):
	def test_only_super_admin_and_never_standard_users(self):
		holders = {ROLE_CREATOR: ["creator@example.invalid", "Administrator"]}

		def get_all(doctype, filters=None, fields=None, pluck=None, **kw):
			if doctype == "Has Role":
				return holders.get(filters["role"], [])
			if doctype == "User":
				return [frappe._dict(name=n, full_name=n) for n in filters["name"][1] if n]
			return []

		self.p.set(frappe, "get_all", get_all)
		self.as_user("super@example.invalid")
		r = portal.get_role_overview()
		self.assertTrue(r["ok"])
		creators = next(x for x in r["roles"] if x["role"] == ROLE_CREATOR)
		self.assertEqual([u["name"] for u in creators["users"]], ["creator@example.invalid"])
		self.assertEqual(r["manage_route"], "/desk/user")


# ---------------------------------------------------------------- adoption of existing DocTypes

class TestAdoptionRules(unittest.TestCase):
	def app(self):
		return adoption.app_definition(STATE_DOCTYPE)

	def db_view(self, app_def):
		return ({k: app_def.get(k) for k in adoption.COMPARED_DOCTYPE_PROPS},
			[{"fieldname": f["fieldname"], **{p: f.get(p) for p in adoption.COMPARED_FIELD_PROPS}}
				for f in app_def["fields"] if f.get("fieldname")])

	def test_identical_schema_compatible(self):
		for name in adoption.DOCTYPES:
			d = adoption.app_definition(name)
			self.assertEqual(adoption.compare_schema(*self.db_view(d), d), [])

	def test_db_zero_equals_json_missing(self):
		d = self.app()
		dt, fields = self.db_view(d)
		for f in fields:
			for p in adoption.COMPARED_FIELD_PROPS:
				if f[p] is None:
					f[p] = 0 if p == "unique" else ""
		self.assertEqual(adoption.compare_schema(dt, fields, d), [])

	def test_removed_or_retyped_field_refused(self):
		d = self.app()
		dt, fields = self.db_view(d)
		extra = [*fields, {"fieldname": "legacy_note", "fieldtype": "Data", "options": None, "unique": 0}]
		self.assertTrue(any("legacy_note" in p for p in adoption.compare_schema(dt, extra, d)))
		retyped = [dict(f, fieldtype="Int") if f["fieldname"] == "stage" else f for f in fields]
		self.assertTrue(any("stage" in p for p in adoption.compare_schema(dt, retyped, d)))
		self.assertTrue(adoption.compare_schema(dict(dt, autoname="hash"), fields, d))

	def test_additive_app_field_allowed(self):
		d = self.app()
		dt, fields = self.db_view(d)
		self.assertEqual(adoption.compare_schema(dt, fields[:-1], d), [])

	def test_plan(self):
		self.assertEqual(adoption.plan(STATE_DOCTYPE, None, [], False), "absent")
		self.assertEqual(adoption.plan(STATE_DOCTYPE, adoption.TARGET_MODULE, ["x"], True), "owned")
		self.assertEqual(adoption.plan(STATE_DOCTYPE, "Amba Garments", [], False), "adopt")
		for module, problems, ships in (("Accounts", [], False), ("Amba Garments", [], True),
			("Amba Garments", ["field x"], False)):
			with self.assertRaises(adoption.AdoptionRefused):
				adoption.plan(STATE_DOCTYPE, module, problems, ships)


class TestAdoptionRun(World):
	def setUp(self):
		super().setUp()
		self.set_calls = []
		self.p.set(frappe.db, "set_value", lambda *a, **k: self.set_calls.append(a))
		self.p.set(frappe.db, "table_exists", lambda dt: True)
		self.p.set(frappe, "get_installed_apps", lambda: ["frappe", "erpnext", "saarthierp_payment_management"])
		self.p.set(frappe, "get_module_path", lambda m: "/nonexistent")
		self.defs = {name: adoption.app_definition(name) for name in adoption.DOCTYPES}

		def get_all(doctype, filters=None, fields=None, **kw):
			if doctype == "DocField":
				d = self.defs[filters["parent"]]
				return [frappe._dict({"fieldname": f["fieldname"], **{p: f.get(p) for p in adoption.COMPARED_FIELD_PROPS}})
					for f in d["fields"] if f.get("fieldname")]
			return []

		self.p.set(frappe, "get_all", get_all)

	def module(self, name, value):
		frappe.db.values[("DocType", name)] = {"module": value, **{p: self.defs[name].get(p)
			for p in adoption.COMPARED_DOCTYPE_PROPS}}

	def test_fresh_site_noop(self):
		report = adoption.adopt_existing_doctypes()
		self.assertEqual({v["decision"] for v in report.values()}, {"absent"})
		self.assertEqual(self.set_calls, [])

	def test_adopt_then_idempotent(self):
		for name in adoption.DOCTYPES:
			self.module(name, "Amba Garments")
		frappe.db.values[("Module Def", "Amba Garments")] = {"app_name": "amba_garments"}
		report = adoption.adopt_existing_doctypes()
		self.assertEqual({v["decision"] for v in report.values()}, {"adopt"})
		self.assertEqual(sorted(self.set_calls), sorted(("DocType", n, "module", adoption.TARGET_MODULE)
			for n in adoption.DOCTYPES))
		for name in adoption.DOCTYPES:
			self.module(name, adoption.TARGET_MODULE)
		self.set_calls.clear()
		report = adoption.adopt_existing_doctypes()
		self.assertEqual({v["decision"] for v in report.values()}, {"owned"})
		self.assertEqual(self.set_calls, [])

	def test_dry_run_changes_nothing(self):
		for name in adoption.DOCTYPES:
			self.module(name, "Amba Garments")
		adoption.adopt_existing_doctypes(dry_run=True)
		self.assertEqual(self.set_calls, [])

	def test_refusal_changes_nothing_for_either_doctype(self):
		self.module(STATE_DOCTYPE, "Amba Garments")
		self.module(AUDIT_DOCTYPE, "Some Other Module")
		with self.assertRaises(frappe.ValidationError):
			adoption.adopt_existing_doctypes()
		self.assertEqual(self.set_calls, [])

	def test_refused_while_previous_app_still_ships_the_files(self):
		import os
		import tempfile

		tmp = tempfile.mkdtemp()
		folder = os.path.join(tmp, "doctype", adoption.scrub(STATE_DOCTYPE))
		os.makedirs(folder)
		open(os.path.join(folder, adoption.scrub(STATE_DOCTYPE) + ".json"), "w").close()
		self.p.set(frappe, "get_installed_apps", lambda: ["frappe", "erpnext", "amba_garments"])
		self.p.set(frappe, "get_module_path", lambda m: tmp)
		frappe.db.values[("Module Def", "Amba Garments")] = {"app_name": "amba_garments"}
		self.module(STATE_DOCTYPE, "Amba Garments")
		with self.assertRaises(frappe.ValidationError):
			adoption.adopt_existing_doctypes()
		self.assertEqual(self.set_calls, [])


class TestUninstallGuard(World):
	def setUp(self):
		super().setUp()
		self.p.set(frappe.db, "table_exists", lambda dt: True)

	def test_refused_while_records_exist(self):
		frappe.db.rows[AUDIT_DOCTYPE] = [{"name": "A-1"}]
		with self.assertRaises(frappe.ValidationError):
			install.before_uninstall()
		frappe.db.rows.pop(AUDIT_DOCTYPE)

	def test_allowed_when_empty_or_explicitly_allowed(self):
		install.before_uninstall()  # no records
		frappe.db.rows[STATE_DOCTYPE] = [{"name": "PE-1"}]
		frappe.conf[install.CONFIG_ALLOW_UNINSTALL_WITH_DATA] = 1
		install.before_uninstall()
		frappe.conf[install.CONFIG_ALLOW_UNINSTALL_WITH_DATA] = "yes"  # not a strict true: still refused
		with self.assertRaises(frappe.ValidationError):
			install.before_uninstall()
		frappe.db.rows.pop(STATE_DOCTYPE)


class TestOverridePrecedence(World):
	def test_install_refused_when_another_app_wins(self):
		from saarthierp_payment_management.frappe_overrides import OVERRIDES

		winner = dict(OVERRIDES)
		self.p.set(frappe, "override_whitelisted_method", lambda m: winner.get(m, m))
		self.p.set(install.setup, "ensure_roles", lambda: [])
		self.assertEqual(install.override_conflicts(), {})
		install.after_install()  # no conflict: completes
		winner["frappe.desk.search.search_link"] = "other_app.search.search_link"
		self.assertEqual(install.override_conflicts(), {"frappe.desk.search.search_link": "other_app.search.search_link"})
		with self.assertRaises(frappe.ValidationError):
			install.after_install()
		install.after_migrate()  # never raises; logs instead
		self.assertIn("SaarthiERP Payment Management: override conflict", frappe._error_logs)

