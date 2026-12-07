"""Phase 1.2 Frappe-layer regression tests against the FAKE frappe (MOCKED: logic and wiring only)."""

import sys
import unittest

from saarthierp_payment_management import tests  # noqa: F401

frappe = sys.modules["frappe"]

from saarthierp_payment_management import api, permissions  # noqa: E402
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, STATE_DOCTYPE  # noqa: E402
from saarthierp_payment_management.tests.test_frappe_layer import Reset  # noqa: E402
from saarthierp_payment_management.workflow import errors, store  # noqa: E402
from saarthierp_payment_management.workflow import states as S  # noqa: E402


def perm(user, company, applicable_for=None, apply_all=1):
	return {"user": user, "allow": "Company", "for_value": company, "applicable_for": applicable_for,
		"apply_to_all_doctypes": apply_all}


class Doc(dict):
	def __init__(self, doctype, **kw):
		super().__init__(**kw)
		self.doctype = doctype


class TestDocTypeCompanyIsolation(Reset):
	"""M-02 / audit F-06: Desk list, Report Builder, Export, REST list (query conditions) and single reads."""

	def test_condition_is_fail_closed(self):
		self.assertEqual(permissions.company_condition(STATE_DOCTYPE, set(), frappe.db.escape), "1=0")

	def test_condition_lists_only_permitted_companies_escaped(self):
		cond = permissions.company_condition(AUDIT_DOCTYPE, {"B Ltd", "A's Co"}, frappe.db.escape)
		self.assertEqual(cond, "`tabSaarthiERP Payment Workflow Audit Log`.`company` in ('A\\'s Co', 'B Ltd')")

	def test_system_manager_without_company_permission_sees_nothing(self):
		for fn, dt in ((permissions.state_query_conditions, STATE_DOCTYPE), (permissions.audit_query_conditions, AUDIT_DOCTYPE)):
			self.assertEqual(fn("sm@x"), "1=0")
			self.assertFalse(permissions.has_permission(Doc(dt, company="A"), "read", "sm@x"))

	def test_administrator_list_queries_see_companies_and_guest_fails_closed(self):
		"""Administrator sees all companies (via Company list or explicit User Permissions); Guest fails closed."""
		self.assertEqual(permissions.state_query_conditions("Guest"), "1=0")
		orig = frappe.get_all
		frappe.get_all = lambda dt, **kw: ["A"] if dt == "Company" else orig(dt, **kw)
		try:
			cond = permissions.state_query_conditions("Administrator")
			self.assertIn("('A')", cond)
		finally:
			frappe.get_all = orig

	def test_company_scoped_access(self):
		"""Phase 1.3: Workflow State access follows the LIVE Payment Entry company, not the stored copy."""
		frappe._user_permissions[:] = [perm("sm@x", "A")]
		frappe.db.values[("Payment Entry", "PE-A")] = {"company": "A", "owner": "c@x"}
		frappe.db.values[("Payment Entry", "PE-B")] = {"company": "B", "owner": "c@x"}
		self.assertIn("('A')", permissions.state_query_conditions("sm@x"))
		self.assertTrue(permissions.has_permission(Doc(STATE_DOCTYPE, company="B", payment_entry="PE-A"), "read", "sm@x"))
		self.assertFalse(permissions.has_permission(Doc(STATE_DOCTYPE, company="A", payment_entry="PE-B"), "read", "sm@x"))
		self.assertFalse(permissions.has_permission(Doc(AUDIT_DOCTYPE, company=None), "read", "sm@x"))

	def test_permission_scoped_to_other_doctype_does_not_count(self):
		frappe._user_permissions[:] = [perm("sm@x", "A", applicable_for="Sales Invoice", apply_all=0),
			perm("sm@x", "B", applicable_for=AUDIT_DOCTYPE, apply_all=0)]
		self.assertEqual(permissions.state_query_conditions("sm@x"), "1=0")
		self.assertIn("('B')", permissions.audit_query_conditions("sm@x"))


class TestStoreCorrections(Reset):
	def test_idempotency_lookup_is_not_a_locking_read(self):
		store.FrappeStore().find_audit_by_key("k" * 20)
		self.assertEqual([c for c in frappe.db.calls if c[0] == "get_value"][0][3], False)

	def test_duplicate_state_insert_mapped(self):
		class Dup:
			flags = frappe._dict()

			def insert(self, **kw):
				raise frappe.DuplicateEntryError("dup")
		frappe._doc_factory = lambda data: Dup()
		try:
			with self.assertRaises(errors.DuplicateKey):
				store.FrappeStore().save_state({"payment_entry": "PE-1"}, True)
		finally:
			frappe._doc_factory = lambda data: sys.modules["frappe.model.document"].Document(data)

	def _pe(self, exc):
		class Meta:
			def get_label(self, f):
				return f

		class PE:
			name, meta = "PE-9", Meta()

			def submit(self):
				frappe.db.after_rollback.add("added-by-attempt")
				frappe.local._realtime_log.append(["doc_update", {}, "room"])
				raise exc
		frappe._docs[("Payment Entry", "PE-9")] = PE()

	def test_failed_attempt_realtime_messages_discarded(self):
		frappe.conf["saarthierp_payments_financial_writes"] = 1
		frappe.local._realtime_log = [["earlier", {}, "room"]]
		frappe.db.after_rollback._functions[:] = []
		self._pe(frappe.ValidationError("closed period"))
		try:
			with self.assertRaises(errors.SubmissionFailed):
				store.FrappeStore().submit_payment_entry("PE-9")
			self.assertEqual(frappe.local._realtime_log, [["earlier", {}, "room"]])
			self.assertEqual(frappe.db.after_rollback._functions, [])
		finally:
			del frappe.local._realtime_log

	def test_deadlock_inside_submit_raises_transaction_aborted(self):
		frappe.conf["saarthierp_payments_financial_writes"] = 1
		frappe.local._realtime_log = []
		self._pe(frappe.QueryDeadlockError("deadlock"))
		original = frappe.db.rollback

		def rollback(save_point=None):
			if save_point:
				raise RuntimeError("SAVEPOINT saarthierp_submit does not exist")
		frappe.db.rollback = rollback
		try:
			with self.assertRaises(errors.TransactionAborted):
				store.FrappeStore().submit_payment_entry("PE-9")
			self.assertNotIn(store.ENGINE_SUBMIT_FLAG, frappe.flags)
		finally:
			frappe.db.rollback = original
			del frappe.local._realtime_log


class TestApiDeadlockHandling(Reset):
	def setUp(self):
		super().setUp()
		from saarthierp_payment_management.workflow import engine as eng
		self.eng, self.original = eng, eng.act
		self.calls = []

	def tearDown(self):
		self.eng.act = self.original

	def script(self, *outcomes):
		def fake_act(*a, **k):
			self.calls.append(a[2])
			outcome = outcomes[len(self.calls) - 1]
			if isinstance(outcome, Exception):
				raise outcome
			return outcome
		self.eng.act = fake_act

	def test_one_automatic_retry_after_deadlock(self):
		self.script(frappe.QueryDeadlockError("x"), {"ok": True, "replayed": True, "workflow": {}})
		res = api.approve("PE-1", 3, idempotency_key="k" * 20)
		self.assertTrue(res["ok"])
		self.assertEqual(len(self.calls), 2)

	def test_repeated_deadlock_reports_busy(self):
		self.script(frappe.QueryDeadlockError("x"), frappe.QueryTimeoutError("y"))
		res = api.verify("PE-1", 1, idempotency_key="k" * 20)
		self.assertEqual((res["error"]["code"], frappe.local.response["http_status_code"]), ("DATABASE_BUSY", 503))

	def test_retry_submission_never_retried_automatically(self):
		self.script(errors.TransactionAborted(), {"ok": True})
		res = api.retry_submission("PE-1", 4, idempotency_key="k" * 20)
		self.assertEqual(res["error"]["code"], "DATABASE_BUSY")
		self.assertEqual(self.calls, [S.RETRY_SUBMISSION])

	def test_submission_status_filter_validated(self):
		frappe.session.user = "u@x"
		frappe._roles["u@x"] = ["SaarthiERP Payment Verifier"]
		res = api.list_workflows(submission_status="Nonsense")
		self.assertEqual(res["error"]["code"], "INVALID_INPUT")


if __name__ == "__main__":
	unittest.main()
