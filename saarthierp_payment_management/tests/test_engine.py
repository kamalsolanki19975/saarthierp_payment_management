"""Workflow engine tests against the in-memory store (MOCKED: no database, no Frappe)."""

import itertools
import json
import threading
import unittest

from saarthierp_payment_management import tests  # noqa: F401  (installs fake frappe)
from saarthierp_payment_management.constants import ROLE_APPROVER, ROLE_CREATOR, ROLE_VERIFIER
from saarthierp_payment_management.tests.memory_store import InMemoryStore
from saarthierp_payment_management.workflow import engine, errors
from saarthierp_payment_management.workflow import states as S

_keys = itertools.count(1)


def key():
	return f"test-key-{next(_keys):08d}-abcdef"


class Base(unittest.TestCase):
	def setUp(self):
		s = self.store = InMemoryStore()
		s.add_user("creator@x", {ROLE_CREATOR})
		s.add_user("creator2@x", {ROLE_CREATOR})
		s.add_user("v1@x", {ROLE_VERIFIER})
		s.add_user("v2@x", {ROLE_VERIFIER})
		s.add_user("a1@x", {ROLE_APPROVER})
		s.add_user("a2@x", {ROLE_APPROVER})
		s.add_user("cv@x", {ROLE_CREATOR, ROLE_VERIFIER})
		s.add_user("va@x", {ROLE_VERIFIER, ROLE_APPROVER})
		s.add_user("vb@x", {ROLE_VERIFIER, ROLE_APPROVER}, companies=("Company B",))
		s.add_user("nocompany@x", {ROLE_VERIFIER, ROLE_APPROVER}, companies=())
		s.add_user("generic@x", {"Verify", "Verify 2", "Verify PI", "Accounts User"})
		s.add_pe("PE-1", owner="creator@x")
		s.add_pe("PE-CV", owner="cv@x")

	def act(self, user, action, pe="PE-1", version=None, k=None, **kw):
		if version is None:
			st = self.store.get_state(pe)
			version = st["version"] if st else 0
		return engine.act(self.store, user, action, pe, version, k or key(), **kw)

	def to_pending_approval(self, pe="PE-1", creator="creator@x", verifier="v1@x"):
		self.act(creator, S.SUBMIT_FOR_VERIFICATION, pe)
		self.act(verifier, S.VERIFY, pe, comment="Checked against invoice")

	def stage(self, pe="PE-1"):
		return self.store.get_state(pe)["stage"]

	def events(self, pe="PE-1"):
		return [e["event_type"] for e in self.store.list_audit(pe)]


class TestHappyPathAndStates(Base):
	def test_full_flow_with_financial_writes_off(self):
		"""Submit -> verify -> approve; writes OFF keeps the PE unsubmitted and records the block."""
		self.to_pending_approval()
		res = self.act("a1@x", S.APPROVE, comment="OK")
		self.assertEqual(res["workflow"]["stage"], S.APPROVED)
		self.assertEqual(res["workflow"]["submission_status"], "Blocked - Financial Writes Disabled")
		self.assertEqual(self.store.submit_calls, [])
		self.assertEqual(self.store.pes["PE-1"]["docstatus"], 0)
		self.assertEqual(self.events(), [S.SUBMIT_FOR_VERIFICATION, S.VERIFY, S.EV_ROUTED_TO_APPROVAL, S.APPROVE,
			S.EV_SUBMISSION_BLOCKED])

	def test_verification_completed_is_recorded_then_routed(self):
		"""Verification Completed is a recorded state; the item is routed to Pending Approval atomically."""
		self.to_pending_approval()
		evs = self.store.list_audit("PE-1")
		self.assertEqual((evs[1]["from_state"], evs[1]["to_state"]), (S.PENDING_VERIFICATION, S.VERIFICATION_COMPLETED))
		self.assertEqual((evs[2]["from_state"], evs[2]["to_state"]), (S.VERIFICATION_COMPLETED, S.PENDING_APPROVAL))
		self.assertEqual(self.stage(), S.PENDING_APPROVAL)

	def test_state_holds_no_financial_values(self):
		"""The workflow record stores metadata only (no amount, supplier or ledger values)."""
		self.to_pending_approval()
		state = self.store.get_state("PE-1")
		for forbidden in ("paid_amount", "amount", "party", "supplier", "outstanding", "total"):
			self.assertFalse(any(forbidden in k for k in state), forbidden)

	def test_draft_payment_reports_draft(self):
		"""A PE never submitted for verification reports stage Draft."""
		self.assertEqual(engine.get_workflow(self.store, "creator@x", "PE-1")["stage"], S.DRAFT)


class TestRoleEligibility(Base):
	def test_only_creator_role_can_initiate(self):
		"""Verifier/Approver roles cannot initiate a payment request."""
		self.store.add_pe("PE-V", owner="v1@x")
		with self.assertRaises(errors.NotPermitted):
			self.act("v1@x", S.SUBMIT_FOR_VERIFICATION, "PE-V")

	def test_generic_verify_roles_grant_nothing(self):
		"""Verify / Verify 2 / Verify PI / Accounts User do not grant SaarthiERP actions."""
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		for action, kw in ((S.VERIFY, {}), (S.RETURN, {"reason": "x"}), (S.APPROVE, {}), (S.REJECT, {"reason": "x"})):
			with self.assertRaises(errors.NotPermitted, msg=action):
				self.act("generic@x", action, **kw)

	def test_only_original_creator_submits(self):
		"""Another Payment Creator cannot submit someone else's PE; it is not even visible to them (Not Found)."""
		with self.assertRaises(errors.NotFound):
			self.act("creator2@x", S.SUBMIT_FOR_VERIFICATION)

	def test_creator_who_can_view_still_cannot_submit_others(self):
		"""A Creator who also verifies (so can see the PE) still cannot initiate another creator's payment."""
		with self.assertRaises(errors.NotPermitted):
			self.act("cv@x", S.SUBMIT_FOR_VERIFICATION)

	def test_creator_needs_write_permission(self):
		"""Standard document permission is required in addition to the role."""
		self.store.denied.add(("creator@x", "PE-1", "write"))
		with self.assertRaises(errors.NotFound):
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)

	def test_verifier_cannot_approve(self):
		self.to_pending_approval()
		with self.assertRaises(errors.NotPermitted):
			self.act("v2@x", S.APPROVE)

	def test_approver_cannot_verify(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.NotPermitted):
			self.act("a1@x", S.VERIFY)


class TestSeparationOfDuties(Base):
	def test_creator_may_verify_own_payment(self):
		"""Creator and Verifier may be the same person."""
		self.act("cv@x", S.SUBMIT_FOR_VERIFICATION, "PE-CV")
		self.act("cv@x", S.VERIFY, "PE-CV")
		self.assertEqual(self.stage("PE-CV"), S.PENDING_APPROVAL)

	def test_approver_must_differ_from_verifier(self):
		"""A user holding Verifier and Approver roles cannot approve what they verified."""
		self.to_pending_approval(verifier="va@x")
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("va@x", S.APPROVE)
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("va@x", S.REJECT, reason="no")

	def test_approver_must_differ_from_creator(self):
		self.store.add_user("ca@x", {ROLE_CREATOR, ROLE_APPROVER})
		self.store.add_pe("PE-CA", owner="ca@x")
		self.act("ca@x", S.SUBMIT_FOR_VERIFICATION, "PE-CA")
		self.act("v1@x", S.VERIFY, "PE-CA")
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("ca@x", S.APPROVE, "PE-CA")

	def test_allowed_actions_hide_conflicting_approval(self):
		"""The workflow view does not offer approve/reject to a conflicted user."""
		self.to_pending_approval(verifier="va@x")
		self.assertEqual(engine.get_workflow(self.store, "va@x", "PE-1")["allowed_actions"], [])
		self.assertEqual(engine.get_workflow(self.store, "a1@x", "PE-1")["allowed_actions"], [S.APPROVE, S.REJECT])


class TestCompanyIsolation(Base):
	def test_other_company_cannot_read(self):
		"""Direct read of another company's payment is indistinguishable from a missing one."""
		with self.assertRaises(errors.NotFound):
			engine.get_workflow(self.store, "vb@x", "PE-1")
		# Phase 1.3 (OWN-D-06): audit history filters by event-time company; another company's events -> empty list,
		# identical to a missing payment.
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.assertEqual(engine.audit_history(self.store, "vb@x", "PE-1"), [])
		self.assertEqual(engine.audit_history(self.store, "vb@x", "PE-DOES-NOT-EXIST"), [])

	def test_other_company_cannot_act(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.NotFound):
			self.act("vb@x", S.VERIFY)
		self.assertEqual(self.stage(), S.PENDING_VERIFICATION)

	def test_no_company_permission_fails_closed(self):
		"""A user without any Company User Permission gets nothing (fail-closed)."""
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.NotFound):
			self.act("nocompany@x", S.VERIFY)
		self.assertEqual(engine.list_workflows(self.store, "nocompany@x"), [])

	def test_missing_payment_same_error_as_out_of_scope(self):
		with self.assertRaises(errors.NotFound) as missing:
			engine.get_workflow(self.store, "v1@x", "PE-DOES-NOT-EXIST")
		with self.assertRaises(errors.NotFound) as hidden:
			engine.get_workflow(self.store, "vb@x", "PE-1")
		self.assertEqual(missing.exception.as_dict(), hidden.exception.as_dict())

	def test_list_is_company_scoped_and_creator_sees_own(self):
		self.store.add_pe("PE-B", owner="creatorb@x", company="Company B")
		self.store.add_user("creatorb@x", {ROLE_CREATOR}, companies=("Company B",))
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("creatorb@x", S.SUBMIT_FOR_VERIFICATION, "PE-B")
		self.act("cv@x", S.SUBMIT_FOR_VERIFICATION, "PE-CV")
		self.assertEqual({r["payment_entry"] for r in engine.list_workflows(self.store, "v1@x")}, {"PE-1", "PE-CV"})
		self.assertEqual({r["payment_entry"] for r in engine.list_workflows(self.store, "vb@x")}, {"PE-B"})
		self.assertEqual({r["payment_entry"] for r in engine.list_workflows(self.store, "creator@x")}, {"PE-1"})

	def test_list_rechecks_document_permission(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.store.denied.add(("v1@x", "PE-1", "read"))
		self.assertEqual(engine.list_workflows(self.store, "v1@x"), [])

	def test_creator_cannot_view_others_payment(self):
		self.store.add_pe("PE-2", owner="creator2@x")
		with self.assertRaises(errors.NotFound):
			engine.get_workflow(self.store, "creator@x", "PE-2")

	def test_guest_refused(self):
		with self.assertRaises(errors.NotPermitted):
			engine.get_workflow(self.store, "Guest", "PE-1")


class TestFirstActionWins(Base):
	def test_second_verifier_sees_completed_action(self):
		"""Both verifiers loaded version 1; the later one is refused with actor, time and comment."""
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.VERIFY, version=1, comment="Looks right")
		with self.assertRaises(errors.AlreadyActed) as ctx:
			self.act("v2@x", S.RETURN, version=1, reason="Wrong amount")
		d = ctx.exception.details
		self.assertEqual((d["decision"], d["by"], d["comment"]), ("Verified", "v1@x", "Looks right"))
		self.assertIsNotNone(d["at"])
		self.assertEqual(self.stage(), S.PENDING_APPROVAL)

	def test_return_then_verify_refused(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, version=1, reason="Attach invoice")
		with self.assertRaises(errors.AlreadyActed) as ctx:
			self.act("v2@x", S.VERIFY, version=1)
		self.assertEqual(ctx.exception.details["decision"], "Returned")

	def test_approve_versus_reject(self):
		self.to_pending_approval()
		v = self.store.get_state("PE-1")["version"]
		self.act("a1@x", S.REJECT, version=v, reason="Duplicate of PE-0")
		with self.assertRaises(errors.AlreadyActed) as ctx:
			self.act("a2@x", S.APPROVE, version=v)
		self.assertEqual((ctx.exception.details["decision"], ctx.exception.details["by"]), ("Rejected", "a1@x"))
		self.assertEqual(self.stage(), S.REJECTED)

	def test_threaded_verifier_race_single_winner(self):
		"""MOCKED concurrency: 6 threads try to verify at once; exactly one succeeds."""
		for i in range(6):
			self.store.add_user(f"race{i}@x", {ROLE_VERIFIER})
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		results, barrier = [], threading.Barrier(6)

		def worker(i):
			barrier.wait()
			try:
				engine.act(self.store, f"race{i}@x", S.VERIFY, "PE-1", 1, key())
				results.append("ok")
			except (errors.AlreadyActed, errors.VersionConflict) as exc:
				results.append(exc.code)

		threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
		for t in threads:
			t.start()
		for t in threads:
			t.join(10)
		self.assertEqual(results.count("ok"), 1)
		self.assertEqual(len(results), 6)
		self.assertEqual(self.events().count(S.VERIFY), 1)

	def test_threaded_approve_reject_race(self):
		"""MOCKED concurrency: approvers race approve vs reject; one decision, one audit decision event."""
		self.to_pending_approval()
		v = self.store.get_state("PE-1")["version"]
		results, barrier = [], threading.Barrier(2)

		def worker(user, action, kw):
			barrier.wait()
			try:
				engine.act(self.store, user, action, "PE-1", v, key(), **kw)
				results.append(action)
			except errors.AlreadyActed:
				results.append("refused")

		ts = [threading.Thread(target=worker, args=("a1@x", S.APPROVE, {})),
			threading.Thread(target=worker, args=("a2@x", S.REJECT, {"reason": "no"}))]
		for t in ts:
			t.start()
		for t in ts:
			t.join(10)
		self.assertEqual(results.count("refused"), 1)
		decisions = [e for e in self.events() if e in (S.APPROVE, S.REJECT)]
		self.assertEqual(len(decisions), 1)


class TestIdempotency(Base):
	def test_duplicate_click_replays(self):
		"""Same key, same request: the second call replays; one audit event only."""
		self.to_pending_approval()
		v, k = self.store.get_state("PE-1")["version"], key()
		first = engine.act(self.store, "a1@x", S.APPROVE, "PE-1", v, k)
		second = engine.act(self.store, "a1@x", S.APPROVE, "PE-1", v, k)
		self.assertFalse(first["replayed"])
		self.assertTrue(second["replayed"])
		self.assertEqual(self.events().count(S.APPROVE), 1)

	def test_key_reused_for_different_request(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		k = key()
		engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 1, k, comment="a")
		with self.assertRaises(errors.IdempotencyConflict):
			engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 1, k, comment="different")

	def test_key_reused_by_other_user(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		k = key()
		engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 1, k)
		with self.assertRaises(errors.IdempotencyConflict):
			engine.act(self.store, "v2@x", S.VERIFY, "PE-1", 1, k)

	def test_creator_checkpoints_are_persisted_audited_and_role_filtered(self):
		self.store.pe_docs["PE-1"]["references"] = [
			{"reference_doctype": "Purchase Invoice", "reference_name": "PI-1"},
		]
		creator_checkpoints = {"price_check": True, "attachment_check": True}
		verifier_checkpoints = {"quality_check": True, "quantity_check": True, "ledger_check": True,
			"no_debit_note_applied": True}
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, checkpoints=creator_checkpoints)
		creator_view = engine.get_workflow(self.store, "creator@x", "PE-1")
		self.assertNotIn("quality_check", creator_view)
		verifier_view = engine.get_workflow(self.store, "v1@x", "PE-1")
		self.assertTrue(verifier_view["price_check"])
		self.assertTrue(verifier_view["attachment_check"])
		with self.assertRaises(errors.InvalidInput):
			self.act("v1@x", S.VERIFY, checkpoints={**creator_checkpoints, **verifier_checkpoints,
				"price_check": False})
		self.act("v1@x", S.VERIFY, checkpoints={**creator_checkpoints, **verifier_checkpoints})
		state = self.store.get_state("PE-1")
		self.assertTrue(state["quality_check"])
		self.assertTrue(state["attachment_check"])
		self.assertTrue(state["price_check"])
		submit_event = next(event for event in self.store.list_audit("PE-1")
			if event["event_type"] == S.SUBMIT_FOR_VERIFICATION)
		self.assertEqual(json.loads(submit_event["metadata"])["checkpoints"], creator_checkpoints)
		verify_event = next(event for event in self.store.list_audit("PE-1") if event["event_type"] == S.VERIFY)
		self.assertEqual(json.loads(verify_event["metadata"])["checkpoints"], verifier_checkpoints)
		approver_view = engine.get_workflow(self.store, "a1@x", "PE-1")
		self.assertTrue(approver_view["quality_check"])
		self.assertTrue(approver_view["price_check"])
		creator_history = engine.audit_history(self.store, "creator@x", "PE-1")
		creator_verify_event = next(event for event in creator_history if event["event_type"] == S.VERIFY)
		self.assertIsNone(creator_verify_event["metadata"])

	def test_checkpoint_values_are_validated_and_included_in_idempotency_hash(self):
		self.store.pe_docs["PE-1"]["references"] = [
			{"reference_doctype": "Purchase Invoice", "reference_name": "PI-1"},
		]
		k = key()
		checkpoints = {"price_check": True, "attachment_check": True}
		with self.assertRaises(errors.InvalidInput):
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, checkpoints={"not_a_checkpoint": True})
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, k=k, checkpoints=checkpoints)
		with self.assertRaises(errors.IdempotencyConflict):
			engine.act(self.store, "creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-1", 1, k,
				checkpoints={**checkpoints, "price_check": False})

	def test_duplicate_reject_requests(self):
		self.to_pending_approval()
		v, k = self.store.get_state("PE-1")["version"], key()
		engine.act(self.store, "a1@x", S.REJECT, "PE-1", v, k, reason="dup")
		res = engine.act(self.store, "a1@x", S.REJECT, "PE-1", v, k, reason="dup")
		self.assertTrue(res["replayed"])
		self.assertEqual(self.events().count(S.REJECT), 1)

	def test_double_click_with_new_key_refused(self):
		"""A second click that generated a new key cannot act twice (stage already completed)."""
		self.to_pending_approval()
		v = self.store.get_state("PE-1")["version"]
		self.act("a1@x", S.APPROVE, version=v)
		with self.assertRaises(errors.AlreadyActed):
			self.act("a1@x", S.APPROVE, version=v)

	def test_missing_or_bad_key_refused(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		for bad in (None, "", "short", "x" * 65, "has space in it here!", 12345):
			with self.assertRaises(errors.InvalidInput, msg=repr(bad)):
				engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 1, bad)

	def test_stale_version_refused(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.VersionConflict):
			self.act("v1@x", S.VERIFY, version=0)
		with self.assertRaises(errors.InvalidInput):
			self.act("v1@x", S.VERIFY, version="abc")


class TestMandatoryReviewCheckpoints(Base):
	def test_purchase_invoice_checks_must_all_be_checked_before_submission(self):
		self.store.pe_docs["PE-1"]["references"] = [
			{"reference_doctype": "Purchase Invoice", "reference_name": "PI-1"},
		]
		partial = {"price_check": True, "attachment_check": False}
		with self.assertRaises(errors.InvalidInput):
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, checkpoints=partial)
		self.assertIsNone(self.store.get_state("PE-1"))

		partial["attachment_check"] = True
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, checkpoints=partial)
		self.assertEqual(self.stage(), S.PENDING_VERIFICATION)
		verifier_partial = {"quality_check": True, "quantity_check": True, "ledger_check": False,
			"no_debit_note_applied": True}
		with self.assertRaises(errors.InvalidInput):
			self.act("v1@x", S.VERIFY, checkpoints=verifier_partial)
		verifier_partial["ledger_check"] = True
		self.act("v1@x", S.VERIFY, checkpoints={**partial, **verifier_partial})
		self.assertEqual(self.stage(), S.PENDING_APPROVAL)

	def test_purchase_order_checks_are_set_by_creator_and_read_only_for_reviewer_actions(self):
		self.store.pe_docs["PE-1"]["references"] = [
			{"reference_doctype": "Purchase Order", "reference_name": "PO-1"},
		]
		creator_checkpoints = {"price_check": True, "attachment_check": True}
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, checkpoints=creator_checkpoints)
		with self.assertRaises(errors.InvalidInput):
			self.act("v1@x", S.VERIFY, checkpoints={**creator_checkpoints, "price_check": False,
				"costing_check": True})
		self.act("v1@x", S.VERIFY, checkpoints={**creator_checkpoints, "costing_check": True})

		state = self.store.get_state("PE-1")
		state["costing_check"] = False
		self.store.save_state(state, False)
		with self.assertRaises(errors.InvalidInput):
			self.act("a1@x", S.APPROVE)
		with self.assertRaises(errors.InvalidInput):
			self.act("a1@x", S.APPROVE, checkpoints=creator_checkpoints)
		self.assertFalse(self.store.get_state("PE-1")["costing_check"])

		state = self.store.get_state("PE-1")
		state["costing_check"] = True
		self.store.save_state(state, False)
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), S.APPROVED)
		self.assertTrue(self.store.get_state("PE-1")["attachment_check"])
		approval = next(event for event in self.store.list_audit("PE-1") if event["event_type"] == S.APPROVE)
		self.assertIsNone(approval["metadata"])

	def test_only_administrator_can_update_checkpoints_at_verification_and_approval_stages(self):
		self.store.pe_docs["PE-1"]["references"] = [
			{"reference_doctype": "Purchase Invoice", "reference_name": "PI-1"},
		]
		self.store.add_user("Administrator", {ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER}, companies=("Company A",))
		creator_checkpoints = {"price_check": True, "attachment_check": True}
		verifier_checkpoints = {"quality_check": True, "quantity_check": True, "ledger_check": True,
			"no_debit_note_applied": True}
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, checkpoints=creator_checkpoints)
		admin_view = engine.get_workflow(self.store, "Administrator", "PE-1")
		self.assertIn(S.UPDATE_CHECKPOINTS, admin_view["allowed_actions"])
		with self.assertRaises(errors.NotPermitted):
			self.act("a1@x", S.UPDATE_CHECKPOINTS, checkpoints={"price_check": False})

		self.act("Administrator", S.UPDATE_CHECKPOINTS, checkpoints={"price_check": False})
		self.act("Administrator", S.UPDATE_CHECKPOINTS, checkpoints={"price_check": True, "quality_check": True})
		self.act("v1@x", S.VERIFY, checkpoints={**creator_checkpoints, **verifier_checkpoints})
		self.assertEqual(self.stage(), S.PENDING_APPROVAL)

		state = self.store.get_state("PE-1")
		state["attachment_check"] = False
		self.store.save_state(state, False)
		self.act("Administrator", S.UPDATE_CHECKPOINTS, checkpoints={"attachment_check": True})
		self.assertTrue(self.store.get_state("PE-1")["attachment_check"])
		admin_events = [event for event in self.store.list_audit("PE-1")
			if event["event_type"] == S.EV_ADMIN_CHECKPOINT_UPDATE]
		self.assertEqual(len(admin_events), 3)
		self.assertEqual(json.loads(admin_events[-1]["metadata"])["checkpoints"]["attachment_check"],
			{"before": False, "after": True})
		self.assertEqual(json.loads(admin_events[-1]["changed_fields"]), ["attachment_check"])
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("Administrator", S.APPROVE)
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), S.APPROVED)

	def test_administrator_cannot_update_non_applicable_or_unchanged_checkpoints(self):
		self.store.pe_docs["PE-1"]["references"] = [
			{"reference_doctype": "Purchase Order", "reference_name": "PO-1"},
		]
		self.store.add_user("Administrator", {ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER}, companies=("Company A",))
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION,
			checkpoints={"price_check": True, "attachment_check": True})
		with self.assertRaises(errors.InvalidInput):
			self.act("Administrator", S.UPDATE_CHECKPOINTS, checkpoints={"quality_check": True})
		with self.assertRaises(errors.InvalidInput):
			self.act("Administrator", S.UPDATE_CHECKPOINTS, checkpoints={"price_check": True})
		self.assertEqual(self.store.get_state("PE-1")["version"], 1)


class TestReturnsAndRejections(Base):
	def test_return_requires_reason(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		for bad in (None, "", "   "):
			with self.assertRaises(errors.InvalidInput):
				self.act("v1@x", S.RETURN, reason=bad)
		with self.assertRaises(errors.InvalidInput):
			self.act("v1@x", S.RETURN, reason="x" * 1001)

	def test_reject_requires_reason(self):
		self.to_pending_approval()
		with self.assertRaises(errors.InvalidInput):
			self.act("a1@x", S.REJECT, reason=" ")

	def test_return_correct_resubmit_needs_fresh_verification(self):
		"""Verifier return -> creator corrects the same PE -> resubmits -> new cycle, fresh verification."""
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, reason="Wrong bank account")
		self.assertEqual(self.stage(), S.RETURNED)
		self.assertEqual(engine.get_workflow(self.store, "creator@x", "PE-1")["return_reason"], "Wrong bank account")
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"party_bank_account": "OLD"},
			{"party_bank_account": "NEW"})
		self.assertEqual(self.stage(), S.RETURNED)  # edits while returned do not move the workflow
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		st = self.store.get_state("PE-1")
		self.assertEqual((st["stage"], st["cycle"], st["verification_status"]), (S.PENDING_VERIFICATION, 2, "Pending"))
		self.assertIsNone(st["returned_by"])
		history = engine.audit_history(self.store, "creator@x", "PE-1")
		self.assertIn("Wrong bank account", [e["reason"] for e in history])

	def test_only_original_creator_resubmits(self):
		self.store.add_user("cc@x", {ROLE_CREATOR})
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, reason="fix")
		with self.assertRaises(errors.NotFound):  # other creators cannot see it
			self.act("cc@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.NotPermitted):  # a creator+verifier can see it but cannot resubmit
			self.act("cv@x", S.SUBMIT_FOR_VERIFICATION)

	def test_approver_rejection_is_final(self):
		self.to_pending_approval()
		self.act("a1@x", S.REJECT, reason="Not authorised by management")
		for user, action, kw in (("creator@x", S.SUBMIT_FOR_VERIFICATION, {}), ("v1@x", S.VERIFY, {}),
			("a2@x", S.APPROVE, {}), ("a1@x", S.RETRY_SUBMISSION, {})):
			with self.assertRaises((errors.InvalidTransition, errors.AlreadyActed), msg=action):
				self.act(user, action, **kw)
		view = engine.get_workflow(self.store, "creator@x", "PE-1")
		self.assertEqual(view["rejection_reason"], "Not authorised by management")
		self.assertEqual(view["verification_comment"], "Checked against invoice")  # creator sees verifier comments

	def test_rejected_message_points_to_new_payment(self):
		self.to_pending_approval()
		self.act("a1@x", S.REJECT, reason="no")
		with self.assertRaises(errors.InvalidTransition) as ctx:
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.assertIn("new Payment Entry", ctx.exception.action)

	def test_edit_after_rejection_does_not_reopen(self):
		self.to_pending_approval()
		self.act("a1@x", S.REJECT, reason="no")
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"paid_amount": 1}, {"paid_amount": 2})
		self.assertEqual(self.stage(), S.REJECTED)


class TestEditResets(Base):
	def test_edit_during_pending_verification_restarts(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		result = engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"paid_amount": 100}, {"paid_amount": 90})
		st = self.store.get_state("PE-1")
		self.assertEqual((result, st["stage"], st["cycle"]), ("reset", S.PENDING_VERIFICATION, 2))
		edit = [e for e in self.store.list_audit("PE-1") if e["event_type"] == S.EV_PAYMENT_EDITED][0]
		self.assertEqual(edit["changed_fields"], '["paid_amount"]')
		self.assertEqual(edit["actor"], "creator@x")
		self.assertNotIn("90", edit["changed_fields"])  # names only, no values

	def test_edit_during_pending_approval_invalidates_verification(self):
		self.to_pending_approval()
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"paid_amount": 1}, {"paid_amount": 2})
		st = self.store.get_state("PE-1")
		self.assertEqual((st["stage"], st["verification_status"], st["verifier"]), (S.PENDING_VERIFICATION, "Pending", None))
		reset = [e for e in self.store.list_audit("PE-1") if e["event_type"] == S.EV_WORKFLOW_RESET][0]
		self.assertIn("verification", reset["metadata"])
		with self.assertRaises(errors.VersionConflict):  # approver working on the old version
			self.act("a1@x", S.APPROVE, version=2)

	def test_post_approval_change_revokes_approval(self):
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		engine.on_payment_entry_changed(self.store, "a1@x", "PE-1", {"remarks": "a"}, {"remarks": "b"})
		st = self.store.get_state("PE-1")
		self.assertEqual((st["stage"], st["approval_status"], st["approver"]), (S.PENDING_VERIFICATION, "Not Started", None))
		reset = [e for e in self.store.list_audit("PE-1") if e["event_type"] == S.EV_WORKFLOW_RESET][0]
		self.assertIn("payment_changed_after_approval", reset["metadata"])
		self.assertIn("approval", reset["metadata"])
		# History preserved: the earlier approval is still in the audit trail.
		self.assertIn(S.APPROVE, self.events())

	def test_editor_cannot_approve_next_cycle(self):
		"""An approver who changed the payment cannot then approve it (conservative rule OD-4)."""
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		engine.on_payment_entry_changed(self.store, "a1@x", "PE-1", {"remarks": "a"}, {"remarks": "b"})
		self.act("v2@x", S.VERIFY)
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("a1@x", S.APPROVE)
		self.act("a2@x", S.APPROVE)
		self.assertEqual(self.stage(), S.APPROVED)

	def test_editor_of_returned_payment_cannot_approve_resubmission(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, reason="fix")
		engine.on_payment_entry_changed(self.store, "a1@x", "PE-1", {"remarks": "a"}, {"remarks": "b"})
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.VERIFY)
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("a1@x", S.APPROVE)

	def test_submission_failure_correction_restarts(self):
		"""Correcting a payment after a failed submission must restart verification (no bypass)."""
		self.store.writes = True
		self.store.submit_failures.append({"code": "MANDATORY_MISSING", "fields": [{"fieldname": "brand"}]})
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), S.SUBMISSION_FAILED)
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"brand": None}, {"brand": "B1"})
		self.assertEqual(self.stage(), S.PENDING_VERIFICATION)

	def test_noop_and_volatile_changes_do_not_reset(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		same = {"paid_amount": 100, "modified": "t1", "payment_term_discounts_calculated": 0, "references": [{"reference_name": "PI-1",
			"allocated_amount": 100, "outstanding_amount": 100, "idx": 1}]}
		after = {"paid_amount": 100.0, "modified": "t2", "payment_term_discounts_calculated": 1, "references": [{"reference_name": "PI-1",
			"allocated_amount": 100, "outstanding_amount": 50, "idx": 1}]}
		self.assertIsNone(engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", same, after))
		self.assertEqual(self.store.get_state("PE-1")["cycle"], 1)

	def test_child_table_change_resets(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		before = {"references": [{"reference_name": "PI-1", "allocated_amount": 100}]}
		after = {"references": [{"reference_name": "PI-1", "allocated_amount": 60}]}
		self.assertEqual(engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", before, after), "reset")

	def test_payment_without_workflow_is_ignored(self):
		self.assertIsNone(engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"a": 1}, {"a": 2}))
		self.assertEqual(self.store.audit, [])


class TestSubmission(Base):
	def test_retry_blocked_when_writes_off(self):
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		res = self.act("a2@x", S.RETRY_SUBMISSION)
		self.assertEqual(res["workflow"]["stage"], S.APPROVED)
		self.assertEqual(self.store.submit_calls, [])

	def test_approval_then_submission_are_separate_events(self):
		"""MOCKED writes ON: approval committed first, then one standard submission."""
		self.store.writes = True
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.store.commits, 1)
		self.assertEqual(self.store.submit_calls, ["PE-1"])
		self.assertEqual(self.stage(), S.SUBMITTED)
		self.assertEqual(self.events()[-2:], [S.APPROVE, S.EV_SUBMISSION_SUCCEEDED])

	def test_failed_submission_keeps_approval_and_retry_succeeds(self):
		self.store.writes = True
		self.store.submit_failures.append({"code": "VALIDATION_FAILED", "what": "x", "why": "Period closed",
			"action": "Reopen", "fields": []})
		self.to_pending_approval()
		res = self.act("a1@x", S.APPROVE)
		self.assertEqual(res["workflow"]["stage"], S.SUBMISSION_FAILED)
		self.assertEqual(res["workflow"]["submission_error"]["why"], "Period closed")
		self.assertIn(S.APPROVE, self.events())
		self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.stage(), S.SUBMITTED)
		self.assertEqual(self.store.submit_calls, ["PE-1", "PE-1"])

	def test_retry_never_submits_twice(self):
		"""If the PE is already submitted, a retry records success without a second submit call."""
		self.store.writes = True
		self.store.submit_failures.append({"code": "X", "fields": []})
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		self.store.pes["PE-1"]["docstatus"] = 1  # e.g. a previous attempt actually committed
		self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.store.submit_calls, ["PE-1"])
		with self.assertRaises((errors.InvalidTransition, errors.AlreadyActed)):
			self.act("a1@x", S.RETRY_SUBMISSION)

	def test_retry_requires_separation(self):
		self.store.writes = True
		self.store.submit_failures.append({"code": "X", "fields": []})
		self.to_pending_approval(verifier="va@x")
		self.act("a1@x", S.APPROVE)
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("va@x", S.RETRY_SUBMISSION)

	def test_out_of_scope_payment_refused(self):
		"""Receipts, customer payments and internal transfers are not part of this workflow."""
		for i, (ptype, party) in enumerate((("Receive", "Supplier"), ("Pay", "Customer"), ("Internal Transfer", None),
			("Pay", "Employee"))):
			self.store.add_pe(f"PE-X{i}", owner="creator@x", payment_type=ptype, party_type=party)
			with self.assertRaises(errors.NotInScope):
				self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, f"PE-X{i}")

	def test_submitted_pe_cannot_enter_workflow(self):
		self.store.add_pe("PE-S", owner="creator@x", docstatus=1)
		with self.assertRaises(errors.InvalidTransition):
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-S")


class TestReviewFindings(Base):
	"""Regression tests for issues found in the Phase 1 code review (see PHASE1-SECURITY-REVIEW.md)."""

	def test_separation_does_not_depend_on_audit_reads(self):
		"""R1: with a stale (empty) audit read, the locked state row still blocks verifier-as-approver."""
		self.to_pending_approval(verifier="va@x")
		self.store.list_audit = lambda *a, **k: []
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("va@x", S.APPROVE)

	def test_returned_editor_blocked_even_with_stale_audit(self):
		"""R1: editors of a returned payment are kept on the locked state row."""
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, reason="fix")
		engine.on_payment_entry_changed(self.store, "a1@x", "PE-1", {"remarks": "a"}, {"remarks": "b"})
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.VERIFY)
		self.store.list_audit = lambda *a, **k: []
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("a1@x", S.APPROVE)

	def test_pre_submission_editor_cannot_approve(self):
		"""R2: the last modifier of the draft (before any workflow record existed) cannot approve it."""
		self.store.add_pe("PE-M", owner="creator@x", modified_by="a1@x")
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-M")
		self.act("v1@x", S.VERIFY, "PE-M")
		with self.assertRaises(errors.SeparationOfDuties):
			self.act("a1@x", S.APPROVE, "PE-M")
		self.act("a2@x", S.APPROVE, "PE-M")

	def test_change_outside_hooks_restarts_instead_of_approving(self):
		"""R3: a payment changed without document hooks (e.g. direct DB write) is never approved."""
		self.to_pending_approval()
		self.store.pe_docs["PE-1"]["paid_amount"] = 999999
		v, k = self.store.get_state("PE-1")["version"], key()
		res = engine.act(self.store, "a1@x", S.APPROVE, "PE-1", v, k)
		self.assertFalse(res["ok"])
		self.assertEqual(res["error"]["code"], "PAYMENT_CHANGED")
		st = self.store.get_state("PE-1")
		self.assertEqual((st["stage"], st["cycle"], st["approval_status"]), (S.PENDING_VERIFICATION, 2, "Not Started"))
		self.assertNotIn(S.APPROVE, self.events())
		self.assertTrue(engine.act(self.store, "a1@x", S.APPROVE, "PE-1", v, k)["replayed"])  # duplicate click
		self.act("v2@x", S.VERIFY)  # fresh review of the changed payment works
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), S.APPROVED)

	def test_change_outside_hooks_detected_at_verification(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.store.pe_docs["PE-1"]["references"] = [{"reference_name": "PI-9", "allocated_amount": 5}]
		res = self.act("v1@x", S.VERIFY)
		self.assertEqual((res["ok"], self.stage()), (False, S.PENDING_VERIFICATION))
		self.assertEqual(self.store.get_state("PE-1")["cycle"], 2)


class TestLifecycleHooksAndInvalidTransitions(Base):
	def test_submission_outside_workflow_recorded(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		engine.on_payment_entry_submitted(self.store, "someone@x", "PE-1")
		self.assertEqual(self.stage(), S.SUBMITTED)
		self.assertEqual(self.events()[-1], S.EV_SUBMITTED_OUTSIDE)

	def test_cancellation_recorded(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		engine.on_payment_entry_submitted(self.store, "x@x", "PE-1")
		engine.on_payment_entry_cancelled(self.store, "x@x", "PE-1")
		self.assertEqual(self.stage(), S.CANCELLED)
		with self.assertRaises(errors.InvalidTransition):
			self.act("a1@x", S.RETRY_SUBMISSION)

	def test_invalid_transitions(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.InvalidTransition):
			self.act("a1@x", S.APPROVE)  # not verified yet
		with self.assertRaises(errors.InvalidTransition):
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)  # already in review
		with self.assertRaises(errors.InvalidTransition):
			self.act("a1@x", S.RETRY_SUBMISSION)
		with self.assertRaises(errors.InvalidInput):
			self.act("a1@x", "delete_everything")

	def test_failed_action_writes_nothing(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		before = (len(self.store.audit), dict(self.store.states["PE-1"]))
		with self.assertRaises(errors.InvalidTransition):
			self.act("a1@x", S.APPROVE)
		self.assertEqual(before, (len(self.store.audit), dict(self.store.states["PE-1"])))


if __name__ == "__main__":
	unittest.main()
