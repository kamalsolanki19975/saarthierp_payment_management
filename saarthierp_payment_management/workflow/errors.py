"""Workflow error model. Pure module.

Every error explains what failed, why, and what to do (blueprint §8). `http_status` is used by the API
layer; `details` never contains secrets or financial amounts.
"""


class WorkflowError(Exception):
	code = "WORKFLOW_ERROR"
	http_status = 417

	def __init__(self, what, why="", action="", details=None, code=None):
		super().__init__(what)
		self.what = what
		self.why = why
		self.action = action
		self.details = details or {}
		if code:
			self.code = code

	def as_dict(self):
		return {"code": self.code, "what": self.what, "why": self.why, "action": self.action, "details": self.details}


class NotFound(WorkflowError):
	"""Missing OR outside the caller's scope. Deliberately indistinguishable (no existence oracle)."""

	code = "NOT_FOUND"
	http_status = 404


class NotPermitted(WorkflowError):
	code = "NOT_PERMITTED"
	http_status = 403


class InvalidTransition(WorkflowError):
	code = "INVALID_TRANSITION"
	http_status = 409


class AlreadyActed(WorkflowError):
	"""Another eligible user completed this stage first (first action wins)."""

	code = "ALREADY_ACTED"
	http_status = 409


class VersionConflict(WorkflowError):
	code = "VERSION_CONFLICT"
	http_status = 409


class IdempotencyConflict(WorkflowError):
	code = "IDEMPOTENCY_CONFLICT"
	http_status = 409


class SeparationOfDuties(WorkflowError):
	code = "SEPARATION_OF_DUTIES"
	http_status = 403


class InvalidInput(WorkflowError):
	code = "INVALID_INPUT"
	http_status = 400


class NotInScope(WorkflowError):
	"""The Payment Entry is not an outgoing supplier payment draft, so the workflow does not apply."""

	code = "NOT_IN_WORKFLOW_SCOPE"
	http_status = 409


class FinancialWritesDisabled(WorkflowError):
	code = "FINANCIAL_WRITES_DISABLED"
	http_status = 409


class Busy(WorkflowError):
	"""The database cancelled the request because of a conflicting concurrent change (deadlock / lock timeout)."""

	code = "DATABASE_BUSY"
	http_status = 503


class TransactionAborted(Exception):
	"""Raised by a store when the database rolled the whole transaction back (deadlock) during a submission
	attempt, so the savepoint no longer exists. Nothing from the attempt was committed (internal)."""


class DuplicateKey(Exception):
	"""Raised by a store when the idempotency key's unique index rejects an insert (internal)."""


class SubmissionFailed(Exception):
	"""Raised by a store when the standard Payment Entry submission fails. `error` is the user-facing model:
	{code, title, what, why, action, fields: [{fieldname, label}]}."""

	def __init__(self, error):
		super().__init__(error.get("what") if isinstance(error, dict) else str(error))
		self.error = error if isinstance(error, dict) else {"code": "SUBMISSION_FAILED", "what": str(error)}
