"""D-1 (0.2.0-rc.4): server-side control at the Payment Entry submission boundary.

Frappe runs the `before_submit` document hook for every submission path:
- Desk Submit (frappe.desk.form.save.savedocs);
- REST (frappe.client.submit, PUT /api/resource with docstatus 1);
- RPC (run_doc_method);
- background jobs, scripts and the console.

It runs before anything is written to the database or the ledgers.

**Rule.** An outgoing supplier payment (`payment_type` Pay, `party_type` Supplier, the SaarthiERP workflow scope) may
be submitted ONLY by SaarthiERP's own posting step after approval, and only while financial writes are enabled. Even
then, the approval is re-validated here from the authoritative server-side records (never client input). Every other
Payment Entry type (supplier refunds, customer receipts, internal transfers, employee payments) is untouched, and so
is cancellation.

**Failure handling.** Missing, stale, ambiguous or inconsistent approval state fails closed. A refused attempt is
written to the structured application log (the failed request's own transaction rolls back, so a database audit row
would be lost); no request payload, password or token is logged.
"""

import json

import frappe

from saarthierp_payment_management import config
from saarthierp_payment_management.constants import PAYMENT_ENTRY
from saarthierp_payment_management.workflow import rules
from saarthierp_payment_management.workflow import snapshot as snap
from saarthierp_payment_management.workflow import states as S

LOGGER = "saarthierp_payment_management"
APPROVED_STAGES = (S.APPROVED, S.SUBMISSION_FAILED)

MESSAGES = {
	"not_through_saarthierp": (
		"Outgoing supplier payments cannot be submitted directly. Submit the payment for verification in SaarthiERP; "
		"after approval, SaarthiERP posts it to accounts."),
	"financial_writes_disabled": "Posting supplier payments to accounts is not enabled on this site.",
	"no_workflow": "This supplier payment has not been verified and approved in SaarthiERP.",
	"workflow_mismatch": "This supplier payment's SaarthiERP approval could not be confirmed.",
	"company_mismatch": "This supplier payment's company no longer matches its SaarthiERP approval. It must be reviewed again.",
	"not_approved": "This supplier payment is not approved in SaarthiERP. It must complete verification and approval first.",
	"separation_of_duties": "This supplier payment's SaarthiERP approval is not valid. It must be approved again.",
	"changed_since_approval": "This supplier payment changed after it was approved. It must be verified and approved again in SaarthiERP.",
	"no_approval_record": "This supplier payment's SaarthiERP approval could not be confirmed.",
}


def evaluate(pe, state, approval_events, engine_context, writes_enabled, db_snapshot):
	"""Pure decision. Returns (allowed, code).

	pe: {name, payment_type, party_type, company}; state: the workflow record (or None);
	approval_events: audit events of type "approve" for this payment; db_snapshot: snapshot hash of the stored
	(pre-submit) Payment Entry. Order matters: the first failing check is reported."""
	if not rules.in_workflow_scope(pe.get("payment_type"), pe.get("party_type")):
		return True, "out_of_scope"
	if not engine_context:
		return False, "not_through_saarthierp"
	if not writes_enabled:
		return False, "financial_writes_disabled"
	if not state:
		return False, "no_workflow"
	if state.get("payment_entry") != pe.get("name"):
		return False, "workflow_mismatch"
	if not pe.get("company") or state.get("company") != pe.get("company"):
		return False, "company_mismatch"
	if state.get("stage") not in APPROVED_STAGES or state.get("approval_status") != "Approved":
		return False, "not_approved"
	approver = state.get("approver")
	if not approver or approver in (state.get("creator"), state.get("verifier")):
		return False, "separation_of_duties"
	if not state.get("snapshot_hash") or not db_snapshot or db_snapshot != state.get("snapshot_hash"):
		return False, "changed_since_approval"
	cycle = state.get("cycle")
	if not any(e.get("event_type") == S.APPROVE and e.get("actor") == approver and e.get("cycle") == cycle
			for e in approval_events or ()):
		return False, "no_approval_record"
	return True, "approved"


def assess(doc, engine_context=None, writes_enabled=None):
	"""Evaluate `doc` against the authoritative records. The workflow row is read with a locking read (the engine's
	own posting already holds it), so a concurrent change cannot slip between this check and the submission; outside it the
	attempt is refused anyway.
	`engine_context` / `writes_enabled` default to the real request values; tests may evaluate the gate for an
	approved payment WITHOUT submitting it."""
	from saarthierp_payment_management.workflow.store import FrappeStore

	pe = {"name": doc.name, "payment_type": doc.get("payment_type"), "party_type": doc.get("party_type"),
		"company": doc.get("company")}
	if not rules.in_workflow_scope(pe["payment_type"], pe["party_type"]):
		return True, "out_of_scope", None
	store = FrappeStore()
	if engine_context is None:
		engine_context = store.engine_submission_in_progress(doc.name)
	if writes_enabled is None:
		writes_enabled = config.financial_writes_enabled(frappe.conf)
	# Locking read only inside SaarthiERP's own posting (the row exists and is already held by that transaction); a
	# plain read otherwise, so a refused direct attempt on a payment without a workflow record takes no gap lock.
	state = store.get_state(doc.name, for_update=bool(engine_context)) if doc.name else None
	events, snapshot = [], None
	if state and engine_context and writes_enabled:
		events = [e for e in store.list_audit(doc.name, cycle=state.get("cycle")) if e.get("event_type") == S.APPROVE]
		# HRMS's EmployeePaymentEntry.validate refreshes reference child fields with db_set while submitting,
		# before this before_submit hook runs. Validate the locked pre-save version against the approval snapshot;
		# this still detects real edits made after approval without treating ERPNext's refresh as a user edit.
		get_before_save = getattr(doc, "get_doc_before_save", None)
		before_save = get_before_save() if callable(get_before_save) else None
		snapshot = snap.snapshot_hash(before_save.as_dict()) if before_save else store.payment_snapshot_hash(doc.name)
	ok, code = evaluate(pe, state, events, engine_context, writes_enabled, snapshot)
	return ok, code, state


def _source():
	request = getattr(frappe.local, "request", None)
	if request is not None:
		return "http " + (getattr(request, "path", "") or "")[:120]
	if getattr(frappe.local, "job", None) is not None or frappe.flags.get("in_job"):
		return "background job"
	return "server-side code (script, console or scheduler)"


def _log_refusal(doc, code, state):
	try:
		# error level: Frappe's application loggers drop anything below ERROR by default (found on the real site).
		frappe.logger(LOGGER, allow_site=True).error(json.dumps({
			"event": "payment_submission_refused", "code": code, "payment_entry": doc.name,
			"company": doc.get("company"), "user": frappe.session.user if frappe.session else None,
			"source": _source(), "workflow_stage": (state or {}).get("stage"), "at": str(frappe.utils.now_datetime()),
		}, sort_keys=True, default=str))
	except Exception:  # nosec B110 - logging must never change the refusal
		pass


def payment_entry_before_submit(doc, method=None):
	"""doc_events hook (hooks.py). Raises a ValidationError for any refused in-scope submission."""
	ok, code, state = assess(doc)
	if ok:
		return
	_log_refusal(doc, code, state)
	frappe.throw(frappe._(MESSAGES.get(code, MESSAGES["not_approved"])), frappe.ValidationError,
		title=frappe._("Supplier payment requires SaarthiERP approval"))


__all__ = ["MESSAGES", "PAYMENT_ENTRY", "assess", "evaluate", "payment_entry_before_submit"]
