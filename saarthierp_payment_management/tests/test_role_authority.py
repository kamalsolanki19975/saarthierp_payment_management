"""Role authority (owner decisions D-01 / D-02, audit F-01 / F-04 / F-12). Pure rules + Frappe hooks on the FAKE frappe.

MOCKED: proves the decision logic and the hook wiring, not Frappe's User/Role controllers or MariaDB locking.
"""

import sys
import unittest

from saarthierp_payment_management import tests  # noqa: F401  (installs fake frappe)
from saarthierp_payment_management.constants import (
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_PLATFORM_SUPER_ADMIN as SA,
	ROLE_VERIFIER,
)

frappe = sys.modules["frappe"]

from saarthierp_payment_management import doc_hooks, role_authority, role_guard  # noqa: E402
from saarthierp_payment_management.workflow import errors  # noqa: E402

PAYMENT_ROLES = (ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER)


def change(actor, actor_roles, target="t@x", before=(), after=(), before_enabled=True, after_enabled=True,
	others=("other.sa@x",), bootstrap=None):
	return role_guard.check_user_change(actor, actor_roles, target, set(before), set(after), before_enabled,
		after_enabled, set(others), bootstrap_target=bootstrap)


class TestAdministratorHasAuthority(unittest.TestCase):
	def test_administrator_grants_payment_roles(self):
		for role in PAYMENT_ROLES:
			self.assertEqual(change("Administrator", ["Administrator", "System Manager"], after={role}), {role})

	def test_administrator_grants_and_removes_super_admin(self):
		self.assertEqual(change("Administrator", ["Administrator"], after={SA}), {SA})
		self.assertEqual(change("Administrator", ["Administrator"], before={SA}, after=set()), {SA})

	def test_guest_still_refused(self):
		with self.assertRaises(errors.NotPermitted) as ctx:
			change("Guest", ["Guest"], after={ROLE_APPROVER})
		self.assertEqual(ctx.exception.code, "ROLE_AUTHORITY_REQUIRED")

	def test_system_manager_cannot_change_payment_roles(self):
		for before, after in (((), {ROLE_APPROVER}), ({ROLE_VERIFIER}, ())):
			with self.assertRaises(errors.NotPermitted):
				change("sm@x", ["System Manager"], before=before, after=after)

	def test_unrelated_roles_unrestricted(self):
		self.assertEqual(change("hr@x", ["System Manager"], before={"Accounts User"}, after={"Stock User"}), set())


class TestSuperAdminAuthority(unittest.TestCase):
	def test_super_admin_grants_and_removes_payment_roles(self):
		self.assertEqual(change("sa@x", [SA], after={ROLE_APPROVER}), {ROLE_APPROVER})
		self.assertEqual(change("sa@x", [SA], before={ROLE_CREATOR}), {ROLE_CREATOR})

	def test_super_admin_appoints_another_super_admin(self):
		self.assertEqual(change("sa@x", [SA], target="new@x", after={SA}), {SA})

	def test_super_admin_removes_another_super_admin_when_one_remains(self):
		self.assertEqual(change("sa@x", [SA], target="b@x", before={SA}, after=set(), others={"sa@x"}), {SA})

	def test_cannot_remove_last_super_admin(self):
		with self.assertRaises(errors.NotPermitted) as ctx:
			change("sa@x", [SA], target="sa@x", before={SA}, after=set(), others=set())
		self.assertEqual(ctx.exception.code, "LAST_SUPER_ADMIN")

	def test_cannot_disable_last_super_admin(self):
		with self.assertRaises(errors.NotPermitted) as ctx:
			change("sa@x", [SA], target="sa@x", before={SA}, after={SA}, before_enabled=True, after_enabled=False,
				others=set())
		self.assertEqual(ctx.exception.code, "LAST_SUPER_ADMIN")

	def test_disabling_a_super_admin_needs_authority(self):
		with self.assertRaises(errors.NotPermitted):
			change("sm@x", ["System Manager"], target="b@x", before={SA}, after={SA}, after_enabled=False)
		self.assertEqual(change("sa@x", [SA], target="b@x", before={SA}, after={SA}, after_enabled=False), set())

	def test_self_removal_allowed_only_if_another_remains(self):
		self.assertEqual(change("sa@x", [SA], target="sa@x", before={SA}, after=set(), others={"b@x"}), {SA})
		with self.assertRaises(errors.NotPermitted):
			change("sa@x", [SA], target="sa@x", before={SA}, after=set(), others=set())

	def test_standard_users_never_super_admin(self):
		for target in ("Administrator", "Guest"):
			with self.assertRaises(errors.NotPermitted) as ctx:
				change("sa@x", [SA], target=target, after={SA})
			self.assertEqual(ctx.exception.code, "INVALID_SUPER_ADMIN_TARGET")


class TestBootstrapRule(unittest.TestCase):
	def test_bootstrap_grants_only_super_admin_to_its_target(self):
		self.assertEqual(change("Administrator", [], target="first@x", after={SA}, others=set(),
			bootstrap="first@x"), {SA})

	def test_bootstrap_refused_when_super_admin_exists(self):
		with self.assertRaises(errors.NotPermitted):
			change("Administrator", [], target="first@x", after={SA}, others={"sa@x"}, bootstrap="first@x")

	def test_bootstrap_cannot_grant_other_roles_or_other_targets(self):
		with self.assertRaises(errors.NotPermitted):
			change("Administrator", [], target="first@x", after={SA, ROLE_APPROVER}, others=set(), bootstrap="first@x")
		with self.assertRaises(errors.NotPermitted):
			change("Administrator", [], target="other@x", after={SA}, others=set(), bootstrap="first@x")


class TestDeletionDefinitionsProfiles(unittest.TestCase):
	def test_user_deletion(self):
		self.assertEqual(role_guard.check_user_deletion("sm@x", ["System Manager"], "u@x", {"Stock User"}, True, set()),
			set())
		with self.assertRaises(errors.NotPermitted):
			role_guard.check_user_deletion("sm@x", ["System Manager"], "u@x", {ROLE_APPROVER}, True, {"sa@x"})
		self.assertEqual(
			role_guard.check_user_deletion("Administrator", ["Administrator"], "u@x", {ROLE_APPROVER}, True, {"sa@x"}),
			{ROLE_APPROVER},
		)
		self.assertEqual(role_guard.check_user_deletion("sa@x", [SA], "u@x", {ROLE_APPROVER}, True, {"sa@x"}),
			{ROLE_APPROVER})
		with self.assertRaises(errors.NotPermitted) as ctx:
			role_guard.check_user_deletion("sa@x", [SA], "sa2@x", {SA}, True, set())
		self.assertEqual(ctx.exception.code, "LAST_SUPER_ADMIN")

	def test_role_definitions_protected_with_holder_count(self):
		for kw in ({"disabling": True}, {"deleting": True}, {"renaming": True}):
			with self.assertRaises(errors.NotPermitted) as ctx:
				role_guard.check_role_definition_change(ROLE_APPROVER, holders=7, **kw)
			self.assertIn("7 user(s)", ctx.exception.why)
		role_guard.check_role_definition_change("Stock User", disabling=True, holders=3)  # not governed
		role_guard.check_role_definition_change(ROLE_APPROVER)  # ordinary edit

	def test_role_profile_changes(self):
		with self.assertRaises(errors.NotPermitted):
			role_guard.check_role_profile_change("sm@x", ["System Manager"], set(), {ROLE_APPROVER})
		self.assertEqual(
			role_guard.check_role_profile_change("Administrator", ["Administrator"], {SA}, set()),
			{SA},
		)
		self.assertEqual(role_guard.check_role_profile_change("sa@x", [SA], set(), {ROLE_APPROVER}), {ROLE_APPROVER})
		self.assertEqual(role_guard.check_role_profile_change("sm@x", ["System Manager"], set(), {"Stock User"}), set())


# ---------------------------------------------------------------- Frappe hooks (fake frappe)

class Row:
	def __init__(self, role):
		self.role = role


class FakeUserDoc:
	doctype = "User"

	def __init__(self, name, roles, enabled=1, before=None):
		self.name, self.roles, self.enabled, self._before = name, [Row(r) for r in roles], enabled, before

	def get(self, key, default=None):
		return getattr(self, key, default)

	def get_doc_before_save(self):
		return self._before


class HookBase(unittest.TestCase):
	def setUp(self):
		frappe.flags.clear()
		frappe._roles.clear()
		frappe.db.calls[:] = []
		frappe.db.values.clear()
		frappe.db.rows.clear()
		frappe.session.user = "sm@x"
		frappe._roles["sm@x"] = ["System Manager"]
		frappe._roles["sa@x"] = [SA]
		frappe._roles["Administrator"] = ["Administrator", "System Manager"]
		self.holders = {"sa@x"}
		self._orig = role_authority.active_super_admins
		role_authority.active_super_admins = lambda exclude=None: set(self.holders) - {exclude}

	def tearDown(self):
		role_authority.active_super_admins = self._orig


class TestUserHooks(HookBase):
	def test_unrelated_user_save_takes_no_lock(self):
		role_authority.active_super_admins = lambda exclude=None: self.fail("lock taken for an unrelated save")
		before = FakeUserDoc("u@x", ["Accounts User"])
		doc_hooks.user_validate(FakeUserDoc("u@x", ["Accounts User", "Stock User"], before=before))

	def test_rest_or_desk_save_by_system_manager_refused(self):
		"""REST PUT /api/resource/User and Desk both end in User.validate -> this hook."""
		before = FakeUserDoc("u@x", ["Accounts User"])
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_validate(FakeUserDoc("u@x", ["Accounts User", ROLE_APPROVER], before=before))

	def test_administrator_allowed_through_hook(self):
		frappe.session.user = "Administrator"
		doc_hooks.user_validate(FakeUserDoc("u@x", [SA], before=FakeUserDoc("u@x", [])))

	def test_background_role_profile_job_runs_as_editor_and_is_refused(self):
		"""Role Profile sync re-saves users in a job that runs as the enqueuing user (background_jobs.py:179,251)."""
		frappe.session.user = "sm@x"  # the job's user = the System Manager who edited the profile
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_validate(FakeUserDoc("u@x", [ROLE_CREATOR], before=FakeUserDoc("u@x", [])))

	def test_new_user_created_with_payment_role_refused(self):
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_validate(FakeUserDoc("new@x", [ROLE_VERIFIER], before=None))

	def test_super_admin_appoints_and_removes(self):
		frappe.session.user = "sa@x"
		doc_hooks.user_validate(FakeUserDoc("b@x", [SA], before=FakeUserDoc("b@x", [])))
		self.holders = {"sa@x", "b@x"}
		doc_hooks.user_validate(FakeUserDoc("b@x", [], before=FakeUserDoc("b@x", [SA])))

	def test_last_super_admin_cannot_be_removed_or_disabled(self):
		frappe.session.user = "sa@x"
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_validate(FakeUserDoc("sa@x", [], before=FakeUserDoc("sa@x", [SA])))
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_validate(FakeUserDoc("sa@x", [SA], enabled=0, before=FakeUserDoc("sa@x", [SA])))

	def test_user_deletion_hook(self):
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_on_trash(FakeUserDoc("u@x", [ROLE_APPROVER]))
		doc_hooks.user_on_trash(FakeUserDoc("u@x", ["Stock User"]))
		frappe.session.user = "sa@x"
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.user_on_trash(FakeUserDoc("sa@x", [SA]))


class FakeRoleDoc:
	doctype = "Role"

	def __init__(self, name, disabled=0, before=None):
		self.name, self.disabled, self._before = name, disabled, before

	def get(self, key, default=None):
		return getattr(self, key, default)

	def get_doc_before_save(self):
		return self._before


class TestRoleHooks(HookBase):
	def test_disabling_governed_role_refused_before_assignments_are_deleted(self):
		frappe.db.rows["Has Role"] = [{"role": ROLE_APPROVER, "parenttype": "User", "parent": f"u{i}@x"} for i in range(4)]
		with self.assertRaises(frappe.PermissionError) as ctx:
			doc_hooks.role_before_validate(FakeRoleDoc(ROLE_APPROVER, disabled=1, before=FakeRoleDoc(ROLE_APPROVER)))
		self.assertIn("4 user(s)", str(ctx.exception))

	def test_other_roles_and_ordinary_edits_unaffected(self):
		doc_hooks.role_before_validate(FakeRoleDoc("Stock User", disabled=1, before=FakeRoleDoc("Stock User")))
		doc_hooks.role_before_validate(FakeRoleDoc(ROLE_APPROVER, disabled=0, before=FakeRoleDoc(ROLE_APPROVER)))

	def test_delete_and_rename_refused(self):
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.role_on_trash(FakeRoleDoc(SA))
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.role_before_rename(FakeRoleDoc(ROLE_CREATOR), "before_rename", ROLE_CREATOR, "X", False)
		doc_hooks.role_on_trash(FakeRoleDoc("Stock User"))

	def test_role_profile_hook(self):
		class Profile(FakeUserDoc):
			doctype = "Role Profile"
		with self.assertRaises(frappe.PermissionError):
			doc_hooks.role_profile_validate(Profile("P", [ROLE_APPROVER], before=Profile("P", [])))
		frappe.session.user = "sa@x"
		doc_hooks.role_profile_validate(Profile("P", [ROLE_APPROVER], before=Profile("P", [])))


class FakeBootstrapUser:
	def __init__(self):
		self.granted, self.flag_during = [], None

	def add_roles(self, *roles):
		self.flag_during = frappe.flags.get(role_authority.BOOTSTRAP_FLAG)
		self.granted.extend(roles)


class TestBootstrapCommand(HookBase):
	def setUp(self):
		super().setUp()
		frappe.local.request = None
		frappe._error_logs[:] = []
		frappe.db.values[("Role", SA)] = {"name": SA}
		frappe.db.values[("User", "first@x")] = {"name": "first@x", "enabled": 1, "user_type": "System User"}
		self.user = FakeBootstrapUser()
		frappe._docs[("User", "first@x")] = self.user

	def run_quiet(self, **kw):
		import contextlib
		import io
		with contextlib.redirect_stdout(io.StringIO()):
			return role_authority.bootstrap_platform_super_admin(**kw)

	def test_success_grants_only_super_admin_and_clears_flag(self):
		res = self.run_quiet(user="first@x")
		self.assertEqual((res["ok"], res["granted"]), (True, [SA]))
		self.assertEqual(self.user.granted, [SA])
		self.assertEqual(self.user.flag_during, "first@x")
		self.assertIsNone(frappe.flags.get(role_authority.BOOTSTRAP_FLAG))
		self.assertTrue(any(c[0] == "get_values" and c[2] for c in frappe.db.calls), "holders read with a lock")

	def test_refused_inside_http_request(self):
		frappe.local.request = object()
		try:
			with self.assertRaises(frappe.PermissionError):
				self.run_quiet(user="first@x")
		finally:
			frappe.local.request = None
		self.assertEqual(self.user.granted, [])

	def test_refusals_are_reported_and_logged(self):
		cases = [
			({}, "explicit target"),
			({"user": "Administrator"}, "can never be"),
			({"user": "ghost@x"}, "does not exist"),
		]
		for kw, text in cases:
			res = self.run_quiet(**kw)
			self.assertFalse(res["ok"])
			self.assertIn(text, res["reason"])
		frappe.db.values[("User", "off@x")] = {"name": "off@x", "enabled": 0, "user_type": "System User"}
		self.assertIn("disabled", self.run_quiet(user="off@x")["reason"])
		frappe.db.values[("User", "web@x")] = {"name": "web@x", "enabled": 1, "user_type": "Website User"}
		self.assertIn("System User", self.run_quiet(user="web@x")["reason"])
		self.assertEqual(self.user.granted, [])
		self.assertGreaterEqual(len(frappe._error_logs), 5)

	def test_refused_when_any_super_admin_exists_single_use(self):
		frappe.db.rows["Has Role"] = [{"role": SA, "parenttype": "User", "parent": "sa@x"}]
		res = self.run_quiet(user="first@x")
		self.assertFalse(res["ok"])
		self.assertIn("single-use", res["reason"])
		self.assertEqual(self.user.granted, [])

	def test_refused_when_role_not_installed(self):
		del frappe.db.values[("Role", SA)]
		self.assertIn("does not exist yet", self.run_quiet(user="first@x")["reason"])

	def test_lock_used_for_holder_reads(self):
		frappe.db.rows["Has Role"] = [{"role": SA, "parenttype": "User", "parent": "sa@x"}]
		frappe.db.values[("User", "sa@x")] = {"name": "sa@x", "enabled": 1}
		role_authority.active_super_admins = self._orig
		self.assertEqual(role_authority.active_super_admins(exclude="x@x"), {"sa@x"})
		self.assertIn(("get_value", "Role", SA, True), frappe.db.calls)


if __name__ == "__main__":
	unittest.main()
