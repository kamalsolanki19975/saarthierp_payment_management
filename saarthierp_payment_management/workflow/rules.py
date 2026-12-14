"""Pure business rules (no frappe, no I/O). Every rule is re-checked by the engine under the row lock."""

import hashlib
import json
import re

from saarthierp_payment_management.workflow import errors

MAX_TEXT = 1000
_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def in_workflow_scope(payment_type, party_type) -> bool:
	"""Only outgoing supplier payments go through the SaarthiERP workflow (blueprint §16 scope)."""
	return payment_type == "Pay" and party_type == "Supplier"


def clean_reason(reason) -> str:
	text = (reason or "").strip() if isinstance(reason, str) or reason is None else None
	if text is None:
		raise errors.InvalidInput("The reason is not valid text.", action="Enter the reason as plain text.")
	if not text:
		raise errors.InvalidInput(
			"A reason is required.",
			why="Returns and rejections must explain the decision to the Creator.",
			action="Enter the reason and try again.",
			code="REASON_REQUIRED",
		)
	if len(text) > MAX_TEXT:
		raise errors.InvalidInput(f"The reason is longer than {MAX_TEXT} characters.", action="Shorten it.")
	return text


def clean_comment(comment) -> str | None:
	if comment is None:
		return None
	if not isinstance(comment, str):
		raise errors.InvalidInput("The comment is not valid text.", action="Enter the comment as plain text.")
	text = comment.strip()
	if len(text) > MAX_TEXT:
		raise errors.InvalidInput(f"The comment is longer than {MAX_TEXT} characters.", action="Shorten it.")
	return text or None


def check_idempotency_key(key) -> str:
	if not isinstance(key, str) or not _KEY_RE.match(key):
		raise errors.InvalidInput(
			"A valid idempotency key is required for this action.",
			why="It protects against duplicate clicks and repeated requests.",
			action="Send a unique key of 16-64 letters, digits, '-' or '_' (for example a UUID).",
			code="IDEMPOTENCY_KEY_REQUIRED",
		)
	return key


def check_expected_version(value) -> int:
	if isinstance(value, bool):
		value = None
	try:
		version = int(value)
	except (TypeError, ValueError):
		version = -1
	if version < 0:
		raise errors.InvalidInput(
			"The workflow version is missing.",
			why="Actions are only accepted against the version the user reviewed.",
			action="Reload the payment and try again.",
			code="VERSION_REQUIRED",
		)
	return version


def request_hash(action, payment_entry, expected_version, comment, reason, extra=None) -> str:
	parts = [action, payment_entry, expected_version, comment or "", reason or ""]
	if extra is not None:
		parts.append(extra)
	payload = json.dumps(parts, sort_keys=True)
	return hashlib.sha256(payload.encode()).hexdigest()


# Phase 2.2 (owner decision P20-W2). Fields that may be COMPLETED after a failed accounting submission without
# revoking the approval: only fields that were blank (so no approved value exists) and whose content identifies how the
# already approved payment is executed rather than what was approved.
#   reference_no / reference_date: ERPNext requires both for bank payments at submission
#   (erpnext/accounts/doctype/payment_entry/payment_entry.py validate_transaction_reference); while blank they carry
#   no approved information.
# Deliberately NOT included: amounts, party, beneficiary bank account, paid from / to accounts, references, deductions,
# currency, dates other than reference_date, mode of payment, and every custom or site-specific field. Their
# classification is uncertain, so any change restarts verification (fail closed). Extending this list is an owner
# decision.
COMPLETION_ONLY_FIELDS = ("reference_no", "reference_date")


def is_blank(value) -> bool:
	return value is None or (isinstance(value, str) and not value.strip())


def completion_only_change(changed_fields, before, after, classified_missing) -> bool:
	"""Pure. True only if EVERY changed field is allow-listed, was blank before, is filled now, and was classified as
	missing by the failed submission (`classified_missing`). `before` / `after` are normalised documents."""
	changed = list(changed_fields or ())
	if not changed:
		return False
	for field in changed:
		if field not in COMPLETION_ONLY_FIELDS or field not in (classified_missing or ()):
			return False
		if not is_blank((before or {}).get(field)) or is_blank((after or {}).get(field)):
			return False
	return True


def approver_conflicts(actor, creator, cycle_participants) -> list[str]:
	"""Reasons why `actor` may not approve or reject. Empty list = allowed.

	Approver must differ from the Creator and from the Verifier (blueprint §5). Conservative extension
	(open decision OD-4): anyone who submitted or edited the payment in the current cycle counts as a creator.
	`cycle_participants` maps a participation kind ("submitted", "verified", "edited") to a set of users.
	"""
	reasons = []
	if actor == creator:
		reasons.append("you created this payment")
	if actor in cycle_participants.get("submitted", ()):
		reasons.append("you submitted it for verification")
	if actor in cycle_participants.get("verified", ()):
		reasons.append("you verified it")
	if actor in cycle_participants.get("edited", ()):
		reasons.append("you changed it during the current review")
	return reasons


def require_separation(actor, creator, cycle_participants):
	reasons = approver_conflicts(actor, creator, cycle_participants)
	if reasons:
		raise errors.SeparationOfDuties(
			"You cannot approve or reject this payment.",
			why="The approver must be a different person: " + "; ".join(reasons) + ".",
			action="Another eligible approver must take this decision.",
			details={"conflicts": reasons},
		)
