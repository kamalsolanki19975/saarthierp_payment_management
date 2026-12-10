"""Phase 1.3 Frappe-layer tests (MOCKED with the fake frappe module).

Frappe 16.56.0 routes Desk form load (desk/form/load.py:35), REST v1 read_doc (api/v1.py:80), REST v2 read_doc
(api/v2.py:67), frappe.client.get (client.py:108-110), MCP get_document (mcp/tools/documents.py -> v2.read_doc),
print views and frappe.has_permission(doctype, doc=<name>) (__init__.py:664) through frappe.get_doc(doctype, name)
-> controller(doctype, name) -> load_from_db. These tests exercise that common entry point (the controller) for each
route; they prove the guard's logic, NOT Frappe's actual routing (IT-26..IT-28 do that on a real site).
"""

import sys
import unittest

from saarthierp_payment_management import tests  # noqa: F401

frappe = sys.modules["frappe"]

from saarthierp_payment_management.saarthierp_payment_management.doctype.saarthierp_payment_workflow_audit_log.saarthierp_payment_workflow_audit_log import (  # noqa: E402
	SaarthiERPPaymentWorkflowAuditLog as AuditCtl,
)
from saarthierp_payment_management.saarthierp_payment_management.doctype.saarthierp_payment_workflow_state.saarthierp_payment_workflow_state import (  # noqa: E402
	SaarthiERPPaymentWorkflowState as StateCtl,
)
from saarthierp_payment_management import frappe_overrides, permissions  # noqa: E402
from saarthierp_payment_management.constants import (  # noqa: E402
	AUDIT_DOCTYPE,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_VERIFIER,
	STATE_DOCTYPE,
)
from saarthierp_payment_management.tests.test_frappe_layer import Reset  # noqa: E402
from saarthierp_payment_management.workflow import store  # noqa: E402

ROUTES = ("Desk form (desk.form.load.getdoc)", "REST GET /api/resource (v1 read_doc)", "REST v2 read_doc",
	"frappe.client.get", "MCP get_document", "print view")
SECRET_VALUES = ("PE-SECRET-1", "AUD-SECRET-1", "Company A", "Company B", "hidden-reason", "c.a@x")


def perm(user, company):
	return {"user": user, "allow": "Company", "for_value": company, "applicable_for": None, "apply_to_all_doctypes": 1}


class Base13(Reset):
	def setUp(self):
		super().setUp()
		frappe.local.message_log = []
		frappe.db.values.clear()
		frappe._has_permission = lambda *a, **k: True
		frappe._original_calls[:] = []
		# Payment Entry PE-SECRET-1 lives in Company A; its workflow record and one audit event (Company A).
		frappe.db.values[("Payment Entry", "PE-SECRET-1")] = {"company": "Company A", "owner": "c.a@x"}
		frappe.db.values[(STATE_DOCTYPE, "PE-SECRET-1")] = {"payment_entry": "PE-SECRET-1", "company": "Company A",
			"creator": "c.a@x", "stage": "Pending Verification"}
		frappe.db.values[(AUDIT_DOCTYPE, "AUD-SECRET-1")] = {"payment_entry": "PE-SECRET-1",
			"workflow_state": "PE-SECRET-1", "company": "Company A", "reason": "hidden-reason"}
		frappe._user_permissions[:] = [perm("v.a@x", "Company A"), perm("v.b@x", "Company B"),
			perm("v.ab@x", "Company A"), perm("v.ab@x", "Company B"), perm("c.a@x", "Company A"), perm("c2.a@x", "Company A")]
		frappe._roles.update({"v.a@x": [ROLE_VERIFIER], "v.b@x": [ROLE_APPROVER], "v.ab@x": [ROLE_VERIFIER],
			"c.a@x": [ROLE_CREATOR], "c2.a@x": [ROLE_CREATOR], "sm.none@x": ["System Manager"],
			"Administrator": ["Administrator", "System Manager", ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER]})

	def read(self, ctl, doctype, name, user):
		frappe.session.user = user
		return ctl(doctype, name)

	def assert_denied_without_leak(self, ctl, doctype, name, user):
		frappe.local.message_log = []
		with self.assertRaises(frappe.DoesNotExistError) as ctx:
			self.read(ctl, doctype, name, user)
		text = str(ctx.exception) + " " + " ".join(map(str, frappe.local.message_log))
		for secret in SECRET_VALUES + (name,):
			self.assertNotIn(secret, text, f"leaked {secret!r}")
		self.assertEqual(ctx.exception.doctype, doctype)
		return text


class TestAdministratorAllowedAndGuestDenied(Base13):
	"""Administrator has full read access across companies; Guest remains refused without leaks."""

	def setUp(self):
		super().setUp()
		orig = frappe.get_all
		frappe.get_all = lambda dt, **kw: ["Company A"] if dt == "Company" else orig(dt, **kw)
		self.addCleanup(setattr, frappe, "get_all", orig)

	def test_admin_single_record_reads_allowed_on_every_route(self):
		for route in ROUTES:
			with self.subTest(route=route):
				self.assertEqual(self.read(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "Administrator").company, "Company A")
				self.assertEqual(self.read(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "Administrator").reason,
					"hidden-reason")

	def test_admin_lists_reports_exports_scoped_to_companies(self):
		self.assertIn("('Company A')", permissions.state_query_conditions("Administrator"))
		self.assertIn("('Company A')", permissions.audit_query_conditions("Administrator"))

	def test_admin_link_and_search_endpoints_run_standard_search_and_block_custom_query(self):
		frappe.session.user = "Administrator"
		for dt in (STATE_DOCTYPE, AUDIT_DOCTYPE):
			self.assertEqual(frappe_overrides.search_link(dt, "PE"), ["ORIGINAL"])
			self.assertEqual(frappe_overrides.search_widget(dt, "PE"), ["ORIGINAL"])
			self.assertEqual(frappe_overrides.search_link(dt, "PE", query="custom.q"), [])
		frappe.session.user = "Guest"
		for dt in (STATE_DOCTYPE, AUDIT_DOCTYPE):
			self.assertEqual(frappe_overrides.search_link(dt, "PE"), [])
			self.assertEqual(frappe_overrides.search_widget(dt, "PE"), [])
			self.assertEqual(frappe_overrides.validate_link_and_fetch(dt, "PE-SECRET-1"), {})

	def test_admin_has_permission_hook_allows_and_guest_denies(self):
		doc = frappe._dict(doctype=STATE_DOCTYPE, payment_entry="PE-SECRET-1", company="Company A")
		self.assertTrue(permissions.has_permission(doc, "read", "Administrator"))
		self.assertFalse(permissions.has_permission(doc, "read", "Guest"))

	def test_guest_and_unauthenticated_denied(self):
		for user in ("Guest", None, ""):
			self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", user)
			self.assert_denied_without_leak(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", user)
			self.assertEqual(permissions.state_query_conditions(user or "Guest"), "1=0")


class TestCompanyAccessOnLoad(Base13):
	def test_company_a_user_reads_company_a_records(self):
		self.assertEqual(self.read(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.a@x").company, "Company A")
		self.assertEqual(self.read(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "v.a@x").reason, "hidden-reason")

	def test_company_b_user_denied_company_a_records(self):
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.b@x")
		self.assert_denied_without_leak(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "v.b@x")

	def test_system_manager_without_company_permission_denied(self):
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "sm.none@x")

	def test_creator_only_reads_own_payments_only(self):
		self.read(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "c.a@x")
		self.read(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "c.a@x")
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "c2.a@x")
		self.assert_denied_without_leak(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "c2.a@x")

	def test_payment_entry_read_permission_required(self):
		frappe._has_permission = lambda *a, **k: False
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.a@x")

	def test_engine_writer_context_and_framework_maintenance_allowed(self):
		frappe.session.user = "Administrator"
		with store._writer():
			StateCtl(STATE_DOCTYPE, "PE-SECRET-1")
		frappe.flags.in_migrate = True
		try:
			StateCtl(STATE_DOCTYPE, "PE-SECRET-1")
		finally:
			frappe.flags.in_migrate = False


class TestLiveCompanyForWorkflowState(Base13):
	"""Correction B / IT-29 (mocked): PE moved A -> B without hooks; the stored record still says Company A."""

	def setUp(self):
		super().setUp()
		frappe.db.values[("Payment Entry", "PE-SECRET-1")]["company"] = "Company B"

	def test_stale_company_user_denied_live_company_user_allowed(self):
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.a@x")
		self.assertEqual(self.read(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.b@x").payment_entry, "PE-SECRET-1")

	def test_hook_uses_live_company(self):
		doc = frappe._dict(doctype=STATE_DOCTYPE, payment_entry="PE-SECRET-1", company="Company A")
		self.assertFalse(permissions.has_permission(doc, "read", "v.a@x"))
		self.assertTrue(permissions.has_permission(doc, "read", "v.b@x"))

	def test_list_condition_uses_live_payment_entry_company(self):
		cond = permissions.state_query_conditions("v.b@x")
		self.assertIn("`tabPayment Entry`", cond)
		self.assertIn("'Company B'", cond)
		self.assertNotIn("`tabSaarthiERP Payment Workflow State`.`company`", cond)

	def test_missing_or_companyless_payment_entry_denied(self):
		frappe.db.values[("Payment Entry", "PE-SECRET-1")]["company"] = None
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.b@x")
		del frappe.db.values[("Payment Entry", "PE-SECRET-1")]
		self.assert_denied_without_leak(StateCtl, STATE_DOCTYPE, "PE-SECRET-1", "v.b@x")

	def test_historical_audit_event_keeps_event_time_company(self):
		"""The Company A event stays readable for Company A and hidden from Company B (OWN-D-06)."""
		self.read(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "v.a@x")
		self.assert_denied_without_leak(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "v.b@x")
		self.read(AuditCtl, AUDIT_DOCTYPE, "AUD-SECRET-1", "v.ab@x")
		self.assertIn("`company` in ('Company A')", permissions.audit_query_conditions("v.a@x"))


class TestQueryConditions(Base13):
	def test_creator_only_restriction_in_lists(self):
		cond = permissions.state_query_conditions("c.a@x")
		self.assertIn("`creator` = 'c.a@x'", cond)
		self.assertIn("where `creator` = 'c.a@x'", permissions.audit_query_conditions("c.a@x"))

	def test_condition_values_are_escaped(self):
		"""S608 justification: hostile company names / user ids cannot break out of the SQL string."""
		evil_company, evil_user = "A') or 1=1 -- ", "x' or '1'='1"
		cond = permissions.live_company_condition({evil_company}, frappe.db.escape)
		self.assertIn("'A\\') or 1=1 -- '", cond)
		self.assertNotIn("in ('A') or 1=1", cond)
		self.assertIn("'x\\' or \\'1\\'=\\'1'", permissions.creator_condition(AUDIT_DOCTYPE, evil_user, frappe.db.escape))

	def test_no_payment_entry_permission_means_empty_state_list(self):
		frappe._has_permission = lambda *a, **k: False
		self.assertEqual(permissions.state_query_conditions("v.a@x"), "1=0")


class TestOverridesScopedToSaarthiERP(Base13):
	"""Five whitelisted-method overrides: SaarthiERP DocTypes removed/blocked, everything else delegated unchanged."""

	def test_linked_with_get_hides_saarthierp_links_and_counts(self):
		frappe.session.user = "v.a@x"
		frappe._linked_doctypes = {STATE_DOCTYPE: {"fieldname": ["payment_entry"]},
			AUDIT_DOCTYPE: {"fieldname": ["payment_entry"]}, "Journal Entry": {"fieldname": ["x"]}}
		frappe_overrides.linked_with_get("Payment Entry", "PE-SECRET-1")
		name, args, kwargs = frappe._original_calls[-1]
		self.assertEqual(set(kwargs["linkinfo"]), {"Journal Entry"})

	def test_open_count_drops_saarthierp_items(self):
		frappe_overrides.get_open_count("Payment Entry", "PE-SECRET-1", [STATE_DOCTYPE, AUDIT_DOCTYPE, "Journal Entry"])
		self.assertEqual(frappe._original_calls[-1][1][2], ["Journal Entry"])
		frappe._dashboard_transactions = [{"items": [AUDIT_DOCTYPE, "Payment Request"]}]
		frappe_overrides.get_open_count("Payment Entry", "PE-SECRET-1")
		self.assertEqual(frappe._original_calls[-1][1][2], ["Payment Request"])

	def test_dashboard_chart_on_saarthierp_doctypes_refused(self):
		frappe.session.user = "v.a@x"
		with self.assertRaises(frappe.PermissionError):
			frappe_overrides.dashboard_chart_get(chart={"document_type": AUDIT_DOCTYPE, "type": "Heatmap"})
		frappe.db.values[("Dashboard Chart", "C1")] = {"document_type": STATE_DOCTYPE}
		with self.assertRaises(frappe.PermissionError):
			frappe_overrides.dashboard_chart_get(chart_name="C1")
		self.assertEqual(frappe._original_calls, [])
		frappe_overrides.dashboard_chart_get(chart={"document_type": "Sales Invoice"})
		self.assertEqual(frappe._original_calls[-1][0], "dashboard_chart.get")

	def test_custom_query_refused_for_saarthierp_search(self):
		frappe.session.user = "v.a@x"
		q = "some.whitelisted.query"
		self.assertEqual(frappe_overrides.search_link(STATE_DOCTYPE, "x", q), [])
		self.assertEqual(frappe_overrides.search_widget(AUDIT_DOCTYPE, "x", query=q), [])
		self.assertEqual(frappe_overrides.validate_link_and_fetch(STATE_DOCTYPE, "PE-SECRET-1", None, q), {})
		self.assertEqual(frappe._original_calls, [])

	def test_standard_search_for_authorised_user_delegates_scoped(self):
		frappe.session.user = "v.a@x"
		frappe_overrides.search_link(STATE_DOCTYPE, "PE", None, None, 10, None, None, True)
		name, args, kwargs = frappe._original_calls[-1]
		self.assertEqual(name, "search_link")
		self.assertEqual(len(args), 7)  # positional ignore_user_permissions dropped for SaarthiERP DocTypes

	def test_other_doctypes_unchanged(self):
		frappe.session.user = "Administrator"
		self.assertEqual(frappe_overrides.search_link("Customer", "a", "q.custom"), ["ORIGINAL"])
		self.assertEqual(frappe_overrides.search_widget("Customer", "a"), ["ORIGINAL"])
		self.assertEqual(frappe_overrides.validate_link_and_fetch("Customer", "C1", None, "q"), {"name": "ORIGINAL"})
		self.assertEqual(frappe_overrides.get_open_count("Customer", "C1", ["Sales Invoice"]), {"count": "ORIGINAL"})
		self.assertEqual(frappe._original_calls[0][1], ("Customer", "a", "q.custom"))

	def test_rpc_command_is_not_forwarded_to_frappe_originals(self):
		frappe.session.user = "Administrator"
		frappe_overrides.search_link("DocType", "", cmd="frappe.desk.search.search_link")
		self.assertNotIn("cmd", frappe._original_calls[-1][2])
		frappe_overrides.search_widget("DocType", "", cmd="frappe.desk.search.search_widget")
		self.assertNotIn("cmd", frappe._original_calls[-1][2])
		frappe_overrides.dashboard_chart_get(chart={"document_type": "Sales Invoice"},
			cmd="frappe.desk.doctype.dashboard_chart.dashboard_chart.get")
		self.assertNotIn("cmd", frappe._original_calls[-1][2])
		frappe_overrides.validate_link_and_fetch("DocType", "Payment Entry",
			cmd="frappe.client.validate_link_and_fetch")
		self.assertNotIn("cmd", frappe._original_calls[-1][2])


class TestRealtimeSuppressed(Base13):
	def test_engine_writes_do_not_broadcast(self):
		seen = []

		class Doc:
			def __init__(self):
				self.flags = frappe._dict()

			def insert(self, **kw):
				seen.append(self.flags.notify_update)
		frappe._doc_factory = lambda data: Doc()
		try:
			store.FrappeStore().insert_audit({"idempotency_key": None})
			store.FrappeStore().save_state({"payment_entry": "PE-X"}, True)
		finally:
			frappe._doc_factory = lambda data: sys.modules["frappe.model.document"].Document(data)
		self.assertEqual(seen, [False, False])


if __name__ == "__main__":
	unittest.main()
