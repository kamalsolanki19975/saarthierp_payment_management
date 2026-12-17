"""Frappe-facing layer against the FAKE frappe module (MOCKED: proves our logic, not Frappe behaviour).

Covers: DocType controllers (append-only / engine-only writes), FrappeStore (company permissions, submission
savepoint and callback handling, duplicate key mapping), doc_hooks, the API (HTTP methods, error mapping).
"""

import importlib.util
import json
import sys
import unittest
from contextlib import contextmanager

from saarthierp_payment_management import tests  # noqa: F401

frappe = sys.modules["frappe"]

from saarthierp_payment_management.saarthierp_payment_management.doctype.saarthierp_payment_workflow_audit_log.saarthierp_payment_workflow_audit_log import (  # noqa: E402
	SaarthiERPPaymentWorkflowAuditLog,
)
from saarthierp_payment_management.saarthierp_payment_management.doctype.saarthierp_payment_workflow_state.saarthierp_payment_workflow_state import (  # noqa: E402
	SaarthiERPPaymentWorkflowState,
)
from saarthierp_payment_management import api, doc_hooks  # noqa: E402
from saarthierp_payment_management.patches import backfill_pending_checkpoints  # noqa: E402
from saarthierp_payment_management.workflow import errors, store  # noqa: E402


class Reset(unittest.TestCase):
	def setUp(self):
		frappe.flags.clear()
		frappe.conf.clear()
		frappe.session.user = "Administrator"
		frappe._roles.clear()
		frappe._user_permissions[:] = []
		frappe.db.calls[:] = []
		frappe.db.before_commit._functions[:] = []
		frappe.db.after_commit._functions[:] = []
		frappe.local.response = frappe._dict()


class TestAuditLogAppendOnly(Reset):
	def audit(self, new=True):
		doc = SaarthiERPPaymentWorkflowAuditLog({"payment_entry": "PE-1"})
		doc._new = new
		return doc

	def test_insert_outside_engine_refused(self):
		"""REST / Desk / Data Import / Administrator cannot create audit events directly."""
		with self.assertRaises(frappe.PermissionError):
			self.audit().before_insert()

	def test_insert_by_engine_allowed(self):
		with store._writer():
			self.audit().before_insert()
			self.audit().validate()

	def test_update_refused_even_for_engine(self):
		for active in (False, True):
			frappe.flags[store.WRITER_FLAG] = active
			with self.assertRaises(frappe.PermissionError):
				self.audit(new=False).validate()

	def test_delete_refused(self):
		for active in (False, True):
			frappe.flags[store.WRITER_FLAG] = active
			with self.assertRaises(frappe.PermissionError):
				self.audit(new=False).on_trash()

	def test_writer_flag_restored_after_error(self):
		try:
			with store._writer():
				raise RuntimeError("boom")
		except RuntimeError:
			pass
		self.assertFalse(store.writer_active())


class TestPendingCheckpointBackfill(unittest.TestCase):
	def test_backfills_only_applicable_fields_on_existing_pending_records_and_audits_changes(self):
		class BackfillStore:
			def __init__(self):
				self.states = {
					"PE-PI": {"payment_entry": "PE-PI", "stage": "Pending Verification", "version": 1,
						"company": "A", "cycle": 1, "quality_check": False, "quantity_check": None,
						"price_check": True, "ledger_check": False, "no_debit_note_applied": None,
						"attachment_check": False},
					"PE-PO": {"payment_entry": "PE-PO", "stage": "Pending Approval", "version": 4,
						"company": "A", "cycle": 2, "price_check": True, "costing_check": None,
						"attachment_check": True},
					"PE-DRAFT": {"payment_entry": "PE-DRAFT", "stage": "Draft", "version": 0,
						"company": "A", "cycle": 0, "price_check": False, "attachment_check": False},
				}
				self.references = {"PE-PI": {"Purchase Invoice"}, "PE-PO": {"Purchase Order"},
					"PE-DRAFT": {"Purchase Invoice"}}
				self.audit = []

			@contextmanager
			def transaction(self):
				yield

			def get_state(self, name, for_update=False):
				return self.states.get(name)

			def get_payment_reference_doctypes(self, name):
				return self.references[name]

			def now(self):
				return "2026-12-14 12:00:00"

			def save_state(self, state, is_new):
				self.states[state["payment_entry"]] = dict(state)

			def insert_audit(self, event):
				self.audit.append(event)

		fake = BackfillStore()
		updated = backfill_pending_checkpoints._backfill_states(fake, ["PE-PI", "PE-PO", "PE-DRAFT"], "Administrator")

		self.assertEqual(updated, 2)
		self.assertTrue(all(fake.states["PE-PI"][field] for field in (
			"quality_check", "quantity_check", "price_check", "ledger_check", "no_debit_note_applied",
			"attachment_check")))
		self.assertEqual(fake.states["PE-PI"]["version"], 2)
		self.assertTrue(fake.states["PE-PO"]["costing_check"])
		self.assertEqual(fake.states["PE-PO"]["version"], 5)
		self.assertFalse(fake.states["PE-DRAFT"]["price_check"])
		self.assertEqual([event["event_type"] for event in fake.audit],
			["checkpoint_backfill", "checkpoint_backfill"])
		self.assertEqual(json.loads(fake.audit[0]["metadata"])["checkpoints"]["attachment_check"],
			{"before": False, "after": True})


class TestWorkflowStateProtected(Reset):
	def test_write_outside_engine_refused(self):
		with self.assertRaises(frappe.PermissionError):
			SaarthiERPPaymentWorkflowState({"payment_entry": "PE-1", "version": 1}).validate()

	def test_write_by_engine_allowed_and_negative_version_refused(self):
		with store._writer():
			SaarthiERPPaymentWorkflowState({"payment_entry": "PE-1", "version": 1}).validate()
			with self.assertRaises(frappe.ValidationError):
				SaarthiERPPaymentWorkflowState({"payment_entry": "PE-1", "version": -1}).validate()

	def test_delete_refused(self):
		with self.assertRaises(frappe.PermissionError):
			SaarthiERPPaymentWorkflowState({"payment_entry": "PE-1"}).on_trash()


class TestFrappeStore(Reset):
	def test_company_permissions_respect_applicable_for(self):
		frappe._user_permissions[:] = [
			{"user": "u@x", "allow": "Company", "for_value": "A", "applicable_for": None, "apply_to_all_doctypes": 1},
			{"user": "u@x", "allow": "Company", "for_value": "B", "applicable_for": "Payment Entry", "apply_to_all_doctypes": 0},
			{"user": "u@x", "allow": "Company", "for_value": "C", "applicable_for": "Sales Invoice", "apply_to_all_doctypes": 0},
			{"user": "u@x", "allow": "Supplier", "for_value": "S", "applicable_for": None, "apply_to_all_doctypes": 1},
			{"user": "other@x", "allow": "Company", "for_value": "D", "applicable_for": None, "apply_to_all_doctypes": 1},
		]
		self.assertEqual(store.FrappeStore().user_companies("u@x"), {"A", "B"})
		self.assertEqual(store.FrappeStore().user_companies("nobody@x"), set())
		self.assertEqual(store.FrappeStore().user_companies("Guest"), set())

	def test_invalid_names_never_queried(self):
		s = store.FrappeStore()
		for bad in (None, "", 5, "x" * 141, ["PE-1"]):
			self.assertIsNone(s.get_payment_entry(bad))
			self.assertFalse(s.has_doc_permission("u@x", bad, "read"))
		self.assertEqual(frappe.db.calls, [])

	def test_payment_reference_types_are_read_for_mandatory_checkpoints(self):
		original = frappe.get_all
		calls = []
		frappe.get_all = lambda doctype, **kw: calls.append((doctype, kw)) or [
			{"reference_doctype": "Purchase Invoice"}, {"reference_doctype": "Purchase Order"}]
		try:
			result = store.FrappeStore().get_payment_reference_doctypes("PE-1")
		finally:
			frappe.get_all = original
		self.assertEqual(result, {"Purchase Invoice", "Purchase Order"})
		self.assertEqual(calls[0][0], "Payment Entry Reference")
		self.assertEqual(calls[0][1]["filters"], {"parent": "PE-1", "parenttype": "Payment Entry"})

	def test_locking_reads_use_for_update(self):
		s = store.FrappeStore()
		s.get_payment_entry("PE-1", for_update=True)
		s.get_state("PE-1", for_update=True)
		self.assertTrue(all(call[3] for call in frappe.db.calls if call[0] == "get_value"))  # PE + state rows only

	def test_duplicate_key_mapped(self):
		class Dup:
			flags = frappe._dict()

			def insert(self, **kw):
				raise frappe.UniqueValidationError("dup")
		frappe._doc_factory = lambda data: Dup()
		try:
			with self.assertRaises(errors.DuplicateKey):
				store.FrappeStore().insert_audit({"idempotency_key": "k"})
		finally:
			frappe._doc_factory = lambda data: sys.modules["frappe.model.document"].Document(data)

	def test_submission_refused_when_writes_off(self):
		with self.assertRaises(errors.SubmissionFailed) as ctx:
			store.FrappeStore().submit_payment_entry("PE-1")
		self.assertEqual(ctx.exception.error["code"], "FINANCIAL_WRITES_DISABLED")
		self.assertNotIn(("savepoint", "saarthierp_submit"), frappe.db.calls)

	def test_failed_submission_rolls_back_savepoint_and_drops_callbacks(self):
		frappe.conf["saarthierp_payments_financial_writes"] = 1

		class Meta:
			def get_label(self, f):
				return {"brand": "Brand"}.get(f)

		class PE:
			name, meta = "PE-1", Meta()

			def submit(self):
				frappe.db.after_commit.add(lambda: None)  # e.g. a notification queued by a controller
				frappe.db.before_commit.add(lambda: None)
				raise frappe.MandatoryError("[Payment Entry, PE-1]: brand, cheque_submission_date")

		frappe._docs[("Payment Entry", "PE-1")] = PE()
		frappe.db.after_commit.add("kept")
		with self.assertRaises(errors.SubmissionFailed) as ctx:
			store.FrappeStore().submit_payment_entry("PE-1")
		self.assertIn(("rollback", "saarthierp_submit"), frappe.db.calls)
		self.assertEqual(frappe.db.after_commit._functions, ["kept"])
		self.assertEqual(frappe.db.before_commit._functions, [])
		self.assertNotIn(store.ENGINE_SUBMIT_FLAG, frappe.flags)
		err = ctx.exception.error
		self.assertEqual(err["code"], "MANDATORY_MISSING")
		self.assertEqual([f["label"] for f in err["fields"]], ["Brand", "cheque_submission_date"])
		for part in ("what", "why", "action"):
			self.assertTrue(err[part])

	def test_successful_submission_sets_engine_flag_during_submit(self):
		frappe.conf["saarthierp_payments_financial_writes"] = 1
		seen = {}

		class PE:
			name = "PE-2"

			def submit(self):
				seen["flag"] = frappe.flags.get(store.ENGINE_SUBMIT_FLAG)

		frappe._docs[("Payment Entry", "PE-2")] = PE()
		s = store.FrappeStore()
		s.submit_payment_entry("PE-2")
		self.assertEqual(seen["flag"], "PE-2")
		self.assertFalse(s.engine_submission_in_progress("PE-2"))

	def test_unexpected_error_logged_with_reference(self):
		class PE:
			name = "PE-3"
		err = store.describe_submission_error(RuntimeError("secret internals"), PE())
		self.assertEqual(err["code"], "UNEXPECTED_ERROR")
		self.assertNotIn("secret internals", str(err))
		self.assertIn("ERR-", err["action"])


class TestDocHooks(Reset):
	def test_on_update_ignored_for_submit(self):
		"""Frappe runs on_update during submit: it must not be treated as an edit."""
		class Doc:
			docstatus = 1

			def get_doc_before_save(self):
				raise AssertionError("must not be called")
		doc_hooks.payment_entry_on_update(Doc())

	def test_on_update_ignored_for_new_doc(self):
		class Doc:
			docstatus, name = 0, "PE-NEW"

			def get_doc_before_save(self):
				return None
		doc_hooks.payment_entry_on_update(Doc())

	def test_out_of_scope_payment_edits_skip_workflow(self):
		"""Receipts / customer payments never touch the workflow tables (no lock, no query)."""
		class Before:
			payment_type, party_type = "Receive", "Customer"

		class Doc:
			docstatus, name, payment_type, party_type = 0, "PE-R", "Receive", "Customer"

			def get_doc_before_save(self):
				return Before()
		doc_hooks.payment_entry_on_update(Doc())
		self.assertEqual(frappe.db.calls, [])

	# test_user_role_guard moved to test_role_authority.py (Phase 1.2: Administrator is no longer an authority).


class TestApi(Reset):
	def test_http_methods_and_no_guest(self):
		w = frappe._whitelisted
		for name in ("get_workflow", "get_audit_history", "list_workflows"):
			self.assertEqual(w[name]["methods"], ["GET"], name)
		for name in ("submit_for_verification", "verify", "return_to_creator", "approve", "reject", "retry_submission"):
			self.assertEqual(w[name]["methods"], ["POST"], name)
		self.assertTrue(all(not v["allow_guest"] for v in w.values()))

	def test_error_mapped_to_status(self):
		frappe.session.user = "Guest"
		res = api.get_workflow("PE-1")
		self.assertFalse(res["ok"])
		self.assertEqual(res["error"]["code"], "NOT_PERMITTED")
		self.assertEqual(frappe.local.response["http_status_code"], 403)

	def test_not_ok_result_gets_409(self):
		from saarthierp_payment_management.workflow import engine as eng
		original = eng.act
		eng.act = lambda *a, **k: {"ok": False, "error": {"code": "PAYMENT_CHANGED"}, "workflow": {}}
		try:
			res = api.approve("PE-1", 3, idempotency_key="k" * 20)
		finally:
			eng.act = original
		self.assertEqual((res["error"]["code"], frappe.local.response["http_status_code"]), ("PAYMENT_CHANGED", 409))

	def test_creator_submission_forwards_checkpoints(self):
		from saarthierp_payment_management.workflow import engine as eng
		original = eng.act
		seen = {}

		def fake_act(*args, **kwargs):
			seen.update(kwargs)
			return {"ok": True, "workflow": {}}

		eng.act = fake_act
		checkpoints = {"price_check": True, "attachment_check": True}
		try:
			res = api.submit_for_verification("PE-1", 3, idempotency_key="k" * 20, checkpoints=checkpoints)
		finally:
			eng.act = original
		self.assertTrue(res["ok"])
		self.assertEqual(seen["checkpoints"], checkpoints)

	def test_paging_validated(self):
		frappe.session.user = "u@x"
		res = api.list_workflows(limit="abc")
		self.assertEqual(res["error"]["code"], "INVALID_INPUT")

	def test_idempotency_header_fallback(self):
		frappe._headers["X-Idempotency-Key"] = "header-key-1234567890"
		self.assertEqual(api._key(None), "header-key-1234567890")
		self.assertEqual(api._key("body-key-123456789012"), "body-key-123456789012")


class TestNoRealFrappe(unittest.TestCase):
	def test_fake_frappe_in_use(self):
		"""Guarantees these tests never ran against the production Frappe environment."""
		self.assertTrue(getattr(sys.modules["frappe"], "_is_fake", False))
		self.assertIsNone(importlib.util.find_spec("pymysql"), "database driver must not be importable here")


if __name__ == "__main__":
	unittest.main()
