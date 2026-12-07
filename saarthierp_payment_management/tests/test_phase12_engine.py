"""Phase 1.2 engine regression tests (MOCKED: in-memory store; no MariaDB, no Frappe)."""

import unittest

from saarthierp_payment_management import tests  # noqa: F401
from saarthierp_payment_management.constants import ROLE_APPROVER, ROLE_CREATOR, ROLE_VERIFIER
from saarthierp_payment_management.tests.test_engine import Base, key
from saarthierp_payment_management.workflow import engine, errors
from saarthierp_payment_management.workflow import snapshot as snap
from saarthierp_payment_management.workflow import states as S


class TestCompanyChange(Base):
	"""M-01 / audit F-05."""

	def setUp(self):
		super().setUp()
		self.store.add_user("vb@x", {ROLE_VERIFIER, ROLE_APPROVER}, companies=("Company B",))
		self.store.add_user("ab@x", {ROLE_APPROVER}, companies=("Company B",))

	def move(self, pe="PE-1", to="Company B"):
		before = dict(self.store.pe_docs[pe], company=self.store.pes[pe]["company"])
		self.store.pes[pe]["company"] = to
		self.store.pe_docs[pe]["company"] = to
		return engine.on_payment_entry_changed(self.store, "creator@x", pe, before, None)

	def test_change_before_submission_uses_current_company(self):
		self.store.pes["PE-1"]["company"] = "Company B"
		self.store.add_user("creator@x", {ROLE_CREATOR}, companies=("Company A", "Company B"))
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.assertEqual(self.store.get_state("PE-1")["company"], "Company B")

	def test_change_during_review_resets_and_moves_scope(self):
		self.store.add_user("creator@x", {ROLE_CREATOR}, companies=("Company A", "Company B"))
		self.to_pending_approval()
		self.assertEqual(self.move(), "reset")
		st = self.store.get_state("PE-1")
		self.assertEqual((st["company"], st["stage"]), ("Company B", S.PENDING_VERIFICATION))
		moved = [e for e in self.store.list_audit("PE-1") if e["event_type"] == S.EV_COMPANY_CHANGED][-1]
		self.assertIn('"company_changed_from": "Company A"', moved["metadata"])
		self.assertIn('"company_changed_to": "Company B"', moved["metadata"])
		self.assertEqual(moved["company"], "Company B")  # event-time attribution: recorded after the move
		earlier = [e for e in self.store.list_audit("PE-1") if e["event_type"] == S.VERIFY][0]
		self.assertEqual(earlier["company"], "Company A")  # historical context preserved
		# Company A users lose access immediately; Company B users gain it.
		with self.assertRaises(errors.NotFound):
			engine.get_workflow(self.store, "v1@x", "PE-1")
		self.assertEqual([r["payment_entry"] for r in engine.list_workflows(self.store, "v1@x")], [])
		self.assertEqual([r["payment_entry"] for r in engine.list_workflows(self.store, "vb@x")], ["PE-1"])
		self.act("vb@x", S.VERIFY)

	def test_change_while_returned_updates_scope_without_reset(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, reason="fix")
		self.assertEqual(self.move(), "recorded")
		st = self.store.get_state("PE-1")
		self.assertEqual((st["company"], st["stage"]), ("Company B", S.RETURNED))

	def test_stale_record_company_refreshed_by_action_and_never_listed_cross_company(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.store.pes["PE-1"]["company"] = "Company B"  # changed without hooks
		self.assertEqual(engine.list_workflows(self.store, "v1@x"), [])  # live company checked per row
		self.store.add_user("vb@x", {ROLE_VERIFIER}, companies=("Company B",))
		res = self.act("vb@x", S.VERIFY)
		self.assertEqual(self.store.get_state("PE-1")["company"], "Company B")
		self.assertIn(res["workflow"]["stage"], (S.PENDING_APPROVAL, S.PENDING_VERIFICATION))


class TestCrossCompanyMatrix(Base):
	"""Brief §8: Company A users against a Company B payment. Every denial is indistinguishable from 'missing'."""

	def setUp(self):
		super().setUp()
		self.store.add_user("creator.b@x", {ROLE_CREATOR}, companies=("Company B",))
		self.store.add_pe("PE-B1", owner="creator.b@x", company="Company B")
		self.act("creator.b@x", S.SUBMIT_FOR_VERIFICATION, "PE-B1")
		self.missing = None
		try:
			engine.get_workflow(self.store, "v1@x", "PE-NOPE")
		except errors.NotFound as exc:
			self.missing = exc.as_dict()

	def assert_hidden(self, fn):
		with self.assertRaises(errors.NotFound) as ctx:
			fn()
		self.assertEqual(ctx.exception.as_dict(), self.missing)

	def test_company_a_creator_on_company_b_payment(self):
		self.assert_hidden(lambda: engine.get_workflow(self.store, "creator@x", "PE-B1"))
		self.assertEqual(engine.audit_history(self.store, "creator@x", "PE-B1"), [])  # Phase 1.3: empty, not an error
		self.assert_hidden(lambda: engine.act(self.store, "creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-B1", 1, key()))

	def test_company_a_verifier_on_company_b_payment(self):
		self.assert_hidden(lambda: engine.get_workflow(self.store, "v1@x", "PE-B1"))
		self.assert_hidden(lambda: engine.act(self.store, "v1@x", S.VERIFY, "PE-B1", 1, key()))
		self.assertNotIn("PE-B1", [r["payment_entry"] for r in engine.list_workflows(self.store, "v1@x")])

	def test_company_a_approver_on_company_b_payment(self):
		self.assert_hidden(lambda: engine.get_workflow(self.store, "a1@x", "PE-B1"))
		self.assert_hidden(lambda: engine.act(self.store, "a1@x", S.APPROVE, "PE-B1", 1, key()))
		self.assertEqual(engine.audit_history(self.store, "a1@x", "PE-B1"), [])

	def test_company_a_creator_on_own_company_payment(self):
		self.assertEqual(engine.get_workflow(self.store, "creator@x", "PE-1")["stage"], S.DRAFT)


class TestNoGapLocksAndReplay(Base):
	"""M-03 / audit F-07: no locking read of a row that may not exist; replay via the locked state row."""

	def test_no_locking_read_on_absent_rows(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)  # first submission: state absent
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-CV", {"a": 1}, {"a": 2})  # PE without state
		engine.on_payment_entry_submitted(self.store, "x@x", "PE-CV")
		self.to_pending_approval(pe="PE-CV", creator="cv@x", verifier="v2@x")
		self.assertEqual(self.store.locked_absent, [])

	def test_replay_of_latest_request_uses_state_row_even_if_audit_read_is_stale(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		k = key()
		engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 1, k)
		self.store.find_audit_by_key = lambda _k: None  # simulate a stale REPEATABLE READ snapshot
		res = engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 1, k)
		self.assertTrue(res["replayed"])

	def test_older_key_replayed_from_audit(self):
		k = key()
		engine.act(self.store, "creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-1", 0, k)
		self.act("v1@x", S.VERIFY)
		self.assertTrue(engine.act(self.store, "creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-1", 0, k)["replayed"])

	def test_lost_first_insert_race_becomes_version_conflict(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		real = self.store.get_state
		self.store.states_backup = dict(self.store.states)
		self.store.get_state = lambda name, for_update=False: None  # stale read: record "not there"
		try:
			with self.assertRaises(errors.VersionConflict):
				engine.act(self.store, "creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-1", 0, key())
		finally:
			self.store.get_state = real
		self.assertEqual(len([e for e in self.store.audit if e["event_type"] == S.SUBMIT_FOR_VERIFICATION]), 1)


class TestSubmissionPending(Base):
	"""M-04 / audit F-08, F-13, F-16."""

	def test_approval_commits_with_submission_pending_first(self):
		self.store.writes = True
		seen = {}
		original_commit = self.store.commit

		def commit():
			seen["state"] = dict(self.store.states["PE-1"])
			original_commit()
		self.store.commit = commit
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		self.assertEqual((seen["state"]["stage"], seen["state"]["submission_status"]), (S.APPROVED, "Pending"))
		self.assertIsNotNone(seen["state"]["submission_requested_on"])
		self.assertEqual(engine.display_status(seen["state"]), "Submission Pending")
		self.assertEqual(self.stage(), S.SUBMITTED)

	def test_interrupted_submission_is_visible_and_retryable(self):
		self.store.writes = True
		self.to_pending_approval()

		def crash(name):
			raise RuntimeError("worker killed")
		self.store.submit_payment_entry = crash
		with self.assertRaises(RuntimeError):
			self.act("a1@x", S.APPROVE)
		st = self.store.get_state("PE-1")
		self.assertEqual((st["stage"], st["submission_status"]), (S.APPROVED, "Pending"))
		view = engine.get_workflow(self.store, "a2@x", "PE-1")
		self.assertEqual(view["display_status"], "Submission Pending")
		self.assertNotIn("Submitted", view["display_status"].replace("Submission", ""))
		pending = engine.list_workflows(self.store, "a2@x", submission_status="Pending")
		self.assertEqual([r["payment_entry"] for r in pending], ["PE-1"])
		self.assertIn(S.APPROVE, self.events())  # approval not lost
		del self.store.submit_payment_entry  # restore the class method
		self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.stage(), S.SUBMITTED)

	def test_deadlock_during_submission_recorded_without_resubmitting(self):
		self.store.writes = True
		self.store.submit_failures.append("DEADLOCK")
		self.to_pending_approval()
		res = self.act("a1@x", S.APPROVE)
		self.assertEqual(res["workflow"]["stage"], S.SUBMISSION_FAILED)
		self.assertEqual(res["workflow"]["submission_error"]["code"], "DATABASE_CONFLICT")
		self.assertEqual((self.store.submit_calls, self.store.rollbacks), (["PE-1"], 1))
		self.assertIn(S.APPROVE, self.events())
		self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.stage(), S.SUBMITTED)

	def test_display_status_never_claims_submission_when_writes_off(self):
		self.to_pending_approval()
		res = self.act("a1@x", S.APPROVE)
		self.assertEqual(res["workflow"]["display_status"], "Approved - Submission Blocked (Financial Writes Disabled)")
		self.assertEqual(self.store.submit_calls, [])


class TestSupplierBankDetailDecision(Base):
	"""Owner decision D-04: Supplier Bank Account master changes do NOT restart the workflow (accepted risk).
	The Payment Entry's own `party_bank_account` selection stays under the normal snapshot rules."""

	def setUp(self):
		super().setUp()
		self.store.bank_accounts = {"BA-1": {"bank_account_no": "111", "branch_code": "IFSC0001", "iban": "IN00AAA",
			"account_name": "Supplier Pvt Ltd", "bank": "Bank A", "is_default": 1, "disabled": 0}}
		self.store.add_pe("PE-B", owner="creator@x", party_bank_account="BA-1")

	def test_master_changes_do_not_reset_or_revoke(self):
		self.to_pending_approval(pe="PE-B")
		for field, value in (("bank_account_no", "999"), ("branch_code", "IFSC9999"), ("iban", "IN99ZZZ"),
			("account_name", "Someone Else"), ("bank", "Bank Z"), ("is_default", 0)):
			self.store.bank_accounts["BA-1"][field] = value
		self.assertEqual(self.stage("PE-B"), S.PENDING_APPROVAL)  # verification still valid
		self.act("a1@x", S.APPROVE, "PE-B")  # backstop hash unchanged: approval proceeds
		self.assertEqual(self.stage("PE-B"), S.APPROVED)
		self.store.bank_accounts["BA-1"]["bank_account_no"] = "000"  # after approval
		self.assertEqual(self.stage("PE-B"), S.APPROVED)  # approval not revoked
		self.assertNotIn(S.EV_WORKFLOW_RESET, self.events("PE-B"))

	def test_master_fields_are_not_part_of_the_snapshot(self):
		before = snap.snapshot_hash(self.store.pe_docs["PE-B"])
		self.store.bank_accounts["BA-1"]["iban"] = "CHANGED"
		self.assertEqual(before, snap.snapshot_hash(self.store.pe_docs["PE-B"]))

	def test_changing_the_payment_entry_destination_still_resets(self):
		self.to_pending_approval(pe="PE-B")
		res = engine.on_payment_entry_changed(self.store, "creator@x", "PE-B", {"party_bank_account": "BA-1"},
			{"party_bank_account": "BA-2"})
		self.assertEqual(res, "reset")

	def test_out_of_band_destination_change_caught_by_backstop(self):
		self.to_pending_approval(pe="PE-B")
		self.store.pe_docs["PE-B"]["party_bank_account"] = "BA-2"
		res = self.act("a1@x", S.APPROVE, "PE-B")
		self.assertEqual(res["error"]["code"], "PAYMENT_CHANGED")


class TestSnapshotNormalisation(unittest.TestCase):
	"""M-05 / audit F-09, F-17."""

	def test_float_precision_and_bool_normalised(self):
		self.assertEqual(snap.changed_fields({"paid_amount": 100.0000000001, "apply_tds": True},
			{"paid_amount": 100, "apply_tds": 1}), [])
		self.assertEqual(snap.changed_fields({"paid_amount": 100.01}, {"paid_amount": 100.02}), ["paid_amount"])

	def test_system_generated_flag_excluded_and_dead_config_removed(self):
		self.assertEqual(snap.changed_fields({"payment_term_discounts_calculated": 0},
			{"payment_term_discounts_calculated": 1}), [])
		self.assertFalse(hasattr(snap, "VOLATILE_PARENT_FIELDS"))

	def test_party_bank_account_link_is_material(self):
		self.assertEqual(snap.changed_fields({"party_bank_account": "BA-1"}, {"party_bank_account": "BA-2"}),
			["party_bank_account"])


if __name__ == "__main__":
	unittest.main()
