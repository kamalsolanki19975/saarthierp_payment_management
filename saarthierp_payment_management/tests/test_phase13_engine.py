"""Phase 1.3 engine tests: OWN-D-05 (Administrator) and OWN-D-06 (event-time audit visibility).

MOCKED: in-memory store, no database. Rows follow the brief's §6.4 regression matrix.
"""

import json

from saarthierp_payment_management import tests  # noqa: F401
from saarthierp_payment_management.constants import ROLE_APPROVER, ROLE_CREATOR, ROLE_VERIFIER
from saarthierp_payment_management.tests.test_engine import Base, key
from saarthierp_payment_management.workflow import engine, errors
from saarthierp_payment_management.workflow import states as S


class Move(Base):
	"""PAY-001 in Company A: events recorded in A, then moved to B, then events recorded in B."""

	def setUp(self):
		super().setUp()
		s = self.store
		s.add_user("creator.a@x", {ROLE_CREATOR}, companies=("Company A", "Company B"))
		s.add_user("rev.a@x", {ROLE_VERIFIER}, companies=("Company A",))
		s.add_user("rev.b@x", {ROLE_VERIFIER, ROLE_APPROVER}, companies=("Company B",))
		s.add_user("rev.b2@x", {ROLE_APPROVER}, companies=("Company B",))
		s.add_user("rev.ab@x", {ROLE_VERIFIER}, companies=("Company A", "Company B"))
		s.add_user("nocomp@x", {ROLE_VERIFIER}, companies=())
		s.add_user("Administrator", {"Administrator", "System Manager", ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER},
			companies=("Company A", "Company B"))
		s.add_pe("PAY-001", owner="creator.a@x", company="Company A")
		self.act("creator.a@x", S.SUBMIT_FOR_VERIFICATION, "PAY-001")  # E1 (A)
		self.act("rev.a@x", S.VERIFY, "PAY-001")  # E2, E3 (A)
		self.events_in_a = [dict(e) for e in s.list_audit("PAY-001")]
		before = dict(s.pe_docs["PAY-001"], company="Company A")
		s.pes["PAY-001"]["company"] = "Company B"
		s.pe_docs["PAY-001"]["company"] = "Company B"
		engine.on_payment_entry_changed(s, "creator.a@x", "PAY-001", before, None)  # company_changed + reset (B)
		self.act("rev.b@x", S.VERIFY, "PAY-001")  # further B events

	def history(self, user, **kw):
		return engine.audit_history(self.store, user, "PAY-001", **kw)

	def companies(self, events):
		return {e["company"] for e in events}


class TestHistoricalVisibility(Move):
	def test_payment_remaining_in_a_a_sees_a_events(self):
		self.store.add_pe("PAY-002", owner="creator.a@x", company="Company A")
		self.act("creator.a@x", S.SUBMIT_FOR_VERIFICATION, "PAY-002")
		events = engine.audit_history(self.store, "rev.a@x", "PAY-002")
		self.assertEqual((len(events), self.companies(events)), (1, {"Company A"}))

	def test_a_retains_a_history_after_move_and_never_sees_b(self):
		events = self.history("rev.a@x")
		self.assertEqual(self.companies(events), {"Company A"})
		self.assertEqual(len(events), len(self.events_in_a))

	def test_b_sees_only_b_events(self):
		events = self.history("rev.b@x")
		self.assertTrue(events)
		self.assertEqual(self.companies(events), {"Company B"})
		self.assertNotIn(S.SUBMIT_FOR_VERIFICATION, [e["event_type"] for e in events])  # that was an A event

	def test_user_with_both_companies_sees_both_sets(self):
		events = self.history("rev.ab@x")
		self.assertEqual(self.companies(events), {"Company A", "Company B"})
		self.assertEqual(len(events), len(self.store.list_audit("PAY-001")))

	def test_no_company_permission_no_events(self):
		self.assertEqual(self.history("nocomp@x"), [])

	def test_guest_denied_and_administrator_sees_events(self):
		with self.assertRaises(errors.NotPermitted):
			self.history("Guest")
		events = self.history("Administrator")
		self.assertEqual(len(events), len(self.store.list_audit("PAY-001")))

	def test_historical_company_attribution_unchanged(self):
		now_a = [e for e in self.store.list_audit("PAY-001") if e["company"] == "Company A"]
		self.assertEqual(now_a, self.events_in_a)  # every A row byte-identical after the move

	def test_company_change_event(self):
		moved = [e for e in self.store.list_audit("PAY-001") if e["event_type"] == S.EV_COMPANY_CHANGED]
		self.assertEqual(len(moved), 1)
		meta = json.loads(moved[0]["metadata"])
		self.assertEqual((meta["company_changed_from"], meta["company_changed_to"]), ("Company A", "Company B"))
		self.assertEqual(moved[0]["company"], "Company B")
		self.assertIn(S.EV_COMPANY_CHANGED, [e["event_type"] for e in self.history("rev.b@x")])
		self.assertNotIn(S.EV_COMPANY_CHANGED, [e["event_type"] for e in self.history("rev.a@x")])

	def test_history_contains_no_current_payment_data(self):
		allowed = set(engine.AUDIT_KEEP)
		for e in self.history("rev.a@x"):
			self.assertEqual(set(e), allowed)
			self.assertNotEqual(e["company"], "Company B")
		for forbidden in ("paid_amount", "party", "supplier", "stage", "payment_entry"):
			self.assertNotIn(forbidden, allowed)


class TestHistoricalAccessGrantsNoActions(Move):
	def test_a_user_cannot_read_current_state_or_act_after_move(self):
		with self.assertRaises(errors.NotFound):
			engine.get_workflow(self.store, "rev.a@x", "PAY-001")
		for action, kw in ((S.VERIFY, {}), (S.RETURN, {"reason": "x"})):
			with self.assertRaises(errors.NotFound):
				engine.act(self.store, "rev.a@x", action, "PAY-001", self.store.get_state("PAY-001")["version"], key(), **kw)
		self.assertNotIn("PAY-001", [r["payment_entry"] for r in engine.list_workflows(self.store, "rev.a@x")])

	def test_b_user_reads_current_state(self):
		self.assertEqual(engine.get_workflow(self.store, "rev.b2@x", "PAY-001")["stage"], S.PENDING_APPROVAL)


class TestNoCountLeaks(Move):
	def test_missing_and_inaccessible_identical(self):
		self.assertEqual(self.history("rev.a@x", limit=1, start=50), [])
		self.assertEqual(engine.audit_history(self.store, "rev.b@x", "PAY-NOPE"), [])
		self.assertEqual(engine.audit_history(self.store, "rev.b@x", None), [])
		self.assertEqual(engine.audit_history(self.store, "rev.b@x", "x" * 141), [])

	def test_pagination_applies_after_filtering(self):
		b_events = self.history("rev.b@x", limit=200)
		page1 = self.history("rev.b@x", limit=2, start=0)
		page2 = self.history("rev.b@x", limit=2, start=2)
		self.assertEqual(page1 + page2, b_events[:4])
		self.assertTrue(all(e["company"] == "Company B" for e in page1 + page2))
		self.assertEqual(self.history("rev.b@x", limit=500), b_events)  # capped, still only B

	def test_ordering_oldest_first(self):
		times = [e["event_time"] for e in self.history("rev.ab@x")]
		self.assertEqual(times, sorted(times))

	def test_bad_paging_input(self):
		with self.assertRaises(errors.InvalidInput):
			self.history("rev.b@x", limit="abc")


class TestCreatorOnlyHistory(Move):
	def test_creator_sees_own_payment_events_in_permitted_companies(self):
		self.assertEqual(self.companies(self.history("creator.a@x")), {"Company A", "Company B"})
		self.store.add_user("creator.other@x", {ROLE_CREATOR}, companies=("Company A",))
		self.assertEqual(self.history("creator.other@x"), [])


class TestAdministratorWorkflowAccess(Base):
	"""Administrator has full workflow access; Guest remains refused identically for every payment name."""

	def setUp(self):
		super().setUp()
		self.store.add_user("Administrator", {"Administrator", ROLE_VERIFIER, ROLE_APPROVER, ROLE_CREATOR},
			companies=("Company A",))

	def test_administrator_allowed_and_guest_refused(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION, "PE-1")
		wf = engine.get_workflow(self.store, "Administrator", "PE-1")
		self.assertEqual(wf["stage"], S.PENDING_VERIFICATION)
		self.assertEqual([r["payment_entry"] for r in engine.list_workflows(self.store, "Administrator")], ["PE-1"])
		self.assertTrue(engine.audit_history(self.store, "Administrator", "PE-1"))
		acted = engine.act(self.store, "Administrator", S.VERIFY, "PE-1", wf["version"], key())
		self.assertEqual(acted["workflow"]["stage"], S.PENDING_APPROVAL)

		for call in (
			lambda name: engine.get_workflow(self.store, "Guest", name),
			lambda name: engine.audit_history(self.store, "Guest", name),
			lambda name: engine.list_workflows(self.store, "Guest"),
			lambda name: engine.act(self.store, "Guest", S.VERIFY, name, 1, key()),
		):
			results = []
			for name in ("PE-1", "PE-DOES-NOT-EXIST"):
				with self.assertRaises(errors.NotPermitted) as ctx:
					call(name)
				results.append(ctx.exception.as_dict())
			self.assertEqual(results[0], results[1])
