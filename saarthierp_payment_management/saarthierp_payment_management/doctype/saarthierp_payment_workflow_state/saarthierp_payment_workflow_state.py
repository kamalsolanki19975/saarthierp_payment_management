# SaarthiERP Payment Management. Proprietary software of SaarthiERP by Xoloteq Labs; see NOTICE.txt.

import frappe
from frappe import _
from frappe.model.document import Document

from saarthierp_payment_management.workflow.store import writer_active
from saarthierp_payment_management import permissions as saarthierp_access


class SaarthiERPPaymentWorkflowState(Document):
	"""Workflow metadata for one Payment Entry (name = Payment Entry name). Holds no financial values.

	Written only by the SaarthiERP workflow engine (FrappeStore). Desk, REST, Data Import and insert()/save() calls
	(including from Server Scripts) cannot create or change it: no role has create/write permission, and validate()
	refuses any write that does not come from the engine, including writes by Administrator. Controller-level only:
	frappe.db.set_value / doc.db_set / delete_doc(ignore_on_trash=True), which Server Scripts can call, bypass it.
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

	def validate(self):
		if not writer_active():
			frappe.throw(
				_("SaarthiERP workflow records can only be changed by the SaarthiERP payment workflow."),
				frappe.PermissionError,
			)
		if self.version is not None and self.version < 0:
			frappe.throw(_("Invalid workflow version."))

	def on_trash(self):
		frappe.throw(_("SaarthiERP workflow records cannot be deleted."), frappe.PermissionError)
