"""Whitelisted SaarthiERP payment workflow API (Phase 1).

Reads are GET, actions are POST (Frappe enforces the CSRF token for session-authenticated POSTs). Guests are
refused by @frappe.whitelist (allow_guest defaults to False). Every call re-checks role, company scope and
document permission on the server inside the engine.
Response: {"ok": true, ...} or {"ok": false, "error": {code, what, why, action, details}} with an HTTP status.
"""

import frappe

from saarthierp_payment_management.workflow import engine, errors
from saarthierp_payment_management.workflow import states as S
from saarthierp_payment_management.workflow.store import FrappeStore


def _run(fn, *args, **kwargs):
	try:
		return fn(*args, **kwargs)
	except errors.WorkflowError as exc:
		frappe.local.response["http_status_code"] = exc.http_status
		return {"ok": False, "error": exc.as_dict()}


def _key(idempotency_key):
	return idempotency_key or frappe.get_request_header("X-Idempotency-Key")


@frappe.whitelist(methods=["GET"])
def get_workflow(payment_entry):
	return _run(lambda: {"ok": True, "workflow": engine.get_workflow(FrappeStore(), frappe.session.user, payment_entry)})


@frappe.whitelist(methods=["GET"])
def get_audit_history(payment_entry, limit=50, start=0):
	"""Events visible under the event-time company rule (OWN-D-06). No total count is returned."""
	return _run(lambda: {"ok": True, "events": engine.audit_history(FrappeStore(), frappe.session.user, payment_entry,
		limit=limit, start=start)})


@frappe.whitelist(methods=["GET"])
def list_workflows(stage=None, limit=20, start=0, submission_status=None):
	def run():
		try:
			lim, st = int(limit), int(start)
		except (TypeError, ValueError):
			raise errors.InvalidInput("Paging values must be numbers.") from None
		return {"ok": True, "items": engine.list_workflows(FrappeStore(), frappe.session.user, stage, lim, st,
			submission_status=submission_status)}
	return _run(run)


# One automatic retry after a deadlock / lock-wait timeout (MariaDB rolled the transaction back, nothing from it was
# committed). Safe because the same idempotency key is reused: if an earlier part (e.g. the approval) had committed,
# the retry is a replay and never re-runs the submission. retry_submission is never retried automatically.
NO_AUTO_RETRY = (S.RETRY_SUBMISSION,)


def _busy():
	return errors.Busy(
		"The system is busy with a conflicting change to payments.",
		why="The database cancelled this request to keep data consistent. Nothing was changed by it.",
		action="Wait a moment and try again.",
	)


def _act(action, payment_entry, expected_version, idempotency_key, comment=None, reason=None, checkpoints=None):
	conflicts = (frappe.QueryDeadlockError, frappe.QueryTimeoutError, errors.TransactionAborted)
	attempts = 1 if action in NO_AUTO_RETRY else 2
	result = None
	for _attempt in range(attempts):
		try:
			result = _run(engine.act, FrappeStore(), frappe.session.user, action, payment_entry, expected_version,
				_key(idempotency_key), comment=comment, reason=reason, checkpoints=checkpoints)
			break
		except conflicts:
			frappe.db.rollback()
	if result is None:
		busy = _busy()
		frappe.local.response["http_status_code"] = busy.http_status
		result = {"ok": False, "error": busy.as_dict()}
	if isinstance(result, dict) and result.get("ok") is False and "http_status_code" not in frappe.local.response:
		frappe.local.response["http_status_code"] = 409  # e.g. PAYMENT_CHANGED: review restarted, action not done
	return result


@frappe.whitelist(methods=["POST"])
def submit_for_verification(payment_entry, expected_version=0, idempotency_key=None, checkpoints=None):
	return _act(S.SUBMIT_FOR_VERIFICATION, payment_entry, expected_version, idempotency_key, checkpoints=checkpoints)


@frappe.whitelist(methods=["POST"])
def verify(payment_entry, expected_version, idempotency_key=None, comment=None, checkpoints=None):
	return _act(S.VERIFY, payment_entry, expected_version, idempotency_key, comment=comment, checkpoints=checkpoints)


@frappe.whitelist(methods=["POST"])
def return_to_creator(payment_entry, expected_version, reason=None, idempotency_key=None):
	return _act(S.RETURN, payment_entry, expected_version, idempotency_key, reason=reason)


@frappe.whitelist(methods=["POST"])
def approve(payment_entry, expected_version, idempotency_key=None, comment=None, checkpoints=None):
	return _act(S.APPROVE, payment_entry, expected_version, idempotency_key, comment=comment, checkpoints=checkpoints)


@frappe.whitelist(methods=["POST"])
def reject(payment_entry, expected_version, reason=None, idempotency_key=None):
	return _act(S.REJECT, payment_entry, expected_version, idempotency_key, reason=reason)


@frappe.whitelist(methods=["POST"])
def retry_submission(payment_entry, expected_version, idempotency_key=None):
	return _act(S.RETRY_SUBMISSION, payment_entry, expected_version, idempotency_key)


@frappe.whitelist(methods=["POST"])
def update_checkpoints(payment_entry, expected_version, idempotency_key=None, checkpoints=None):
	return _act(S.UPDATE_CHECKPOINTS, payment_entry, expected_version, idempotency_key, checkpoints=checkpoints)
