"""Payment Entry deletion guard (Phase 1.4, owner decision P13-OD-1 Option A).

A Payment Entry with ANY SaarthiERP workflow-state or audit-log record is not deletable through the application.
The refusal is raised from the Payment Entry `on_trash` doc_event, which Frappe 16.56.0 runs BEFORE its
linked-document check (frappe/model/delete_doc.py: on_trash l.176, check_if_doc_is_linked l.182-183), so Frappe's
LinkExistsError, which would name the linked SaarthiERP record, is never built. It applies to Administrator too
(no permission short-circuit is involved) and with `force=True` (which skips only the link check).

The refusal is one generic business message, identical whether a workflow record, audit events, or both exist; it
names no DocType, record or count. Audit relationships are not touched: nothing is deleted, detached or renamed.

Determination uses locking reads (SELECT ... FOR UPDATE) after Frappe has locked the Payment Entry row
(delete_doc.py:160), so a record committed by a concurrent workflow action cannot be missed through a stale
REPEATABLE READ snapshot. Any error while determining fails closed (refusal).

Not covered (stated boundary): `frappe.delete_doc(..., ignore_on_trash=True)` from server-side Python or Server
Scripts, the bench console, and direct database access.
"""

import frappe
from frappe import _

from saarthierp_payment_management.constants import AUDIT_DOCTYPE, PAYMENT_ENTRY, STATE_DOCTYPE

GENERIC_TITLE = "Deletion not allowed"
GENERIC_MESSAGE = (
	"This Payment Entry cannot be deleted because it is part of a controlled payment process and must be retained. "
	"Correct or cancel it through the authorised process, or contact your finance administrator."
)


class ProtectedDeletionError(frappe.ValidationError):
	"""ValidationError subclass: Frappe's linked-docs processing treats it as a blocker (DEFERRABLE_ERRORS), rolls
	back to its savepoint and surfaces this generic message."""


def is_protected_payment_entry(name) -> bool:
	"""True if any SaarthiERP workflow-state or audit-log record references this Payment Entry.
	Fails closed: any error while determining returns True."""
	if not isinstance(name, str) or not name:
		return True
	try:
		if frappe.db.get_value(STATE_DOCTYPE, {"payment_entry": name}, "name", for_update=True):
			return True
		if frappe.db.get_value(AUDIT_DOCTYPE, {"payment_entry": name}, "name", for_update=True):
			return True
		return False
	except Exception:
		return True


def refuse():
	frappe.throw(_(GENERIC_MESSAGE), ProtectedDeletionError, title=_(GENERIC_TITLE))


def payment_entry_on_trash(doc, method=None):
	"""doc_events["Payment Entry"]["on_trash"]: runs after Frappe's permission check (so users without delete
	permission still get the standard permission error) and before the linked-document check."""
	if doc.doctype == PAYMENT_ENTRY and is_protected_payment_entry(doc.name):
		refuse()
