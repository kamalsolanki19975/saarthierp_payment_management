"""SaarthiERP payment workflow engine. Pure module: all I/O goes through a `store` object.

The production store is `workflow.store.FrappeStore`; tests use an in-memory double. Store contract:

	now() -> datetime
	user_roles(user) -> set[str]
	user_companies(user) -> set[str]                 # companies the user is explicitly permitted (fail-closed)
	get_payment_entry(name, for_update=False) -> dict | None
	        keys: name, owner, company, docstatus, payment_type, party_type, modified_by
	get_payment_reference_doctypes(name) -> iterable[str]
	payment_document(name) -> dict                   # full PE as stored (DB representation, parent row locked)
	payment_snapshot_hash(name) -> str
	has_doc_permission(user, name, ptype) -> bool    # standard Frappe permission on the Payment Entry
	can_write_fields(user, name, fields) -> bool     # field-level (permlevel) write access, session user only
	notify(event, state, actor, role=None, users=(), exclude=())  # in-app notification, delivered after commit
	get_state(name, for_update=False) -> dict | None
	save_state(state, is_new)                        # raises errors.DuplicateKey if a concurrent insert won
	find_audit_by_key(key) -> dict | None
	insert_audit(event)                              # raises errors.DuplicateKey on idempotency key clash
	list_audit(payment_entry, cycle=None, companies=None, start=0, limit=None) -> list[dict]   # oldest first
	list_states(companies, stage, creator, submission_status, limit, start) -> list[dict]
	financial_writes_enabled() -> bool
	transaction() -> context manager (rolls back on exception)
	commit(); rollback()
	submit_payment_entry(name)                       # raises errors.SubmissionFailed(error) or errors.TransactionAborted
	engine_submission_in_progress(name) -> bool

Concurrency protocol for every user action (Phase 1.2, see PHASE1-2-SECURITY-REVIEW.md):
	1. lock the Payment Entry row (SELECT ... FOR UPDATE; the row always exists);
	2. read the workflow-state row and, only if it exists, re-read it with SELECT ... FOR UPDATE. No locking read
	   is ever issued for a row that may not exist (that would take InnoDB gap locks and could deadlock unrelated
	   payments, audit F-07). A first-time insert that loses a race hits the primary key and becomes a version
	   conflict;
	3. idempotency: the latest request key is held on the locked state row (fresh under REPEATABLE READ); older keys
	   are looked up in the audit log (plain read); the unique index on the audit key is the final barrier;
	4. re-check role, company scope (live PE company), stage completion (first action wins), expected version,
	   transition, change backstop, separation of duties;
	5. write state (version + 1) and audit events in the same transaction.
"""

import json

from saarthierp_payment_management.constants import (
	ADMINISTRATOR,
	AUDIT_DOCTYPE,
	GUEST,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_VERIFIER,
)
from saarthierp_payment_management.workflow import errors, rules
from saarthierp_payment_management.workflow import snapshot as snap
from saarthierp_payment_management.workflow import states as S

ROLE_BY_KEY = {"creator": ROLE_CREATOR, "verifier": ROLE_VERIFIER, "approver": ROLE_APPROVER}
REVIEW_ROLES = frozenset({ROLE_VERIFIER, ROLE_APPROVER})
PLATFORM_ROLES = frozenset({ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER})

STATE_FIELDS = (
	"payment_entry", "company", "stage", "version", "cycle", "creator", "submitted_by", "last_submitted_on",
	"stage_entered_on", "verification_status", "verifier", "verified_on", "verification_comment",
	"quality_check", "quantity_check", "price_check", "ledger_check", "no_debit_note_applied",
	"costing_check", "attachment_check",
	"returned_by", "returned_on", "return_reason", "approval_status", "approver", "approved_on",
	"approval_comment", "rejected_by", "rejected_on", "rejection_reason", "submission_status",
	"submission_requested_on", "submission_attempts", "last_submission_attempt_on", "submission_error",
	"snapshot_hash", "last_reset_on", "cycle_editors", "last_idempotency_key", "last_request_hash", "last_actor",
)
REVIEW_CHECKPOINT_FIELDS = (
	"quality_check", "quantity_check", "price_check", "ledger_check", "no_debit_note_applied",
	"costing_check", "attachment_check",
)
CREATOR_CHECKPOINT_FIELDS = ("price_check", "attachment_check")
VERIFIER_CHECKPOINT_FIELDS = tuple(
	field for field in REVIEW_CHECKPOINT_FIELDS if field not in CREATOR_CHECKPOINT_FIELDS
)
# Never returned by the API.
INTERNAL_FIELDS = ("snapshot_hash", "submission_error", "cycle_editors", "last_idempotency_key", "last_request_hash",
	"last_actor")
CYCLE_FIELDS = (
	"verifier", "verified_on", "verification_comment", "returned_by", "returned_on", "return_reason",
	*REVIEW_CHECKPOINT_FIELDS,
	"approver", "approved_on", "approval_comment", "rejected_by", "rejected_on", "rejection_reason",
	"submission_error", "submission_requested_on",
)
DB_CONFLICT_ERROR = {
	"code": "DATABASE_CONFLICT", "title": "Payment could not be posted to accounts",
	"what": "The Payment Entry was not submitted.",
	"why": "The database was busy with a conflicting change and cancelled this attempt. Nothing was posted.",
	"action": "Retry the submission.", "fields": [],
}


# ---------------------------------------------------------------- helpers

def _not_found():
	return errors.NotFound(
		"Payment not found.",
		why="It does not exist, or it belongs to a company you are not permitted to access.",
		action="Check the payment number, or ask the platform administrator for access to its company.",
	)


def _require_user(actor):
	if not actor or actor == GUEST:
		raise errors.NotPermitted("Please sign in.", why="This action needs a signed-in user.", action="Sign in and retry.")


def _authorize_view(store, actor, roles, pe):
	"""Company scope (live PE company) + standard document permission + payment-specific visibility.
	Out of scope == not found."""
	if pe is None:
		raise _not_found()
	if pe.get("company") not in store.user_companies(actor):
		raise _not_found()
	if not store.has_doc_permission(actor, pe["name"], "read"):
		raise _not_found()
	if actor == ADMINISTRATOR or roles & REVIEW_ROLES:
		return
	if ROLE_CREATOR in roles and pe.get("owner") == actor:
		return
	raise _not_found()


def _lock_state(store, name):
	"""Locking read only for a row that exists (no gap locks; audit F-07)."""
	return store.get_state(name, for_update=True) if store.get_state(name) else None


def _new_state(pe, now):
	state = {f: None for f in STATE_FIELDS}
	state.update(
		payment_entry=pe["name"], company=pe["company"], stage=S.DRAFT, version=0, cycle=0, creator=pe["owner"],
		verification_status="Not Started", approval_status="Not Started", submission_status="Not Started",
		submission_attempts=0, stage_entered_on=now,
	)
	return state


def _event(state, event_type, actor, now, from_state, to_state, **extra):
	"""Audit event. `company` is the payment's company at the time of the event (historical context)."""
	ev = {
		"payment_entry": state["payment_entry"], "workflow_state": state["payment_entry"], "company": state["company"],
		"event_type": event_type, "from_state": from_state, "to_state": to_state, "actor": actor,
		"event_time": now, "cycle": state["cycle"], "comment": None, "reason": None, "changed_fields": None,
		"metadata": None, "idempotency_key": None, "request_hash": None,
	}
	for key, value in extra.items():
		as_json = key in ("changed_fields", "metadata") and value is not None and not isinstance(value, str)
		ev[key] = json.dumps(value, sort_keys=True, default=str) if as_json else value
	return ev


def _refresh_company(state, pe):
	"""M-01: the workflow record always carries the Payment Entry's current company. Returns the previous company
	if it changed, else None."""
	if pe and pe.get("company") and state.get("company") != pe["company"]:
		previous = state.get("company")
		state["company"] = pe["company"]
		return previous
	return None


def _record_company_change(store, state, pe, actor, now):
	"""If the Payment Entry's company differs from the workflow record's, move the record to the new company and
	record a dedicated `company_changed` event. Event-time attribution (OWN-D-06): the event is written after the move,
	so it belongs to the NEW company; the old and new companies are kept as explicit metadata. Earlier events are
	never touched (audit rows are insert-only). Returns the previous company or None."""
	previous = _refresh_company(state, pe)
	if previous:
		store.insert_audit(_event(state, S.EV_COMPANY_CHANGED, actor, now, state["stage"], state["stage"],
			metadata={"company_changed_from": previous, "company_changed_to": state["company"]}))
	return previous


def _in_scope(pe) -> bool:
	return bool(pe) and rules.in_workflow_scope(pe.get("payment_type"), pe.get("party_type"))


def _close_ineligible(store, state, pe, actor, now, cause, fields=None, idempotency_key=None, request_hash=None):
	"""P20-W1: close the workflow of a payment that is no longer an outgoing supplier payment. Only the workflow record
	changes (stage, version); the Payment Entry is not touched and every earlier audit event is kept. The closure event
	records the actor, the reason and the payment's current type."""
	stage = state["stage"]
	state.update(stage=S.CLOSED_INELIGIBLE, stage_entered_on=now, version=state["version"] + 1)
	if idempotency_key:
		state.update(last_idempotency_key=idempotency_key, last_request_hash=request_hash, last_actor=actor)
	store.save_state(state, False)
	ptype, party = (pe or {}).get("payment_type"), (pe or {}).get("party_type")
	ev = _event(state, S.EV_WORKFLOW_CLOSED, actor, now, stage, S.CLOSED_INELIGIBLE,
		reason=f"The payment is no longer an outgoing payment to a supplier (payment type {ptype}, party type {party}).",
		changed_fields=fields, metadata={"cause": cause, "payment_type": ptype, "party_type": party})
	ev.update(idempotency_key=idempotency_key, request_hash=request_hash)
	store.insert_audit(ev)


def _classified_missing(state) -> set:
	"""Fields the failed submission classified as missing: named by the error, or allow-listed and blank on the document
	when it failed (store.describe_submission_error)."""
	try:
		error = json.loads(state.get("submission_error") or "{}")
	except (TypeError, ValueError):
		return set()
	if not isinstance(error, dict):
		return set()
	named = {f.get("fieldname") for f in (error.get("fields") or []) if isinstance(f, dict)}
	blank = {f for f in (error.get("blank_completion_fields") or []) if isinstance(f, str)}
	return {f for f in named | blank if f}


def _is_completion(store, state, actor, before, after, fields, moved) -> bool:
	"""P20-W2: an approval-preserving completion after a failed accounting submission. Every condition must hold;
	anything else is an ordinary change and revokes the approval."""
	if state["stage"] != S.SUBMISSION_FAILED or state.get("approval_status") != "Approved" or moved:
		return False
	if not rules.completion_only_change(fields, snap.normalise(before), snap.normalise(after), _classified_missing(state)):
		return False
	roles = store.user_roles(actor)
	authorised = (ROLE_CREATOR in roles and actor == state.get("creator")) or ROLE_APPROVER in roles
	return (bool(authorised) and store.has_doc_permission(actor, state["payment_entry"], "write")
		and store.can_write_fields(actor, state["payment_entry"], list(fields)))  # field-level permissions (P22-S2)


CORRECTION_TYPE = "post_approval_after_failed_submission"


def _correction_event(state, actor, now, before, after, fields):
	"""The audit record of a permitted bank-reference correction (owner controls for residual risk P22-S2): before and
	after values of every corrected field, who corrected and when, and an explicit post-approval / post-failure label."""
	b, a = snap.normalise(before), snap.normalise(after)
	try:
		failure = json.loads(state.get("submission_error") or "{}")
	except (TypeError, ValueError):
		failure = {}
	return _event(state, S.EV_SUBMISSION_CORRECTED, actor, now, state["stage"], state["stage"],
		reason="Post-approval correction after a failed accounting submission: previously blank bank reference "
			"field(s) completed; approval retained.",
		changed_fields=fields,
		metadata={
			"correction_type": CORRECTION_TYPE,
			"approval_retained": True,
			"completed_fields": list(fields),
			"values": {f: {"before": b.get(f), "after": a.get(f)} for f in fields},
			"corrected_by": actor,
			"corrected_at": str(now),
			"approved_by": state.get("approver"),
			"approved_on": str(state.get("approved_on")) if state.get("approved_on") is not None else None,
			"failure_code": (failure or {}).get("code") if isinstance(failure, dict) else None,
			"submission_attempts": state.get("submission_attempts"),
		})


# ---------------------------------------------------------------- in-app notifications (final review F-02)

def _notify_submission(store, state, actor):
	if state["stage"] == S.SUBMITTED:
		store.notify("submitted", state, actor, users=[state.get("creator")])
	elif state["stage"] == S.SUBMISSION_FAILED:
		store.notify("submission_failed", state, actor, users=[state.get("creator"), state.get("approver")])


def _notify_action(store, action, state, actor):
	"""Who is told about an action (confirmed rules: broadcast to eligible reviewers, first action wins; the creator
	hears about outcomes). The store filters every recipient by company access and read permission and never notifies
	the actor, Administrator or Guest."""
	creator = state.get("creator")
	if action == S.SUBMIT_FOR_VERIFICATION:
		store.notify("verification_requested", state, actor, role=ROLE_VERIFIER)
	elif action == S.VERIFY:
		p = cycle_participants(store, state)
		exclude = {creator} | p["submitted"] | p["verified"] | p["edited"]  # cannot approve (separation of duties)
		store.notify("approval_requested", state, actor, role=ROLE_APPROVER, exclude=exclude)
	elif action == S.RETURN:
		store.notify("returned", state, actor, users=[creator])
	elif action == S.APPROVE:
		store.notify("approved", state, actor, users=[creator])
	elif action == S.REJECT:
		store.notify("rejected", state, actor, users=[creator])
	elif action == S.RETRY_SUBMISSION:
		_notify_submission(store, state, actor)


def _decision_details(state, kind):
	if kind == "verifier":
		if state.get("verification_status") == "Returned":
			return {"stage": state["stage"], "decision": "Returned", "by": state.get("returned_by"),
				"at": state.get("returned_on"), "comment": state.get("return_reason")}
		return {"stage": state["stage"], "decision": "Verified", "by": state.get("verifier"),
			"at": state.get("verified_on"), "comment": state.get("verification_comment")}
	if state.get("approval_status") == "Rejected":
		return {"stage": state["stage"], "decision": "Rejected", "by": state.get("rejected_by"),
			"at": state.get("rejected_on"), "comment": state.get("rejection_reason")}
	return {"stage": state["stage"], "decision": "Approved", "by": state.get("approver"),
		"at": state.get("approved_on"), "comment": state.get("approval_comment")}


def _check_not_already_acted(action, state):
	"""First action wins: a later action on a completed stage is refused with who/when/comment."""
	if not state:
		return
	if action in S.VERIFIER_ACTIONS and state.get("verification_status") in ("Completed", "Returned"):
		d = _decision_details(state, "verifier")
		raise errors.AlreadyActed(
			"This payment has already been reviewed.",
			why=f"{d['decision']} by {d['by']} at {d['at']}.",
			action="No action is needed. Refresh to see the current status.",
			details=d,
		)
	if action in S.APPROVER_ACTIONS and state.get("approval_status") in ("Approved", "Rejected"):
		d = _decision_details(state, "approver")
		raise errors.AlreadyActed(
			"This payment has already been decided.",
			why=f"{d['decision']} by {d['by']} at {d['at']}.",
			action="No action is needed. Refresh to see the current status.",
			details=d,
		)


def _editors(state) -> set:
	try:
		return set(json.loads(state.get("cycle_editors") or "[]"))
	except ValueError:
		return set()


def _set_editors(state, users):
	state["cycle_editors"] = json.dumps(sorted(u for u in users if u))


def cycle_participants(store, state) -> dict:
	"""Who submitted, verified or edited the payment in the current review.

	Authoritative source: the workflow-state row, read with SELECT ... FOR UPDATE by the caller
	(submitted_by, verifier, cycle_editors). The audit trail only adds to it (plain read, may be stale)."""
	out = {"submitted": set(), "verified": set(), "edited": _editors(state)}
	if state.get("submitted_by"):
		out["submitted"].add(state["submitted_by"])
	if state.get("verifier"):
		out["verified"].add(state["verifier"])
	for ev in store.list_audit(state["payment_entry"], cycle=state["cycle"]):
		kind = {
			S.SUBMIT_FOR_VERIFICATION: "submitted",
			S.VERIFY: "verified",
			S.EV_PAYMENT_EDITED: "edited",
			S.EV_ADMIN_CHECKPOINT_UPDATE: "edited",
		}.get(ev.get("event_type"))
		if kind == "edited" and _detected_by_workflow(ev):
			continue  # the user whose action detected an out-of-band change did not edit the payment
		if kind:
			out[kind].add(ev.get("actor"))
	return out


def _detected_by_workflow(ev) -> bool:
	try:
		return bool(json.loads(ev.get("metadata") or "{}").get("detected_by_workflow"))
	except (ValueError, AttributeError):
		return False


def display_status(state) -> str:
	"""User-facing status (M-04). Never says "Submitted" unless the Payment Entry was submitted."""
	if state is None:
		return S.DRAFT
	stage, sub = state.get("stage"), state.get("submission_status")
	if stage == S.APPROVED:
		if sub == "Pending":
			return "Submission Pending"
		if sub == "Blocked - Financial Writes Disabled":
			return "Approved - Submission Blocked (Financial Writes Disabled)"
		return "Approved - Not Yet Submitted"
	return stage


def summary(state, actor=None, roles=frozenset(), participants=None) -> dict:
	"""Workflow view returned by the API. Contains no financial amounts."""
	if state is None:
		return {"stage": S.DRAFT, "display_status": S.DRAFT, "version": 0, "cycle": 0, "allowed_actions": []}
	out = {f: state.get(f) for f in STATE_FIELDS if f not in INTERNAL_FIELDS}
	if not roles.intersection(REVIEW_ROLES) or state.get("stage") == S.DRAFT:
		for field in REVIEW_CHECKPOINT_FIELDS:
			out.pop(field, None)
	err = state.get("submission_error")
	try:
		out["submission_error"] = json.loads(err) if isinstance(err, str) and err else err
	except ValueError:
		out["submission_error"] = {"what": "Submission failed.", "why": "", "action": ""}
	out["display_status"] = display_status(state)
	allowed = []
	if actor:
		for action, (from_states, role_key, _reason) in S.TRANSITIONS.items():
			if role_key == "administrator":
				authorized = actor == ADMINISTRATOR
			else:
				authorized = ROLE_BY_KEY[role_key] in roles
			if state["stage"] in from_states and authorized:
				if role_key == "creator" and actor != state.get("creator"):
					continue
				if role_key == "approver" and participants is not None and rules.approver_conflicts(
					actor, state.get("creator"), participants):
					continue
				allowed.append(action)
	out["allowed_actions"] = allowed
	return out


# ---------------------------------------------------------------- reads

def get_workflow(store, actor, payment_entry) -> dict:
	_require_user(actor)
	roles = store.user_roles(actor)
	pe = store.get_payment_entry(payment_entry)
	_authorize_view(store, actor, roles, pe)
	state = store.get_state(payment_entry)
	participants = cycle_participants(store, state) if state else None
	return summary(state, actor, roles, participants)


AUDIT_KEEP = ("event_type", "from_state", "to_state", "actor", "event_time", "cycle", "comment", "reason",
	"changed_fields", "metadata", "company")
AUDIT_PAGE_MAX = 200


def audit_history(store, actor, payment_entry, limit=50, start=0) -> list[dict]:
	"""Event-time company access (OWN-D-06). Each event is returned only if ITS OWN company (the company the payment
	belonged to when the event was recorded) is one of the actor's Company User Permissions. Access to the current
	Payment Entry is neither required nor used, so historical access never discloses current payment data, and it
	never authorises an action (actions authorise against the live Payment Entry in act()).
	Missing payment, inaccessible payment and "no matching events" all return the same empty list; pagination is
	applied after filtering and no total is returned, so inaccessible events cannot be counted."""
	_require_user(actor)
	roles = store.user_roles(actor)
	if not roles & PLATFORM_ROLES:
		raise errors.NotPermitted("You do not have access to SaarthiERP payments.",
			action="Ask the platform administrator for a SaarthiERP payment role.")
	try:
		limit = max(1, min(int(limit or 50), AUDIT_PAGE_MAX))
		start = max(0, int(start or 0))
	except (TypeError, ValueError):
		raise errors.InvalidInput("Paging values must be numbers.") from None
	if not isinstance(payment_entry, str) or not payment_entry or len(payment_entry) > 140:
		return []
	companies = store.user_companies(actor, doctype=AUDIT_DOCTYPE)
	if not companies:
		return []
	if not roles & REVIEW_ROLES:
		# Creator-only users: events of payments they created (from the workflow record, not the current PE).
		state = store.get_state(payment_entry)
		if not state or state.get("creator") != actor:
			return []
	# Phase 2.0 (P20-P1): company filter and paging are applied by the store (in SQL), never by loading the whole trail.
	# Same result as filtering first and then slicing; still no total count.
	page = store.list_audit(payment_entry, companies=sorted(companies), start=start, limit=limit)
	visible = [ev for ev in page if ev.get("company") in companies]  # defence in depth: event-time company re-checked
	result = [{k: ev.get(k) for k in AUDIT_KEEP} for ev in visible]
	if not roles & REVIEW_ROLES:
		for event in result:
			if event.get("event_type") == S.VERIFY:
				event["metadata"] = None
	return result


def list_workflows(store, actor, stage=None, limit=20, start=0, submission_status=None) -> list[dict]:
	_require_user(actor)
	roles = store.user_roles(actor)
	if not roles & PLATFORM_ROLES:
		raise errors.NotPermitted("You do not have access to SaarthiERP payments.",
			action="Ask the platform administrator for a SaarthiERP payment role.")
	if stage is not None and stage not in S.ALL_STATES:
		raise errors.InvalidInput("Unknown workflow stage.", action="Choose a stage from the list.")
	if submission_status is not None and submission_status not in S.SUBMISSION_STATUSES:
		raise errors.InvalidInput("Unknown submission status.", action="Choose a status from the list.")
	companies = store.user_companies(actor)
	if not companies:
		return []
	creator = None if roles & REVIEW_ROLES else actor  # creators see only their own payments
	limit = max(1, min(int(limit or 20), 50))
	start = max(0, int(start or 0))
	rows = store.list_states(sorted(companies), stage, creator, submission_status, limit, start)
	visible = []
	for row in rows:
		# Defence in depth: the store filtered by company; re-check the live PE company and permission per row.
		pe = store.get_payment_entry(row["payment_entry"])
		if pe and pe.get("company") in companies and store.has_doc_permission(actor, row["payment_entry"], "read"):
			visible.append(summary(row))
	return visible


# ---------------------------------------------------------------- actions

def act(store, actor, action, payment_entry, expected_version, idempotency_key, comment=None, reason=None,
		checkpoints=None) -> dict:
	_require_user(actor)
	if action not in S.TRANSITIONS:
		raise errors.InvalidInput("Unknown workflow action.", action="Use one of: " + ", ".join(S.USER_ACTIONS) + ".")
	checkpoints = _check_checkpoints(action, checkpoints)
	from_states, role_key, needs_reason = S.TRANSITIONS[action]
	key = rules.check_idempotency_key(idempotency_key)
	version = rules.check_expected_version(expected_version)
	comment = rules.clean_comment(comment)
	reason = rules.clean_reason(reason) if needs_reason else None
	if action not in (S.VERIFY, S.APPROVE):
		comment = None  # returns and rejections carry a mandatory reason instead
	rhash = rules.request_hash(action, payment_entry, version, comment, reason, checkpoints)

	roles = store.user_roles(actor)
	if role_key == "administrator":
		if actor != ADMINISTRATOR:
			raise errors.NotPermitted(
				"Only Administrator can update review checkpoints.",
				why="This action is reserved for the built-in Administrator account.",
				action="Sign in as Administrator to update checkpoints.",
			)
	elif ROLE_BY_KEY[role_key] not in roles:
		raise errors.NotPermitted(
			"You are not allowed to perform this action.",
			why=f"It requires the {ROLE_BY_KEY[role_key]} role.",
			action="Ask the platform administrator if you should have this role.",
		)

	approved_now = False
	with store.transaction():
		pe = store.get_payment_entry(payment_entry, for_update=True)  # lock 1: Payment Entry row (always exists)
		_authorize_view(store, actor, roles, pe)
		state = _lock_state(store, payment_entry)  # lock 2: workflow-state row, only if it exists

		replay = _replay_if_known(store, state, key, actor, rhash, payment_entry)
		if replay is not None:
			return replay

		is_new = state is None
		now = store.now()
		if state is not None:
			_record_company_change(store, state, pe, actor, now)

		if state is not None and action != S.SUBMIT_FOR_VERIFICATION:
			if state["stage"] == S.CLOSED_INELIGIBLE:
				raise _invalid_transition(action, S.CLOSED_INELIGIBLE)
			if state["stage"] in S.CLOSE_IF_INELIGIBLE and not _in_scope(pe):
				# P20-W1 backstop: the payment became ineligible without the document hooks noticing. Close (committed)
				# and refuse the action.
				_close_ineligible(store, state, pe, actor, now, cause="payment_no_longer_eligible_detected_by_workflow",
					idempotency_key=key, request_hash=rhash)
				store.notify("closed", state, actor, users=[state.get("creator")])
				err = errors.NotInScope(
					"This payment is no longer an outgoing payment to a supplier.",
					why="Its payment type or party changed, so its SaarthiERP review has been closed.",
					action="No review action is possible. If it should be a supplier payment, correct it and submit it again.")
				return {"ok": False, "replayed": False, "error": err.as_dict(), "workflow": summary(state)}

		if action == S.SUBMIT_FOR_VERIFICATION:
			_check_creator(store, actor, pe, state)
		_check_not_already_acted(action, state)

		current_stage = state["stage"] if state else S.DRAFT
		current_version = state["version"] if state else 0
		if version != current_version:
			raise errors.VersionConflict(
				"This payment changed after you opened it.",
				why=f"Current stage: {current_stage}.",
				action="Reload the payment, review it again, then retry.",
				details={"current_version": current_version, "stage": current_stage},
			)
		if current_stage not in from_states:
			raise _invalid_transition(action, current_stage)

		if action in (S.VERIFY, S.APPROVE, S.RETRY_SUBMISSION, S.UPDATE_CHECKPOINTS) and state.get("snapshot_hash") and (
			store.payment_snapshot_hash(payment_entry) != state["snapshot_hash"]):
			# Backstop for writes that bypass document hooks: never verify/approve a changed payment.
			_reset(store, state, actor, now, fields=None, cause="payment_changed_outside_workflow_hooks",
				idempotency_key=key, request_hash=rhash)
			store.notify("review_restarted", state, actor, role=ROLE_VERIFIER)
			err = errors.WorkflowError(
				"This payment was changed after it was submitted for review.",
				why="Its details no longer match what was submitted, so the review has restarted.",
				action="Review the updated payment from the beginning.", code="PAYMENT_CHANGED")
			return {"ok": False, "replayed": False, "error": err.as_dict(), "workflow": summary(state)}

		if role_key == "approver":
			rules.require_separation(actor, state.get("creator"), cycle_participants(store, state))
		if action in (S.SUBMIT_FOR_VERIFICATION, S.VERIFY, S.APPROVE, S.UPDATE_CHECKPOINTS):
			required = _required_checkpoints(store, payment_entry)
			creator_required = tuple(field for field in required if field in CREATOR_CHECKPOINT_FIELDS)
			verifier_required = tuple(field for field in required if field in VERIFIER_CHECKPOINT_FIELDS)
			if action == S.SUBMIT_FOR_VERIFICATION:
				if checkpoints is not None and set(checkpoints) - set(creator_required):
					raise errors.InvalidInput("The checklist contains checkpoints the creator cannot set.")
				_require_complete_checkpoints(creator_required, checkpoints,
					"Set every applicable creator checkpoint before submitting for verification.")
			elif action == S.VERIFY:
				if checkpoints is not None and set(checkpoints) - set(required):
					raise errors.InvalidInput("The checklist contains checkpoints that do not apply to this payment.")
				_require_complete_checkpoints(creator_required, state,
					"Return this payment to its creator to complete the creator checkpoints.")
				for field in creator_required:
					if checkpoints is not None and field in checkpoints:
						was_checked = state.get(field) in (True, 1, "1")
						if checkpoints[field] != was_checked:
							raise errors.InvalidInput("The verifier cannot change creator checkpoints.")
				_require_complete_checkpoints(verifier_required, checkpoints,
					"Complete every applicable verifier checkpoint before verification.")
			elif action == S.UPDATE_CHECKPOINTS and set(checkpoints) - set(required):
				raise errors.InvalidInput("Only applicable checkpoints can be changed by Administrator.")
			else:
				if action == S.APPROVE:
					_require_complete_checkpoints(required, state,
						"Ask the creator and verifier to complete all applicable checkpoints before approval.")
		if action == S.RETRY_SUBMISSION and not store.has_doc_permission(actor, payment_entry, "submit"):
			# P20-W2: permissions are revalidated before any new accounting attempt.
			raise errors.NotPermitted(
				"You are not allowed to submit this Payment Entry.",
				why="Retrying the accounting submission needs standard submit permission on the Payment Entry.",
				action="Ask the platform administrator to check your Payment Entry permissions.")

		if is_new:
			state = _new_state(pe, now)
		before_stage = state["stage"]
		events = _apply(store, action, state, actor, now, comment, reason, payment_entry, pe, checkpoints)
		events[0].update(idempotency_key=key, request_hash=rhash)
		state.update(version=current_version + 1, last_idempotency_key=key, last_request_hash=rhash, last_actor=actor)
		try:
			store.save_state(state, is_new)
		except errors.DuplicateKey:
			# A concurrent first submission created the record after our (stale) read: treat as a conflict.
			raise errors.VersionConflict("This payment changed after you opened it.",
				action="Reload the payment and try again.") from None
		for ev in events:
			try:
				store.insert_audit(ev)
			except errors.DuplicateKey:
				raise errors.IdempotencyConflict(
					"The same request is already being processed.",
					action="Wait a moment, then refresh the payment.",
				) from None
		approved_now = action == S.APPROVE and before_stage == S.PENDING_APPROVAL

		if action == S.RETRY_SUBMISSION:
			_attempt_submission(store, state, actor, now)
			store.save_state(state, False)
		_notify_action(store, action, state, actor)

	if approved_now and store.financial_writes_enabled():
		# The approval (with submission status "Pending") is committed first, as its own event. If the process stops
		# here, the payment stays visibly "Submission Pending" and can be retried (M-04).
		store.commit()
		_submit_after_approval(store, actor, payment_entry)
	return {"ok": True, "replayed": False, "workflow": summary(store.get_state(payment_entry))}


def _replay_if_known(store, state, key, actor, rhash, payment_entry):
	"""Replay a completed request with the same key; refuse a key reused for something else."""
	if state is not None and state.get("last_idempotency_key") == key:
		known = {"actor": state.get("last_actor"), "request_hash": state.get("last_request_hash"),
			"payment_entry": payment_entry}
	else:
		known = store.find_audit_by_key(key)
	if not known:
		return None
	if known.get("actor") != actor or known.get("request_hash") != rhash or known.get("payment_entry") != payment_entry:
		raise errors.IdempotencyConflict(
			"This request key was already used for a different request.",
			action="Reload the payment and try again (a new key is generated automatically).",
		)
	return {"ok": True, "replayed": True, "workflow": summary(state)}


def _check_checkpoints(action, values):
	if values is None:
		if action == S.UPDATE_CHECKPOINTS:
			raise errors.InvalidInput("Administrator must provide the checkpoint changes.")
		return None
	if action == S.APPROVE:
		raise errors.InvalidInput("Review checkpoints are read-only during approval.")
	if action == S.SUBMIT_FOR_VERIFICATION:
		allowed = CREATOR_CHECKPOINT_FIELDS
	elif action == S.VERIFY:
		allowed = REVIEW_CHECKPOINT_FIELDS
	elif action == S.UPDATE_CHECKPOINTS:
		allowed = REVIEW_CHECKPOINT_FIELDS
	else:
		raise errors.InvalidInput("Review checkpoints may only be supplied by the creator or verifier.")
	if not isinstance(values, dict):
		raise errors.InvalidInput("Review checkpoints must be supplied as a checklist.")
	if action == S.UPDATE_CHECKPOINTS and not values:
		raise errors.InvalidInput("At least one checkpoint must be supplied.")
	if set(values) - set(REVIEW_CHECKPOINT_FIELDS):
		raise errors.InvalidInput("The verification checklist contains an unknown checkpoint.")
	if set(values) - set(allowed):
		role = "creator" if action == S.SUBMIT_FOR_VERIFICATION else (
			"Administrator" if action == S.UPDATE_CHECKPOINTS else "verifier")
		raise errors.InvalidInput(f"These checkpoints cannot be changed by the {role} at this stage.")
	checked = {}
	for field, value in values.items():
		if isinstance(value, bool):
			checked[field] = value
		elif value in (0, 1, "0", "1"):
			checked[field] = value in (1, "1")
		else:
			raise errors.InvalidInput("Verification checkpoints must be checked or unchecked.")
	return checked


def _required_checkpoints(store, payment_entry):
	reference_types = set(store.get_payment_reference_doctypes(payment_entry) or ())
	required = set()
	if "Purchase Invoice" in reference_types:
		required.update(("quality_check", "quantity_check", "price_check", "ledger_check",
			"no_debit_note_applied", "attachment_check"))
	if "Purchase Order" in reference_types:
		required.update(("price_check", "costing_check", "attachment_check"))
	return tuple(field for field in REVIEW_CHECKPOINT_FIELDS if field in required)


def _require_complete_checkpoints(required, values, next_step):
	values = values or {}
	if not required:
		return
	missing = [field for field in required if values.get(field) not in (True, 1, "1")]
	if missing:
		raise errors.InvalidInput(
			"All applicable review checkpoints are mandatory.",
			why="Every applicable checkpoint must be checked before this payment can continue.",
			action=next_step,
			details={"missing_checkpoints": missing},
			code="CHECKPOINTS_REQUIRED",
		)


def _check_creator(store, actor, pe, state):
	if not rules.in_workflow_scope(pe.get("payment_type"), pe.get("party_type")):
		raise errors.NotInScope(
			"This Payment Entry does not need SaarthiERP approval.",
			why="Only outgoing payments to suppliers go through verification and approval.",
			action="Process it through the normal ERP flow.",
		)
	if pe.get("docstatus") != 0:
		raise errors.InvalidTransition(
			"Only draft payments can be sent for verification.",
			why="This Payment Entry is already submitted or cancelled.",
			action="Create a new Payment Entry if another payment is required.",
		)
	original = state.get("creator") if state else pe.get("owner")
	if actor != original:
		raise errors.NotPermitted(
			"Only the original creator can send this payment for verification.",
			why=f"This payment was created by {original}.",
			action="Ask the creator to submit it, or create your own Payment Entry.",
		)
	if not store.has_doc_permission(actor, pe["name"], "write"):
		raise _not_found()


def _invalid_transition(action, stage):
	if stage == S.CLOSED_INELIGIBLE:
		return errors.InvalidTransition(
			"This payment's review was closed because it is no longer an outgoing supplier payment.",
			why="Closed payments cannot be verified, approved or submitted through the workflow.",
			action="If it should be a supplier payment, correct it and submit it for verification again.",
		)
	if stage == S.REJECTED:
		return errors.InvalidTransition(
			"This payment request was rejected by the approver and is closed.",
			why="An approver's rejection is final.",
			action="Create a new Payment Entry for this payment; it will start a fresh review.",
		)
	if stage in (S.SUBMITTED, S.CANCELLED):
		return errors.InvalidTransition(
			f"This payment is {stage.lower()}; no workflow action is possible.",
			action="Refresh to see the current status.",
		)
	if action == S.SUBMIT_FOR_VERIFICATION:
		return errors.InvalidTransition(
			"This payment is already in review.", why=f"Current stage: {stage}.",
			action="Wait for the review, or edit the payment if it needs correction (verification restarts).",
		)
	return errors.InvalidTransition(
		"This action is not possible at the current stage.", why=f"Current stage: {stage}.",
		action="Refresh to see the current status.",
	)


def _apply(store, action, state, actor, now, comment, reason, payment_entry, pe, checkpoints=None) -> list[dict]:
	stage = state["stage"]
	if action == S.SUBMIT_FOR_VERIFICATION:
		state["cycle"] = (state["cycle"] or 0) + 1
		for f in CYCLE_FIELDS:
			state[f] = None
		if checkpoints is not None:
			state.update(checkpoints)
		# Anyone other than the creator who changed the draft (last modifier from the LOCKED row, or edits while
		# Returned) is an editor of this review and may not approve it (OD-4). Editors accumulate until a decision.
		editors = _editors(state) | ({pe.get("modified_by")} if pe.get("modified_by") else set())
		_set_editors(state, editors - {actor})
		state.update(stage=S.PENDING_VERIFICATION, verification_status="Pending", approval_status="Not Started",
			submission_status="Not Started", submitted_by=actor, last_submitted_on=now, stage_entered_on=now,
			snapshot_hash=store.payment_snapshot_hash(payment_entry))
		return [_event(state, action, actor, now, stage, S.PENDING_VERIFICATION,
			metadata={"checkpoints": checkpoints} if checkpoints is not None else None)]
	if action == S.UPDATE_CHECKPOINTS:
		changes = {}
		for field, value in checkpoints.items():
			before = state.get(field) in (True, 1, "1")
			if before == value:
				continue
			changes[field] = {"before": before, "after": value}
			state[field] = value
		if not changes:
			raise errors.InvalidInput("The checkpoint values are already up to date.")
		return [_event(state, S.EV_ADMIN_CHECKPOINT_UPDATE, actor, now, stage, stage,
			changed_fields=sorted(changes), metadata={"checkpoints": changes})]
	if action == S.VERIFY:
		if checkpoints is not None:
			state.update({field: value for field, value in checkpoints.items()
				if field in VERIFIER_CHECKPOINT_FIELDS})
		state.update(verification_status="Completed", verifier=actor, verified_on=now, verification_comment=comment,
			approval_status="Pending", stage=S.PENDING_APPROVAL, stage_entered_on=now)
		verifier_checkpoints = ({field: value for field, value in checkpoints.items()
			if field in VERIFIER_CHECKPOINT_FIELDS} if checkpoints is not None else None)
		return [
			_event(state, action, actor, now, stage, S.VERIFICATION_COMPLETED, comment=comment,
				metadata={"checkpoints": verifier_checkpoints} if verifier_checkpoints is not None else None),
			_event(state, S.EV_ROUTED_TO_APPROVAL, actor, now, S.VERIFICATION_COMPLETED, S.PENDING_APPROVAL),
		]
	if action == S.RETURN:
		state.update(verification_status="Returned", returned_by=actor, returned_on=now, return_reason=reason,
			stage=S.RETURNED, stage_entered_on=now)
		return [_event(state, action, actor, now, stage, S.RETURNED, reason=reason)]
	if action == S.APPROVE:
		state.update(approval_status="Approved", approver=actor, approved_on=now, approval_comment=comment,
			stage=S.APPROVED, stage_entered_on=now)
		events = [_event(state, action, actor, now, stage, S.APPROVED, comment=comment)]
		if store.financial_writes_enabled():
			state.update(submission_status="Pending", submission_requested_on=now)
		else:
			state["submission_status"] = "Blocked - Financial Writes Disabled"
			events.append(_event(state, S.EV_SUBMISSION_BLOCKED, actor, now, S.APPROVED, S.APPROVED,
				metadata={"reason": "financial_writes_disabled"}))
		return events
	if action == S.REJECT:
		state.update(approval_status="Rejected", rejected_by=actor, rejected_on=now, rejection_reason=reason,
			stage=S.REJECTED, stage_entered_on=now)
		return [_event(state, action, actor, now, stage, S.REJECTED, reason=reason)]
	if action == S.RETRY_SUBMISSION:
		return [_event(state, action, actor, now, stage, stage)]
	raise errors.InvalidInput("Unknown workflow action.")


# ---------------------------------------------------------------- accounting submission

def _attempt_submission(store, state, actor, now):
	"""Submit the approved Payment Entry once. Never submits twice: docstatus is re-read with a locking read
	(the PE row is already held by this transaction), and Frappe's check_if_latest is the final barrier."""
	stage = state["stage"]
	if not store.financial_writes_enabled():
		state["submission_status"] = "Blocked - Financial Writes Disabled"
		store.insert_audit(_event(state, S.EV_SUBMISSION_BLOCKED, actor, now, stage, stage,
			metadata={"reason": "financial_writes_disabled"}))
		return
	pe = store.get_payment_entry(state["payment_entry"], for_update=True)
	state["submission_attempts"] = (state.get("submission_attempts") or 0) + 1
	state["last_submission_attempt_on"] = now
	state["submission_status"] = "Pending"
	if pe and pe.get("docstatus") == 1:
		_mark_submitted(store, state, actor, now, stage, already=True)
		return
	try:
		store.submit_payment_entry(state["payment_entry"])
	except errors.SubmissionFailed as exc:
		_mark_failed(store, state, actor, now, stage, exc.error)
		return
	_mark_submitted(store, state, actor, now, stage, already=False)


def _mark_failed(store, state, actor, now, from_stage, error):
	state.update(stage=S.SUBMISSION_FAILED, submission_status="Failed", stage_entered_on=now,
		submission_error=json.dumps(error, sort_keys=True, default=str))
	store.insert_audit(_event(state, S.EV_SUBMISSION_FAILED, actor, now, from_stage, S.SUBMISSION_FAILED,
		metadata={"code": error.get("code"), "fields": error.get("fields")}))


def _mark_submitted(store, state, actor, now, from_stage, already):
	state.update(stage=S.SUBMITTED, submission_status="Submitted", submission_error=None, stage_entered_on=now)
	store.insert_audit(_event(state, S.EV_SUBMISSION_SUCCEEDED, actor, now, from_stage, S.SUBMITTED,
		metadata={"already_submitted": already}))


def _submit_after_approval(store, actor, payment_entry):
	try:
		with store.transaction():
			store.get_payment_entry(payment_entry, for_update=True)
			state = _lock_state(store, payment_entry)
			if not state or state["stage"] not in (S.APPROVED, S.SUBMISSION_FAILED):
				return  # changed in between (e.g. an edit restarted verification): nothing to submit
			_attempt_submission(store, state, actor, store.now())
			state["version"] = state["version"] + 1
			store.save_state(state, False)
			_notify_submission(store, state, actor)
	except errors.TransactionAborted:
		# Deadlock / lock timeout inside submit(): MariaDB rolled the whole attempt back, nothing was posted.
		# Record the failure in a fresh transaction so it is visible and retryable (audit F-16). Never re-submit here.
		store.rollback()
		with store.transaction():
			store.get_payment_entry(payment_entry, for_update=True)
			state = _lock_state(store, payment_entry)
			if not state or state["stage"] not in (S.APPROVED, S.SUBMISSION_FAILED):
				return
			now = store.now()
			state["submission_attempts"] = (state.get("submission_attempts") or 0) + 1
			state["last_submission_attempt_on"] = now
			_mark_failed(store, state, actor, now, state["stage"], DB_CONFLICT_ERROR)
			state["version"] = state["version"] + 1
			store.save_state(state, False)
			_notify_submission(store, state, actor)


# ---------------------------------------------------------------- Payment Entry lifecycle hooks

def on_payment_entry_changed(store, actor, payment_entry, before: dict, after: dict | None = None):
	"""Called from Payment Entry on_update for drafts (Desk, REST, scripts). The PE row is already locked by the
	save (load_doc_before_save FOR UPDATE + UPDATE), so lock order stays PE -> workflow state. `after` defaults to
	the document re-read from the database, so both sides use the persisted representation."""
	state = _lock_state(store, payment_entry)
	if not state:
		return None
	if after is None:
		after = store.payment_document(payment_entry)
	fields = snap.changed_fields(before, after)
	if not fields:
		return None
	now = store.now()
	stage = state["stage"]
	pe = store.get_payment_entry(payment_entry)
	moved = _record_company_change(store, state, pe, actor, now)
	if stage in S.CLOSE_IF_INELIGIBLE and pe and not _in_scope(pe):
		_close_ineligible(store, state, pe, actor, now, cause="payment_no_longer_eligible", fields=fields)
		store.notify("closed", state, actor, users=[state.get("creator")])
		return "closed"
	if _is_completion(store, state, actor, before, after, fields, moved):
		# P20-W2: approval kept; the new snapshot becomes the approved baseline, so later out-of-band changes are still
		# caught by the backstop. The completing user is not added to the review's editors.
		store.insert_audit(_correction_event(state, actor, now, before, after, fields))
		state.update(snapshot_hash=store.payment_snapshot_hash(payment_entry), version=state["version"] + 1)
		store.save_state(state, False)
		store.notify("corrected", state, actor, users=[state.get("approver")])
		return "completed"
	if stage in S.RESET_ON_EDIT:
		_reset(store, state, actor, now, fields=fields, cause=None)
		store.notify("review_restarted", state, actor, role=ROLE_VERIFIER)
		return "reset"
	# Draft / Returned (expected corrections) and Rejected (closed): record the edit, no stage change.
	# Edits made while Returned belong to the NEXT review cycle: the editor is remembered (under the state lock)
	# so that they cannot approve the resubmitted payment.
	cycle = state["cycle"] + 1 if stage in (S.DRAFT, S.RETURNED) else state["cycle"]
	if stage in (S.DRAFT, S.RETURNED):
		_set_editors(state, _editors(state) | {actor})
	if stage in (S.DRAFT, S.RETURNED) or moved:
		state["version"] = state["version"] + 1
		store.save_state(state, False)
	store.insert_audit(_event(state, S.EV_PAYMENT_EDITED, actor, now, stage, stage, changed_fields=fields, cycle=cycle))
	return "recorded"


def _reset(store, state, actor, now, fields, cause, idempotency_key=None, request_hash=None):
	"""Invalidate the current review and restart at Pending Verification (history stays in the audit log).
	Callers record any company change first (_record_company_change)."""
	stage, previous_cycle = state["stage"], state["cycle"]
	invalidated = []
	if state.get("verification_status") == "Completed":
		invalidated.append("verification")
	if state.get("approval_status") == "Approved":
		invalidated.append("approval")
	cause = cause or ("payment_changed_after_approval" if "approval" in invalidated else "payment_changed_during_review")
	state["cycle"] = previous_cycle + 1
	for f in CYCLE_FIELDS:
		state[f] = None
	_set_editors(state, {actor} if fields is not None else set())
	state.update(stage=S.PENDING_VERIFICATION, verification_status="Pending", approval_status="Not Started",
		submission_status="Not Started", stage_entered_on=now, last_reset_on=now,
		snapshot_hash=store.payment_snapshot_hash(state["payment_entry"]), version=state["version"] + 1)
	if idempotency_key:
		state.update(last_idempotency_key=idempotency_key, last_request_hash=request_hash, last_actor=actor)
	store.save_state(state, False)
	meta = {"previous_cycle": previous_cycle, "detected_by_workflow": fields is None}
	first = _event(state, S.EV_PAYMENT_EDITED, actor, now, stage, stage, changed_fields=fields, metadata=meta)
	first.update(idempotency_key=idempotency_key, request_hash=request_hash)
	store.insert_audit(first)
	store.insert_audit(_event(state, S.EV_WORKFLOW_RESET, actor, now, stage, S.PENDING_VERIFICATION,
		metadata={"invalidated": invalidated, "previous_cycle": previous_cycle, "cause": cause}))


def on_payment_entry_submitted(store, actor, payment_entry):
	"""on_submit: the engine's own submission is recorded by the engine. Anything else is a submission
	outside the workflow (possible until the outgoing-payment restriction is activated) and is recorded."""
	if store.engine_submission_in_progress(payment_entry):
		return None
	state = _lock_state(store, payment_entry)
	if not state or state["stage"] == S.SUBMITTED:
		return None
	now = store.now()
	stage = state["stage"]
	state.update(stage=S.SUBMITTED, submission_status="Submitted", stage_entered_on=now, version=state["version"] + 1)
	store.save_state(state, False)
	store.insert_audit(_event(state, S.EV_SUBMITTED_OUTSIDE, actor, now, stage, S.SUBMITTED,
		metadata={"approved_in_workflow": stage in (S.APPROVED, S.SUBMISSION_FAILED)}))
	return "recorded"


def on_payment_entry_cancelled(store, actor, payment_entry):
	state = _lock_state(store, payment_entry)
	if not state or state["stage"] == S.CANCELLED:
		return None
	now = store.now()
	stage = state["stage"]
	state.update(stage=S.CANCELLED, submission_status="Cancelled", stage_entered_on=now, version=state["version"] + 1)
	store.save_state(state, False)
	store.insert_audit(_event(state, S.EV_CANCELLED, actor, now, stage, S.CANCELLED,
		metadata={"note": "Cancelling the accounting record does not reverse a bank transfer that has already settled."}))
	return "recorded"
