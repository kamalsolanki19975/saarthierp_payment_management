"""0.2.0-rc.4: D-1 submission guard (pure decision + hook wrapper on the fake Frappe) and D-2 reference requirements.
Kinds: pure unit, mocked (fake frappe), static. Real-site checks: tests/integration/it_saas_site.py (rolled back)."""

import ast
import json
import pathlib
import types
import unittest

from saarthierp_payment_management import tests  # noqa: F401

import frappe  # the fake module installed by tests/__init__.py

from saarthierp_payment_management import saas_logic, submission_guard
from saarthierp_payment_management.workflow import snapshot as snap
from saarthierp_payment_management.workflow import states as S

PKG = pathlib.Path(__file__).resolve().parents[1]
PE = {"name": "PE-1", "payment_type": "Pay", "party_type": "Supplier", "company": "A"}


def approved_state(**kw):
	return {"payment_entry": "PE-1", "company": "A", "stage": S.APPROVED, "approval_status": "Approved", "approver": "a@x",
		"creator": "c@x", "verifier": "v@x", "snapshot_hash": "H1", "cycle": 2, **kw}


APPROVE_EVENT = [{"event_type": S.APPROVE, "actor": "a@x", "cycle": 2}]


def ev(pe=None, state="default", events=APPROVE_EVENT, engine=True, writes=True, snap="H1"):
	return submission_guard.evaluate(pe or PE, approved_state() if state == "default" else state, events, engine, writes, snap)


class TestGuardDecision(unittest.TestCase):
	def test_valid_saarthierp_posting_passes(self):
		self.assertEqual(ev(), (True, "approved"))
		self.assertEqual(ev(state=approved_state(stage=S.SUBMISSION_FAILED)), (True, "approved"))  # safe retry

	def test_direct_submission_always_refused(self):
		# Desk, REST, RPC, jobs, scripts: no engine context -> refused even for a perfectly approved payment
		self.assertEqual(ev(engine=False), (False, "not_through_saarthierp"))

	def test_financial_writes_off_refused(self):
		self.assertEqual(ev(writes=False), (False, "financial_writes_disabled"))

	def test_missing_or_foreign_workflow(self):
		self.assertEqual(ev(state=None), (False, "no_workflow"))
		self.assertEqual(ev(state=approved_state(payment_entry="PE-2")), (False, "workflow_mismatch"))  # approval of another PE
		self.assertEqual(ev(state=approved_state(company="B")), (False, "company_mismatch"))
		self.assertEqual(ev(pe={**PE, "company": None}), (False, "company_mismatch"))

	def test_not_approved_stages(self):
		for stage, status in ((S.REJECTED, "Rejected"), (S.RETURNED, "Pending"), (S.PENDING_APPROVAL, "Pending"),
				(S.PENDING_VERIFICATION, "Not Started"), (S.DRAFT, "Not Started"), (S.CLOSED_INELIGIBLE, "Approved"),
				(S.APPROVED, "Revoked"), (S.CANCELLED, "Approved"), (S.SUBMITTED, "Approved")):
			self.assertEqual(ev(state=approved_state(stage=stage, approval_status=status)), (False, "not_approved"), stage)

	def test_separation_of_duties(self):
		self.assertEqual(ev(state=approved_state(approver="c@x")), (False, "separation_of_duties"))
		self.assertEqual(ev(state=approved_state(approver="v@x")), (False, "separation_of_duties"))
		self.assertEqual(ev(state=approved_state(approver=None)), (False, "separation_of_duties"))

	def test_changed_after_approval(self):
		self.assertEqual(ev(snap="H2"), (False, "changed_since_approval"))
		self.assertEqual(ev(snap=None), (False, "changed_since_approval"))
		self.assertEqual(ev(state=approved_state(snapshot_hash=None)), (False, "changed_since_approval"))

	def test_replayed_or_missing_approval_record(self):
		self.assertEqual(ev(events=[]), (False, "no_approval_record"))
		self.assertEqual(ev(events=[{"event_type": S.APPROVE, "actor": "a@x", "cycle": 1}]), (False, "no_approval_record"))  # old cycle
		self.assertEqual(ev(events=[{"event_type": S.APPROVE, "actor": "other@x", "cycle": 2}]), (False, "no_approval_record"))
		self.assertEqual(ev(events=[{"event_type": S.VERIFY, "actor": "a@x", "cycle": 2}]), (False, "no_approval_record"))

	def test_other_payment_types_untouched(self):
		for pt, party in (("Receive", "Supplier"), ("Receive", "Customer"), ("Internal Transfer", None), ("Pay", "Employee"),
				("Pay", "Customer"), ("Pay", "Shareholder")):
			self.assertEqual(ev(pe={**PE, "payment_type": pt, "party_type": party}, engine=False, writes=False, state=None),
				(True, "out_of_scope"), (pt, party))

	def test_messages_reveal_no_internals(self):
		for code, text in submission_guard.MESSAGES.items():
			for word in ("snapshot", "hash", "flag", "engine", "cycle", "workflow_state", "frappe"):
				self.assertNotIn(word, text.lower(), code)


class TestGuardHook(unittest.TestCase):
	"""The hook on the fake Frappe: reads the authoritative records, refuses with a ValidationError, logs the refusal."""

	def setUp(self):
		from saarthierp_payment_management.workflow import store as store_module

		self.store_module = store_module
		self.saved = (store_module.FrappeStore.get_state, store_module.FrappeStore.list_audit,
			store_module.FrappeStore.payment_snapshot_hash, store_module.FrappeStore.engine_submission_in_progress, frappe.logger)
		self.state = approved_state()
		self.calls = []
		store_module.FrappeStore.get_state = lambda s, name, for_update=False: (self.calls.append(("state", name, for_update)), self.state and dict(self.state))[1]
		store_module.FrappeStore.list_audit = lambda s, name, cycle=None, **k: [dict(e) for e in APPROVE_EVENT]
		store_module.FrappeStore.payment_snapshot_hash = lambda s, name: "H1"
		self.engine = False
		store_module.FrappeStore.engine_submission_in_progress = lambda s, name: self.engine
		self.logged = []
		frappe.logger = lambda *a, **k: types.SimpleNamespace(error=self.logged.append)  # ERROR: Frappe's default logger level
		frappe.conf["saarthierp_payments_financial_writes"] = 0

	def tearDown(self):
		sm = self.store_module.FrappeStore
		sm.get_state, sm.list_audit, sm.payment_snapshot_hash, sm.engine_submission_in_progress, frappe.logger = self.saved
		frappe.conf.pop("saarthierp_payments_financial_writes", None)

	def doc(self, **kw):
		return frappe._dict({"name": "PE-1", "payment_type": "Pay", "party_type": "Supplier", "company": "A", **kw})

	def test_direct_submission_raises_and_is_logged_without_payload(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			submission_guard.payment_entry_before_submit(self.doc())
		self.assertIn("cannot be submitted directly", str(ctx.exception))
		rec = json.loads(self.logged[0])
		self.assertEqual((rec["event"], rec["code"], rec["payment_entry"], rec["company"]), ("payment_submission_refused", "not_through_saarthierp", "PE-1", "A"))
		self.assertEqual(set(rec), {"event", "code", "payment_entry", "company", "user", "source", "workflow_stage", "at"})
		self.assertEqual(self.calls, [("state", "PE-1", False)])  # no locking read outside the engine: no gap lock

	def test_engine_posting_with_writes_on_passes(self):
		self.engine = True
		frappe.conf["saarthierp_payments_financial_writes"] = 1
		self.assertIsNone(submission_guard.payment_entry_before_submit(self.doc()))
		self.assertEqual(self.calls, [("state", "PE-1", True)])  # locking read inside the engine's transaction
		self.assertEqual(self.logged, [])

	def test_engine_posting_with_writes_off_refused(self):
		self.engine = True
		with self.assertRaises(frappe.ValidationError):
			submission_guard.payment_entry_before_submit(self.doc())

	def test_engine_posting_of_stale_approval_refused(self):
		self.engine = True
		frappe.conf["saarthierp_payments_financial_writes"] = 1
		self.store_module.FrappeStore.payment_snapshot_hash = lambda s, name: "CHANGED"
		with self.assertRaises(frappe.ValidationError) as ctx:
			submission_guard.payment_entry_before_submit(self.doc())
		self.assertIn("changed after it was approved", str(ctx.exception))

	def test_engine_posting_uses_locked_pre_save_snapshot_before_erp_refresh(self):
		self.engine = True
		frappe.conf["saarthierp_payments_financial_writes"] = 1

		class BeforeSave:
			def as_dict(self):
				return {"name": "PE-1", "payment_type": "Pay", "party_type": "Supplier", "company": "A",
					"references": [{"reference_name": "PI-1", "allocated_amount": 100, "outstanding_amount": 100}]}

		self.state["snapshot_hash"] = snap.snapshot_hash(BeforeSave().as_dict())
		doc = self.doc()
		doc.get_doc_before_save = lambda: BeforeSave()
		self.store_module.FrappeStore.payment_snapshot_hash = lambda s, name: "ERPNext-refreshed-child-values"
		self.assertIsNone(submission_guard.payment_entry_before_submit(doc))

	def test_engine_posting_still_rejects_an_edit_in_the_pre_save_snapshot(self):
		self.engine = True
		frappe.conf["saarthierp_payments_financial_writes"] = 1

		class BeforeSave:
			def as_dict(self):
				return {"name": "PE-1", "payment_type": "Pay", "party_type": "Supplier", "company": "A",
					"paid_amount": 200}

		doc = self.doc()
		doc.get_doc_before_save = lambda: BeforeSave()
		with self.assertRaises(frappe.ValidationError) as ctx:
			submission_guard.payment_entry_before_submit(doc)
		self.assertIn("changed after it was approved", str(ctx.exception))

	def test_other_types_never_read_or_refused(self):
		for pt, party in (("Receive", "Supplier"), ("Receive", "Customer"), ("Internal Transfer", None), ("Pay", "Employee")):
			self.assertIsNone(submission_guard.payment_entry_before_submit(self.doc(payment_type=pt, party_type=party)))
		self.assertEqual(self.calls, [])


class TestGuardWiring(unittest.TestCase):
	def test_hook_registered_for_payment_entry_before_submit_only(self):
		tree = ast.parse((PKG / "hooks.py").read_text())
		node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "doc_events")
		events = ast.literal_eval(node.value)["Payment Entry"]
		self.assertEqual(events["before_submit"], "saarthierp_payment_management.submission_guard.payment_entry_before_submit")
		self.assertNotIn("before_cancel", events)  # standard cancellation is unchanged

	def test_no_bypass_inputs(self):
		src = (PKG / "submission_guard.py").read_text()
		for bad in ("form_dict", "request.args", "get_request_header", "doc.get(\"approved", "custom_approved"):
			self.assertNotIn(bad, src)  # the decision never uses client-supplied values


class TestReferenceRequirements(unittest.TestCase):
	def test_account_type_decides_not_mode_name(self):
		modes = [{"name": "Bank", "type": "Cash"}, {"name": "RTGS", "type": "Cash"}, {"name": "Cheque", "type": "Bank"},
			{"name": "Cash", "type": "Cash"}, {"name": "Card", "type": "Bank"}]
		accounts = [{"parent": "Bank", "company": "A", "default_account": "BANK-A"}, {"parent": "RTGS", "company": "A", "default_account": "BANK-A"},
			{"parent": "Cheque", "company": "A", "default_account": "BANK-A"}, {"parent": "Cash", "company": "A", "default_account": "CASH-A"},
			{"parent": "Card", "company": "A", "default_account": None}]
		r = saas_logic.reference_requirements(modes, accounts, {"BANK-A": "Bank", "CASH-A": "Cash"})
		self.assertEqual({m: v["reference_required"].get("A") for m, v in r.items()}, {"Bank": True, "RTGS": True, "Cheque": True, "Cash": False, "Card": False})
		self.assertFalse(r["Card"]["account_configured"]["A"])
		self.assertEqual(r["Bank"]["reference_required"].get("B"), None)  # no account for company B: not configured


class TestLogLevels(unittest.TestCase):
	def test_application_logs_are_written_at_error_level(self):
		"""Frappe's application loggers drop records below ERROR by default (verified on the real site), so every
		structured log call in runtime code must use .error()."""
		for path in PKG.rglob("*.py"):
			if "tests" in path.relative_to(PKG).parts:
				continue
			for node in ast.walk(ast.parse(path.read_text())):
				if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("warning", "info", "debug"):
					inner = node.func.value
					if isinstance(inner, ast.Call) and getattr(inner.func, "attr", None) == "logger":
						self.fail(f"logger .{node.func.attr}() in {path.name} would be dropped")
