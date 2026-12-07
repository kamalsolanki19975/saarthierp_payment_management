"""Phase 2.2 business-rule tests (owner decisions P20-W1, P20-W2, P20-W3).

Kinds: workflow engine against the in-memory store (MOCKED), pure unit, static. NOT real Frappe / database tests.
"""

import json
import pathlib
import unittest

from saarthierp_payment_management import tests  # noqa: F401

import frappe  # the fake module installed by tests/__init__.py

from saarthierp_payment_management import adoption
from saarthierp_payment_management.constants import ROLE_APPROVER, ROLE_CREATOR, ROLE_VERIFIER, STATE_DOCTYPE
from saarthierp_payment_management.tests.test_engine import Base, key
from saarthierp_payment_management.workflow import engine, errors, rules
from saarthierp_payment_management.workflow import states as S

PKG = pathlib.Path(__file__).resolve().parents[1]
INELIGIBLE = (("Receive", "Supplier"), ("Pay", "Customer"), ("Internal Transfer", None), ("Pay", "Employee"))
REVIEW_ACTIONS = (S.VERIFY, S.RETURN, S.APPROVE, S.REJECT, S.RETRY_SUBMISSION)


def kw(action):
	return {"reason": "because"} if action in (S.RETURN, S.REJECT) else {}


# ================================================================ P20-W1: payment becomes ineligible during review

class W1(Base):
	def make_ineligible(self, ptype="Receive", party="Supplier", pe="PE-1"):
		before = dict(payment_type="Pay", party_type="Supplier")
		self.store.pes[pe].update(payment_type=ptype, party_type=party)
		return engine.on_payment_entry_changed(self.store, "creator@x", pe, before,
			dict(payment_type=ptype, party_type=party))

	def to_stage(self, stage):
		if stage == S.PENDING_VERIFICATION:
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		elif stage == S.RETURNED:
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
			self.act("v1@x", S.RETURN, reason="fix it")
		elif stage == S.PENDING_APPROVAL:
			self.to_pending_approval()
		elif stage == S.APPROVED:
			self.to_pending_approval()
			self.act("a1@x", S.APPROVE)
		elif stage == S.SUBMISSION_FAILED:
			self.store.writes = True
			self.store.submit_failures.append({"code": "X", "fields": []})
			self.to_pending_approval()
			self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), stage)


class TestW1Closure(W1):
	def test_closes_from_every_review_stage_for_every_ineligible_type(self):
		for stage in (S.PENDING_VERIFICATION, S.RETURNED, S.PENDING_APPROVAL, S.APPROVED, S.SUBMISSION_FAILED):
			for ptype, party in INELIGIBLE:
				with self.subTest(stage=stage, ptype=ptype, party=party):
					self.setUp()
					self.to_stage(stage)
					history = [dict(e) for e in self.store.list_audit("PE-1")]
					docstatus = self.store.pes["PE-1"]["docstatus"]
					submits = list(self.store.submit_calls)
					self.assertEqual(self.make_ineligible(ptype, party), "closed")
					self.assertEqual(self.stage(), S.CLOSED_INELIGIBLE)
					after = self.store.list_audit("PE-1")
					self.assertEqual(after[:len(history)], history)  # history preserved, append-only
					closed = after[-1]
					self.assertEqual(closed["event_type"], S.EV_WORKFLOW_CLOSED)
					self.assertEqual((closed["from_state"], closed["to_state"]), (stage, S.CLOSED_INELIGIBLE))
					self.assertEqual(closed["actor"], "creator@x")
					self.assertTrue(closed["reason"])
					meta = json.loads(closed["metadata"])
					self.assertEqual(meta["cause"], "payment_no_longer_eligible")
					self.assertEqual((meta["payment_type"], meta["party_type"]), (ptype, party))
					# the Payment Entry is never cancelled or modified by the closure
					self.assertEqual(self.store.pes["PE-1"]["docstatus"], docstatus)
					self.assertEqual(self.store.submit_calls, submits)

	def test_final_stages_are_not_closed(self):
		self.to_pending_approval()
		self.act("a1@x", S.REJECT, reason="no")
		self.assertEqual(self.make_ineligible(), "recorded")
		self.assertEqual(self.stage(), S.REJECTED)

	def test_removed_from_verification_and_approval_queues(self):
		self.to_stage(S.PENDING_VERIFICATION)
		self.assertEqual(len(engine.list_workflows(self.store, "v1@x", stage=S.PENDING_VERIFICATION)), 1)
		self.make_ineligible()
		self.assertEqual(engine.list_workflows(self.store, "v1@x", stage=S.PENDING_VERIFICATION), [])
		self.assertEqual(engine.list_workflows(self.store, "a1@x", stage=S.PENDING_APPROVAL), [])
		closed = engine.list_workflows(self.store, "v1@x", stage=S.CLOSED_INELIGIBLE)
		self.assertEqual([r["payment_entry"] for r in closed], ["PE-1"])
		self.assertEqual(engine.get_workflow(self.store, "v1@x", "PE-1")["allowed_actions"], [])


class TestW1SubsequentActions(W1):
	def test_every_review_action_refused_after_closure_without_side_effects(self):
		self.to_stage(S.PENDING_APPROVAL)
		self.make_ineligible()
		for action, user in ((S.VERIFY, "v1@x"), (S.RETURN, "v2@x"), (S.APPROVE, "a1@x"), (S.REJECT, "a2@x"),
			(S.RETRY_SUBMISSION, "a1@x")):
			before_state = dict(self.store.get_state("PE-1"))
			before_events = len(self.store.audit)
			with self.subTest(action=action):
				with self.assertRaises(errors.InvalidTransition) as ctx:
					self.act(user, action, **kw(action))
				self.assertIn("closed", ctx.exception.what.lower())
				self.assertEqual(self.store.get_state("PE-1"), before_state)
				self.assertEqual(len(self.store.audit), before_events)

	def test_action_on_payment_made_ineligible_outside_hooks_closes_and_refuses(self):
		"""Out-of-band change (no document hook ran): the next review action closes the workflow and is refused."""
		for action, user in ((S.VERIFY, "v1@x"), (S.RETURN, "v1@x")):
			with self.subTest(action=action):
				self.setUp()
				self.to_stage(S.PENDING_VERIFICATION)
				self.store.pes["PE-1"].update(payment_type="Pay", party_type="Customer")
				k = key()
				res = self.act(user, action, k=k, **kw(action))
				self.assertFalse(res["ok"])
				self.assertEqual(res["error"]["code"], "NOT_IN_WORKFLOW_SCOPE")
				self.assertEqual(self.stage(), S.CLOSED_INELIGIBLE)
				closed = self.store.list_audit("PE-1")[-1]
				self.assertEqual((closed["event_type"], closed["actor"], closed["idempotency_key"]),
					(S.EV_WORKFLOW_CLOSED, user, k))
				self.assertEqual(json.loads(closed["metadata"])["cause"], "payment_no_longer_eligible_detected_by_workflow")
				with self.assertRaises(errors.InvalidTransition):
					self.act(user, action, **kw(action))

	def test_approval_and_retry_on_out_of_band_ineligible_payment(self):
		for stage, action in ((S.PENDING_APPROVAL, S.APPROVE), (S.PENDING_APPROVAL, S.REJECT),
			(S.SUBMISSION_FAILED, S.RETRY_SUBMISSION)):
			with self.subTest(stage=stage, action=action):
				self.setUp()
				self.to_stage(stage)
				submits = list(self.store.submit_calls)
				self.store.pes["PE-1"].update(payment_type="Internal Transfer", party_type=None)
				res = self.act("a2@x", action, **kw(action))
				self.assertEqual(res["error"]["code"], "NOT_IN_WORKFLOW_SCOPE")
				self.assertEqual(self.stage(), S.CLOSED_INELIGIBLE)
				self.assertEqual(self.store.submit_calls, submits)  # no accounting submission attempted


class TestW1ReEntry(W1):
	def test_no_reentry_while_ineligible(self):
		self.to_stage(S.PENDING_VERIFICATION)
		self.make_ineligible()
		with self.assertRaises(errors.NotInScope):
			self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.assertEqual(self.stage(), S.CLOSED_INELIGIBLE)

	def test_becoming_eligible_again_does_not_reopen_automatically(self):
		self.to_stage(S.PENDING_VERIFICATION)
		self.make_ineligible()
		self.store.pes["PE-1"].update(payment_type="Pay", party_type="Supplier")
		res = engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"payment_type": "Receive"},
			{"payment_type": "Pay"})
		self.assertEqual(res, "recorded")
		self.assertEqual(self.stage(), S.CLOSED_INELIGIBLE)

	def test_valid_new_submission_by_original_creator_restarts_review(self):
		self.to_stage(S.PENDING_APPROVAL)
		cycle = self.store.get_state("PE-1")["cycle"]
		self.make_ineligible()
		self.store.pes["PE-1"].update(payment_type="Pay", party_type="Supplier")
		with self.assertRaises(errors.NotFound):  # another Creator cannot even see it (uniform not-found)
			self.act("creator2@x", S.SUBMIT_FOR_VERIFICATION)
		with self.assertRaises(errors.NotPermitted):  # a user who can see it but is not the original creator
			self.act("cv@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		st = self.store.get_state("PE-1")
		self.assertEqual(st["stage"], S.PENDING_VERIFICATION)
		self.assertEqual((st["verification_status"], st["approval_status"]), ("Pending", "Not Started"))
		self.assertIsNone(st["verifier"])
		self.assertGreater(st["cycle"], cycle)
		self.assertIn(S.EV_WORKFLOW_CLOSED, self.events())  # closure history kept


# ================================================================ P20-W2: correction after a failed submission

class W2(Base):
	def setUp(self):
		super().setUp()
		self.store.add_user("cr_ap@x", {ROLE_CREATOR, ROLE_APPROVER})

	def fail_submission(self, error=None, verifier="v1@x"):
		self.store.writes = True
		self.store.submit_failures.append(error or {"code": "VALIDATION_FAILED", "what": "x",
			"why": "Reference No and Reference Date is mandatory for Bank transaction", "fields": [],
			"blank_completion_fields": ["reference_no", "reference_date"]})
		self.to_pending_approval(verifier=verifier)
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), S.SUBMISSION_FAILED)

	def edit(self, actor, before, after):
		self.store.pe_docs["PE-1"].update(after)  # the save has happened; the store re-reads the persisted document
		return engine.on_payment_entry_changed(self.store, actor, "PE-1", before, after)

	def approval_kept(self):
		st = self.store.get_state("PE-1")
		return st["stage"] == S.SUBMISSION_FAILED and st["approval_status"] == "Approved" and st["approver"] == "a1@x"

	def revoked(self):
		st = self.store.get_state("PE-1")
		reset = [e for e in self.store.list_audit("PE-1") if e["event_type"] == S.EV_WORKFLOW_RESET]
		return st["stage"] == S.PENDING_VERIFICATION and reset and "approval" in json.loads(reset[-1]["metadata"])["invalidated"]


class TestW2CompletionKeepsApproval(W2):
	BLANK = {"reference_no": None, "reference_date": None}
	FILLED = {"reference_no": "UTR-123", "reference_date": "2026-11-18"}

	def test_creator_completes_blank_reference_fields_then_retry_submits_once(self):
		self.fail_submission()
		self.assertEqual(self.edit("creator@x", self.BLANK, self.FILLED), "completed")
		self.assertTrue(self.approval_kept())
		ev = self.store.list_audit("PE-1")[-1]
		self.assertEqual((ev["event_type"], ev["actor"]), (S.EV_SUBMISSION_CORRECTED, "creator@x"))
		self.assertEqual(json.loads(ev["changed_fields"]), ["reference_date", "reference_no"])
		self.assertTrue(json.loads(ev["metadata"])["approval_retained"])
		self.assertEqual(self.store.get_state("PE-1")["snapshot_hash"], self.store.payment_snapshot_hash("PE-1"))
		self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.stage(), S.SUBMITTED)
		self.assertEqual(self.store.submit_calls, ["PE-1", "PE-1"])  # one failed attempt + one retry, no duplicate
		self.assertEqual(self.events()[-4:], [S.EV_SUBMISSION_FAILED, S.EV_SUBMISSION_CORRECTED, S.RETRY_SUBMISSION,
			S.EV_SUBMISSION_SUCCEEDED])

	def test_approver_may_complete_and_still_retry(self):
		self.fail_submission()
		self.assertEqual(self.edit("a2@x", self.BLANK, self.FILLED), "completed")
		self.act("a2@x", S.RETRY_SUBMISSION)  # completion does not make the approver an "editor" of the review
		self.assertEqual(self.stage(), S.SUBMITTED)

	def test_field_named_by_a_mandatory_error_may_be_completed(self):
		self.fail_submission({"code": "MANDATORY_MISSING", "fields": [{"fieldname": "reference_no", "label": "Ref"}],
			"blank_completion_fields": []})
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR-9"}), "completed")
		self.assertTrue(self.approval_kept())

	def test_partial_completion_is_allowed(self):
		self.fail_submission()
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR-1"}), "completed")


class TestW2FailsClosed(W2):
	"""Anything not provably completion-only revokes approval and restarts verification."""

	def test_changing_an_existing_value_revokes(self):
		self.store.pe_docs["PE-1"]["reference_no"] = "OLD"
		self.fail_submission()
		self.assertEqual(self.edit("creator@x", {"reference_no": "OLD"}, {"reference_no": "NEW"}), "reset")
		self.assertTrue(self.revoked())

	def test_clearing_a_value_revokes(self):
		self.fail_submission()
		self.assertEqual(self.edit("creator@x", {"reference_no": "A"}, {"reference_no": None}), "reset")
		self.assertTrue(self.revoked())

	def test_unclassified_mandatory_field_revokes(self):
		self.fail_submission({"code": "MANDATORY_MISSING", "fields": [{"fieldname": "brand"}], "blank_completion_fields": []})
		self.assertEqual(self.edit("creator@x", {"brand": None}, {"brand": "B1"}), "reset")
		self.assertTrue(self.revoked())

	def test_completion_mixed_with_an_approved_value_change_revokes(self):
		self.fail_submission()
		for changed in ({"paid_amount": 999}, {"party_bank_account": "OTHER"}, {"party": "SUP-2"},
			{"paid_from": "Other Bank"}, {"references": [{"reference_name": "PI-9", "allocated_amount": 1}]}):
			with self.subTest(changed=changed):
				self.setUp()
				self.fail_submission()
				before = {"reference_no": None, **{k: self.store.pe_docs["PE-1"].get(k) for k in changed}}
				self.assertEqual(self.edit("creator@x", before, {"reference_no": "UTR", **changed}), "reset")
				self.assertTrue(self.revoked())

	def test_allowlisted_field_not_reported_or_blank_at_failure_revokes(self):
		self.fail_submission({"code": "VALIDATION_FAILED", "fields": [], "blank_completion_fields": []})
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR"}), "reset")

	def test_failure_record_without_classification_revokes(self):
		self.fail_submission({"code": "UNEXPECTED_ERROR", "fields": []})
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR"}), "reset")

	def test_unauthorised_actor_revokes(self):
		for actor in ("v2@x", "creator2@x", "generic@x"):
			with self.subTest(actor=actor):
				self.setUp()
				self.fail_submission()
				self.assertEqual(self.edit(actor, {"reference_no": None}, {"reference_no": "UTR"}), "reset")
				self.assertTrue(self.revoked())

	def test_actor_without_write_permission_revokes(self):
		self.fail_submission()
		self.store.denied.add(("creator@x", "PE-1", "write"))
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR"}), "reset")

	def test_completion_outside_a_failed_submission_revokes(self):
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)  # writes OFF: Approved, submission blocked (not a failed submission)
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR"}), "reset")

	def test_company_change_with_completion_revokes(self):
		self.fail_submission()
		self.store.pes["PE-1"]["company"] = "Company B"
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR"}), "reset")


class TestW2RetryRevalidation(W2):
	def test_retry_requires_submit_permission_before_any_attempt(self):
		self.fail_submission()
		self.store.denied.add(("a1@x", "PE-1", "submit"))
		with self.assertRaises(errors.NotPermitted):
			self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.store.submit_calls, ["PE-1"])  # only the original failed attempt
		self.assertEqual(self.stage(), S.SUBMISSION_FAILED)

	def test_out_of_band_change_after_completion_is_still_caught_by_backstop(self):
		self.fail_submission()
		self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR"})
		self.store.pe_docs["PE-1"]["paid_amount"] = 1  # changed without hooks
		res = self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(res["error"]["code"], "PAYMENT_CHANGED")
		self.assertEqual(self.stage(), S.PENDING_VERIFICATION)
		self.assertEqual(self.store.submit_calls, ["PE-1"])


class TestW2Rules(unittest.TestCase):
	def test_allowlist_is_explicit_and_conservative(self):
		self.assertEqual(rules.COMPLETION_ONLY_FIELDS, ("reference_no", "reference_date"))

	def test_completion_only_change(self):
		ok = rules.completion_only_change
		self.assertTrue(ok(["reference_no"], {"reference_no": None}, {"reference_no": "U"}, {"reference_no"}))
		self.assertFalse(ok([], {}, {}, {"reference_no"}))
		self.assertFalse(ok(["reference_no"], {"reference_no": "A"}, {"reference_no": "B"}, {"reference_no"}))
		self.assertFalse(ok(["reference_no"], {"reference_no": None}, {"reference_no": None}, {"reference_no"}))
		self.assertFalse(ok(["reference_no"], {"reference_no": None}, {"reference_no": "U"}, set()))
		self.assertFalse(ok(["brand"], {"brand": None}, {"brand": "B"}, {"brand"}))
		self.assertFalse(ok(["reference_no", "paid_amount"], {"reference_no": None, "paid_amount": 1},
			{"reference_no": "U", "paid_amount": 2}, {"reference_no", "paid_amount"}))

	def test_failure_record_classifies_blank_allowlisted_fields(self):
		from saarthierp_payment_management.workflow.store import describe_submission_error

		meta = frappe._dict(get_label=lambda f: f)
		doc = frappe._dict(name="PE-1", reference_no=None, reference_date="2026-11-18", brand=None, meta=meta)
		for exc in (frappe.ValidationError("Reference No and Reference Date is mandatory"),
			frappe.MandatoryError("[Payment Entry, PE-1]: reference_no, brand")):
			out = describe_submission_error(exc, doc)
			self.assertEqual(out["blank_completion_fields"], ["reference_no"])  # never brand (not classified)


# ================================================================ schema, adoption, branch

class TestSchemaAndAdoption(unittest.TestCase):
	def defn(self, name):
		return adoption.app_definition(name)

	def test_doctype_options_include_new_stage_and_events(self):
		state = self.defn(STATE_DOCTYPE)
		audit = self.defn("SaarthiERP Payment Workflow Audit Log")
		opts = {f["fieldname"]: f.get("options") for f in state["fields"] + audit["fields"] if f.get("fieldname")}
		self.assertIn(S.CLOSED_INELIGIBLE, opts["stage"].split("\n"))
		for field in ("from_state", "to_state"):
			self.assertIn(S.CLOSED_INELIGIBLE, opts[field].split("\n"))
		for ev in (S.EV_WORKFLOW_CLOSED, S.EV_SUBMISSION_CORRECTED):
			self.assertIn(ev, opts["event_type"].split("\n"))

	def test_doctype_modified_bumped_so_migrate_reloads_the_definitions(self):
		for name, previous in ((STATE_DOCTYPE, "2026-11-18 05:50:00.000000"),
			("SaarthiERP Payment Workflow Audit Log", "2026-11-18 06:30:00.000000")):
			self.assertGreater(self.defn(name)["modified"], previous)

	def test_select_option_superset_is_compatible_for_adoption(self):
		d = self.defn(STATE_DOCTYPE)
		db_doctype = {k: d.get(k) for k in adoption.COMPARED_DOCTYPE_PROPS}
		older = []
		for f in d["fields"]:
			if not f.get("fieldname"):
				continue
			row = {"fieldname": f["fieldname"], **{p: f.get(p) for p in adoption.COMPARED_FIELD_PROPS}}
			if f["fieldname"] == "stage":  # an earlier build: same Select field, fewer options
				row["options"] = "\n".join(o for o in f["options"].split("\n") if o != S.CLOSED_INELIGIBLE)
			older.append(row)
		self.assertEqual(adoption.compare_schema(db_doctype, older, d), [])
		removed = [dict(r, options=r["options"] + "\nLegacy Stage") if r["fieldname"] == "stage" else r for r in older]
		self.assertTrue(adoption.compare_schema(db_doctype, removed, d))  # site has an option the app lacks
		link = [dict(r, options="Company") if r["fieldname"] == "payment_entry" else r for r in older]
		self.assertTrue(adoption.compare_schema(db_doctype, link, d))  # non-Select options must match exactly


class TestW3BranchUnsupported(unittest.TestCase):
	"""P20-W3: no reliable branch source in Frappe 16.56 / ERPNext 16.54 (Branch has no company link; Payment Entry has no
	branch field). The app must not fabricate one: no Branch DocType, master or filter."""

	def test_no_branch_doctype_or_filter_in_the_app(self):
		doctypes = [p.name for p in (PKG / "saarthierp_payment_management" / "doctype").iterdir() if p.is_dir()]
		self.assertNotIn("branch", " ".join(doctypes))
		for path in PKG.rglob("*.py"):
			if "tests" in path.relative_to(PKG).parts:
				continue
			self.assertNotIn('"Branch"', path.read_text(), path.name)

	def test_role_for_new_checks_unchanged(self):
		self.assertEqual(engine.ROLE_BY_KEY["approver"], ROLE_APPROVER)
		self.assertEqual(engine.ROLE_BY_KEY["verifier"], ROLE_VERIFIER)


class TestW1PortalActions(unittest.TestCase):
	def test_closed_payment_offers_resubmission_only_when_eligible_again(self):
		from saarthierp_payment_management import portal

		wf = {"stage": S.CLOSED_INELIGIBLE, "version": 7, "allowed_actions": [S.SUBMIT_FOR_VERIFICATION]}
		receipt = frappe._dict(owner="creator@x", docstatus=0, payment_type="Receive", party_type="Supplier")
		supplier_pay = frappe._dict(receipt, payment_type="Pay")
		self.assertEqual(portal._allowed_actions(wf, "creator@x", {ROLE_CREATOR}, receipt), [])
		self.assertEqual(portal._allowed_actions(wf, "creator@x", {ROLE_CREATOR}, supplier_pay),
			[S.SUBMIT_FOR_VERIFICATION])


# ================================================================ Phase 2.2 finalisation: accepted P22-S2 controls

class TestW2CorrectionAuditControls(W2):
	"""Owner-accepted residual risk P22-S2, mandatory controls: before/after values, user and time, explicit
	post-approval / post-submission-failure classification, field-level permissions, other fields still restricted."""

	def correction_event(self):
		ev = self.store.list_audit("PE-1")[-1]
		self.assertEqual(ev["event_type"], S.EV_SUBMISSION_CORRECTED)
		return ev, json.loads(ev["metadata"])

	def test_records_before_and_after_values_user_time_and_correction_type(self):
		self.fail_submission()
		st = self.store.get_state("PE-1")
		self.assertEqual(self.edit("a2@x", {"reference_no": None, "reference_date": None},
			{"reference_no": "UTR-777", "reference_date": "2026-11-18"}), "completed")
		ev, meta = self.correction_event()
		self.assertEqual(meta["values"], {"reference_no": {"before": None, "after": "UTR-777"},
			"reference_date": {"before": None, "after": "2026-11-18"}})
		self.assertEqual((ev["actor"], meta["corrected_by"]), ("a2@x", "a2@x"))
		self.assertTrue(ev["event_time"])
		self.assertEqual(meta["corrected_at"], str(ev["event_time"]))
		self.assertEqual(meta["correction_type"], "post_approval_after_failed_submission")
		self.assertIn("post-approval", ev["reason"].lower())
		self.assertIn("failed accounting submission", ev["reason"].lower())
		self.assertEqual((meta["approved_by"], meta["approved_on"]), (st["approver"], str(st["approved_on"])))
		self.assertEqual(meta["failure_code"], "VALIDATION_FAILED")
		self.assertEqual(meta["submission_attempts"], st["submission_attempts"])
		self.assertTrue(meta["approval_retained"])

	def test_only_changed_fields_are_recorded(self):
		self.fail_submission()
		self.edit("creator@x", {"reference_no": None}, {"reference_no": "UTR-1"})
		_, meta = self.correction_event()
		self.assertEqual(meta["values"], {"reference_no": {"before": None, "after": "UTR-1"}})
		self.assertEqual(meta["completed_fields"], ["reference_no"])

	def test_field_level_write_permission_is_enforced(self):
		"""No write access at the field's permission level: the change is not a permitted completion (revoked)."""
		self.fail_submission()
		self.store.field_denied.add(("creator@x", "reference_date"))
		self.assertEqual(self.edit("creator@x", {"reference_no": None, "reference_date": None},
			{"reference_no": "U", "reference_date": "2026-11-18"}), "reset")
		self.assertTrue(self.revoked())

	def test_field_permission_checked_for_exactly_the_changed_fields(self):
		self.fail_submission()
		self.store.field_denied.add(("creator@x", "reference_date"))  # not changed in this edit
		self.assertEqual(self.edit("creator@x", {"reference_no": None}, {"reference_no": "U"}), "completed")
		self.assertEqual(self.store.field_checks[-1], ("creator@x", "PE-1", ("reference_no",)))

	def test_allowlist_not_broadened(self):
		self.assertEqual(rules.COMPLETION_ONLY_FIELDS, ("reference_no", "reference_date"))


class TestFieldPermissionStore(unittest.TestCase):
	"""FrappeStore.can_write_fields: Frappe 16.56 Document.has_permlevel_access_to(field, permission_type="write")
	for the session user; anything else fails closed."""

	def setUp(self):
		from saarthierp_payment_management.workflow.store import FrappeStore

		self.store = FrappeStore()
		self.levels = {"reference_no": 0, "reference_date": 1}
		self.allowed = {0}
		test = self

		class Doc:
			meta = frappe._dict(get_field=lambda f: frappe._dict(fieldname=f, permlevel=test.levels[f]) if f in test.levels else None)

			def has_permlevel_access_to(self, fieldname, df=None, permission_type="read"):
				if permission_type != "write":
					raise AssertionError(f"unexpected permission type {permission_type!r}")
				return df.permlevel in test.allowed

		frappe._docs[("Payment Entry", "PE-1")] = Doc()
		frappe.session.user = "creator@x"
		self.addCleanup(lambda: frappe._docs.pop(("Payment Entry", "PE-1"), None))

	def test_allowed_and_denied_permlevels(self):
		self.assertTrue(self.store.can_write_fields("creator@x", "PE-1", ["reference_no"]))
		self.assertFalse(self.store.can_write_fields("creator@x", "PE-1", ["reference_no", "reference_date"]))
		self.allowed = {0, 1}
		self.assertTrue(self.store.can_write_fields("creator@x", "PE-1", ["reference_no", "reference_date"]))

	def test_fails_closed(self):
		self.assertFalse(self.store.can_write_fields("someone-else@x", "PE-1", ["reference_no"]))  # not the session user
		self.assertFalse(self.store.can_write_fields("creator@x", "PE-1", ["no_such_field"]))
		self.assertFalse(self.store.can_write_fields("creator@x", "PE-1", []))
		self.assertFalse(self.store.can_write_fields("creator@x", "PE-MISSING", ["reference_no"]))
		frappe.session.user = "Administrator"
		self.assertTrue(self.store.can_write_fields("Administrator", "PE-1", ["reference_no"]))
		frappe.session.user = "Guest"
		self.assertFalse(self.store.can_write_fields("Guest", "PE-1", ["reference_no"]))


class TestW1ConfirmedReEntry(W1):
	"""Owner-confirmed P20-W1: same Payment Entry, original creator only, fresh verification and approval, all earlier
	audit events preserved."""

	def test_same_payment_entry_fresh_cycle_and_history_kept(self):
		self.to_stage(S.APPROVED)
		self.make_ineligible()
		history = [dict(e) for e in self.store.list_audit("PE-1")]
		self.store.pes["PE-1"].update(payment_type="Pay", party_type="Supplier")
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		st = self.store.get_state("PE-1")
		self.assertEqual(st["payment_entry"], "PE-1")  # the same Payment Entry and workflow record
		self.assertEqual(list(self.store.states), ["PE-1"])
		self.assertEqual(self.store.list_audit("PE-1")[:len(history)], history)
		for field in ("verifier", "verified_on", "approver", "approved_on", "approval_comment"):
			self.assertIsNone(st[field], field)
		self.assertEqual((st["verification_status"], st["approval_status"], st["submission_status"]),
			("Pending", "Not Started", "Not Started"))
		# a fresh decision is required: approving before a new verification is impossible
		with self.assertRaises(errors.InvalidTransition):
			self.act("a1@x", S.APPROVE)
		self.act("v2@x", S.VERIFY)
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.stage(), S.APPROVED)

	def test_only_original_creator_even_with_creator_role_and_visibility(self):
		self.to_stage(S.PENDING_VERIFICATION)
		self.make_ineligible()
		self.store.pes["PE-1"].update(payment_type="Pay", party_type="Supplier")
		for user, exc in (("cv@x", errors.NotPermitted), ("creator2@x", errors.NotFound), ("v1@x", errors.NotPermitted),
			("a1@x", errors.NotPermitted)):
			with self.subTest(user=user):
				with self.assertRaises(exc):
					self.act(user, S.SUBMIT_FOR_VERIFICATION)
		self.assertEqual(self.stage(), S.CLOSED_INELIGIBLE)

