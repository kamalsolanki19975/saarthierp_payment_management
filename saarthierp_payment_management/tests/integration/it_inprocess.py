"""IT-36 (server-side steps 7-8) and IT-40 (in-process part): REAL Frappe 16.56.0 / ERPNext 16.54.0, REAL database.

PREPARED, NOT RUN. Run only on the disposable integration site, after it_fixtures.build:
	bench --site saarthierp-it-01 run-tests --module saarthierp_payment_management.tests.integration.it_inprocess

frappe.tests.IntegrationTestCase rolls the database back at class teardown. Every test below except
test_z_it36_step8_negative_control leaves no committed change; that one COMMITS (by design: it records what a
misbehaving server-side caller would persist) and only touches its own Payment Entry "N".
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from saarthierp_payment_management import deletion_guard
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, PAYMENT_ENTRY, STATE_DOCTYPE
from saarthierp_payment_management.frappe_overrides import OVERRIDES
from saarthierp_payment_management.tests.integration import it_fixtures, it_guard, it_measure

ON_TRASH = "saarthierp_payment_management.deletion_guard.payment_entry_on_trash"
LEAK_MARKERS = (STATE_DOCTYPE, AUDIT_DOCTYPE, "LinkExistsError", "is linked with")


class ITInProcess(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		it_guard.assert_isolated_site()  # before IntegrationTestCase touches anything
		super().setUpClass()
		cls.m = it_fixtures.load_manifest()
		cls.pes = cls.m["pes"]
		cls.results = {}

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	def assert_no_leak(self, text):
		for marker in LEAK_MARKERS + tuple(self.m["state_names"]) + tuple(self.m["audit_names"]):
			self.assertNotIn(marker, text)

	def _refused_and_rolled_back(self, name, user):
		before = it_measure.snapshot([name])
		frappe.set_user(user)
		with self.assertRaises(deletion_guard.ProtectedDeletionError) as ctx:
			frappe.delete_doc(PAYMENT_ENTRY, name)
		frappe.set_user("Administrator")
		during = it_measure.snapshot([name])  # same transaction, before rollback: shows ERPNext's pre-guard writes
		frappe.db.rollback()
		after = it_measure.snapshot([name])
		self.assertIn("controlled payment process", str(ctx.exception))
		self.assert_no_leak(str(ctx.exception) + json.dumps(frappe.local.message_log or [], default=str))
		self.assertEqual(before, after)
		return before, during

	# --------------------------------------------------------------- wiring on the real site
	def test_00_hooks_installed_on_real_site(self):
		"""The on_trash guard and all 8 RPC overrides are what the real site resolves (not a fake)."""
		self.assertIn(ON_TRASH, frappe.get_hooks("doc_events").get(PAYMENT_ENTRY, {}).get("on_trash", []))
		resolved = frappe.get_hooks("override_whitelisted_methods")
		for original, ours in OVERRIDES.items():
			self.assertEqual(resolved.get(original, [None])[-1], ours, original)

	def test_01_financial_writes_off(self):
		from saarthierp_payment_management.config import financial_writes_enabled

		self.assertFalse(financial_writes_enabled(frappe.conf))

	# --------------------------------------------------------------- IT-36 step 7 (server console + rollback)
	def test_it36_step7_cancelled_with_ledger_rows_accounts_manager(self):
		before, during = self._refused_and_rolled_back(self.pes["A"], self.m["users"]["acctmgr"])
		self.results["it36_step7_A_preguard_ledger_deleted_before_rollback"] = (
			before["payment_ledger"] != during["payment_ledger"] or before["gl"] != during["gl"])

	def test_it36_step7_administrator(self):
		self._refused_and_rolled_back(self.pes["A"], "Administrator")

	def test_it36_audit_only_case(self):
		self.assertEqual(it_measure.snapshot([self.pes["B"]])["state"][self.pes["B"]]["count"], 0)
		self._refused_and_rolled_back(self.pes["B"], self.m["users"]["acctmgr"])

	def test_it36_draft_with_workflow_record(self):
		self._refused_and_rolled_back(self.pes["C"], self.m["users"]["acctmgr"])

	def test_ignore_on_trash_bypass_is_documented_limitation(self):
		"""L14-1 recorded, not asserted as safe: ignore_on_trash skips the guard; Frappe's link check then runs."""
		try:
			frappe.delete_doc(PAYMENT_ENTRY, self.pes["C"], ignore_on_trash=True)
			outcome = "deleted"
		except Exception as exc:  # noqa: BLE001 - record whatever Frappe does
			outcome = type(exc).__name__
		finally:
			frappe.db.rollback()
		self.results["L14_1_ignore_on_trash_outcome"] = outcome

	# --------------------------------------------------------------- IT-40 (in-process part)
	def test_it40_unprotected_cancelled_pe_deleted_with_ledger(self):
		name = self.pes["D"]
		before = it_measure.snapshot([name])
		self.assertGreater(before["payment_ledger"][name]["count"], 0)
		frappe.set_user(self.m["users"]["acctmgr"])
		frappe.delete_doc(PAYMENT_ENTRY, name)
		frappe.set_user("Administrator")
		after = it_measure.snapshot([name])
		self.assertIsNone(after["payment_entry_docstatus"][name])
		self.assertEqual(after["payment_ledger"][name]["count"], 0)  # delete_linked_ledger_entries = 1
		frappe.db.rollback()

	def test_it40_unrelated_doctype_unchanged(self):
		frappe.delete_doc("Note", self.pes["note"])
		self.assertFalse(frappe.db.exists("Note", self.pes["note"]))
		frappe.db.rollback()

	# --------------------------------------------------------------- Administrator access / company isolation
	def test_administrator_application_reads_allowed(self):
		"""Administrator gets SaarthiERP rows across all companies through get_list."""
		frappe.set_user("Administrator")
		self.assertTrue(bool(frappe.get_list(STATE_DOCTYPE, pluck="name")))
		self.assertTrue(bool(frappe.get_list(AUDIT_DOCTYPE, pluck="name")))

	def test_other_company_user_sees_no_records(self):
		frappe.set_user(self.m["users"]["otherco"])
		self.assertEqual(frappe.get_list(STATE_DOCTYPE, pluck="name"), [])

	# --------------------------------------------------------------- IT-36 step 8 (negative control, COMMITS)
	def test_z_it36_step8_negative_control(self):
		"""Recorded, not pass/fail: what a server-side caller that catches the refusal and COMMITS persists."""
		name = self.pes["N"]
		before = it_measure.snapshot([name])
		try:
			frappe.delete_doc(PAYMENT_ENTRY, name)
			raised = None
		except deletion_guard.ProtectedDeletionError:
			raised = "ProtectedDeletionError"
		frappe.db.commit()
		after = it_measure.snapshot([name])
		self.results["it36_step8"] = {"raised": raised, "pe_still_exists": after["payment_entry_docstatus"][name]
			is not None, "ledger_changed": before["payment_ledger"] != after["payment_ledger"],
			"gl_changed": before["gl"] != after["gl"], "state_audit_unchanged":
			(before["state"], before["audit"]) == (after["state"], after["audit"])}
		self.assertEqual(raised, "ProtectedDeletionError")

	@classmethod
	def tearDownClass(cls):
		path = frappe.get_site_path("private", "saarthierp_it_inprocess_results.json")
		with open(path, "w") as fh:
			json.dump(cls.results, fh, indent=1, default=str)
		super().tearDownClass()
