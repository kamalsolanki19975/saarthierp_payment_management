# SaarthiERP Payment Management. Proprietary software of SaarthiERP by Xoloteq Labs; see NOTICE.txt.

import frappe
from frappe import _
from frappe.model.document import Document

from saarthierp_payment_management.workflow.store import writer_active
from saarthierp_payment_management import permissions as saarthierp_access


class SaarthiERPPaymentWorkflowAuditLog(Document):
	"""Append-only audit event of the SaarthiERP payment workflow.

	Application-level guarantees: inserted only by the workflow engine; never updated; never deleted
	through controllers (Desk, REST, frappe.client, Data Import, Administrator, insert()/save() from Server Scripts).
	NOT immutable: direct SQL, `frappe.db.set_value`, `doc.db_set`, `delete_doc(..., ignore_on_trash=True)` (all
	callable from Server Scripts while server_script_enabled=1) or a database administrator can alter or remove
	events. See PHASE1-2-SERVER-SCRIPT-IMPACT.md.
	"""

	def load_from_db(self):
		"""Application-level read guard (Phase 1.3, OWN-D-05/06). Runs inside frappe.get_doc before any permission
		check, so Administrator is covered too. Forbidden and missing records raise the same nameless error."""
		try:
			super().load_from_db()
		except frappe.DoesNotExistError:
			frappe.clear_last_message()  # drop Frappe's message, which contains the record name
			saarthierp_access.raise_not_found(self.doctype)
		saarthierp_access.enforce_read(self)
		return self

	def before_insert(self):
		if not writer_active():
			frappe.throw(
				_("SaarthiERP audit events can only be recorded by the SaarthiERP payment workflow."),
				frappe.PermissionError,
			)

	def validate(self):
		if not self.is_new():
			frappe.throw(_("SaarthiERP audit events cannot be changed."), frappe.PermissionError)

	def on_trash(self):
		frappe.throw(_("SaarthiERP audit events cannot be deleted."), frappe.PermissionError)
