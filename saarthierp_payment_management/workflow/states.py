"""State model of the SaarthiERP supplier payment workflow. Pure module.

The workflow state lives on "SaarthiERP Payment Workflow State" (one record per Payment Entry). The Payment
Entry `docstatus` is changed only by ERPNext's own submit() / cancel().
"""

DRAFT = "Draft"  # computed for a PE with no workflow record; also the initial value of a new record
PENDING_VERIFICATION = "Pending Verification"
VERIFICATION_COMPLETED = "Verification Completed"  # recorded, then routed to approval in the same transaction
RETURNED = "Returned by Verifier"
PENDING_APPROVAL = "Pending Approval"
APPROVED = "Approved"  # approval recorded; accounting submission not (yet) done
REJECTED = "Rejected by Approver"  # final for this Payment Entry
SUBMISSION_FAILED = "Accounting Submission Failed"
SUBMITTED = "Submitted"  # PE docstatus 1
CANCELLED = "Cancelled"  # PE docstatus 2, through the standard ERPNext lifecycle
# Phase 2.2 (owner decision P20-W1): the payment stopped being an outgoing supplier payment while under review. The
# workflow is closed (history kept; the Payment Entry itself is untouched). Only a valid new submission by the original
# creator, once the payment is eligible again, re-enters the workflow.
CLOSED_INELIGIBLE = "Closed - Not Eligible"

ALL_STATES = (
	DRAFT, PENDING_VERIFICATION, VERIFICATION_COMPLETED, RETURNED, PENDING_APPROVAL, APPROVED,
	REJECTED, SUBMISSION_FAILED, SUBMITTED, CANCELLED, CLOSED_INELIGIBLE,
)
FINAL_STATES = (REJECTED, SUBMITTED, CANCELLED)
# States in which a payment that becomes ineligible is closed (P20-W1): every stage under review.
CLOSE_IF_INELIGIBLE = (PENDING_VERIFICATION, RETURNED, PENDING_APPROVAL, APPROVED, SUBMISSION_FAILED)
# A change to the Payment Entry in these states invalidates the review and restarts verification.
RESET_ON_EDIT = (PENDING_VERIFICATION, PENDING_APPROVAL, APPROVED, SUBMISSION_FAILED)

# Stage statuses kept next to the stage so that "who did what" survives later transitions.
VERIFICATION_STATUSES = ("Not Started", "Pending", "Completed", "Returned", "Invalidated")
APPROVAL_STATUSES = ("Not Started", "Pending", "Approved", "Rejected", "Revoked")
# "Pending": approval committed, accounting submission requested/in progress or interrupted (M-04).
SUBMISSION_STATUSES = ("Not Started", "Blocked - Financial Writes Disabled", "Pending", "Failed", "Submitted", "Cancelled")

# User actions.
SUBMIT_FOR_VERIFICATION = "submit_for_verification"
VERIFY = "verify"
RETURN = "return"
APPROVE = "approve"
REJECT = "reject"
RETRY_SUBMISSION = "retry_submission"
UPDATE_CHECKPOINTS = "update_checkpoints"
USER_ACTIONS = (SUBMIT_FOR_VERIFICATION, VERIFY, RETURN, APPROVE, REJECT, RETRY_SUBMISSION, UPDATE_CHECKPOINTS)

# Audit event types (user actions above plus system events).
EV_ROUTED_TO_APPROVAL = "routed_to_approval"
EV_SUBMISSION_BLOCKED = "submission_blocked"
EV_SUBMISSION_FAILED = "submission_failed"
EV_SUBMISSION_SUCCEEDED = "submission_succeeded"
EV_PAYMENT_EDITED = "payment_edited"
EV_WORKFLOW_RESET = "workflow_reset"
EV_SUBMITTED_OUTSIDE = "submitted_outside_workflow"
EV_CANCELLED = "cancelled"
EV_COMPANY_CHANGED = "company_changed"  # Phase 1.3: explicit A -> B transition record
EV_WORKFLOW_CLOSED = "workflow_closed"  # Phase 2.2, P20-W1: payment no longer eligible
EV_SUBMISSION_CORRECTED = "submission_correction"  # Phase 2.2, P20-W2: completion-only change, approval kept
EV_CHECKPOINT_BACKFILL = "checkpoint_backfill"  # Existing pending workflows defaulted by one-time migration
EV_ADMIN_CHECKPOINT_UPDATE = "admin_checkpoint_update"
EVENT_TYPES = (
	SUBMIT_FOR_VERIFICATION, VERIFY, EV_ROUTED_TO_APPROVAL, RETURN, APPROVE, REJECT,
	RETRY_SUBMISSION, EV_SUBMISSION_BLOCKED, EV_SUBMISSION_FAILED, EV_SUBMISSION_SUCCEEDED,
	EV_PAYMENT_EDITED, EV_WORKFLOW_RESET, EV_SUBMITTED_OUTSIDE, EV_CANCELLED, EV_COMPANY_CHANGED,
	EV_WORKFLOW_CLOSED, EV_SUBMISSION_CORRECTED, EV_CHECKPOINT_BACKFILL, EV_ADMIN_CHECKPOINT_UPDATE,
)

# action -> (allowed from-states, role key, reason required)
TRANSITIONS = {
	SUBMIT_FOR_VERIFICATION: ((DRAFT, RETURNED, CLOSED_INELIGIBLE), "creator", False),
	VERIFY: ((PENDING_VERIFICATION,), "verifier", False),
	RETURN: ((PENDING_VERIFICATION,), "verifier", True),
	APPROVE: ((PENDING_APPROVAL,), "approver", False),
	REJECT: ((PENDING_APPROVAL,), "approver", True),
	RETRY_SUBMISSION: ((APPROVED, SUBMISSION_FAILED), "approver", False),
	UPDATE_CHECKPOINTS: ((PENDING_VERIFICATION, PENDING_APPROVAL), "administrator", False),
}

VERIFIER_ACTIONS = (VERIFY, RETURN)
APPROVER_ACTIONS = (APPROVE, REJECT)
