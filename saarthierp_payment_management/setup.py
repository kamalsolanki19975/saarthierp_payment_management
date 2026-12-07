"""Idempotent installation helpers. Run only through the reviewed patch at deployment, never in Phase 1."""

import frappe

from saarthierp_payment_management.constants import ALL_ROLES


def ensure_roles():
	"""Create the SaarthiERP roles as standard Role records if missing, and ensure desk_access=1. Assigns them to nobody."""
	created = []
	for role in ALL_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
			created.append(role)
		elif not frappe.db.get_value("Role", role, "desk_access"):
			doc = frappe.get_doc("Role", role)
			doc.desk_access = 1
			doc.save(ignore_permissions=True)
	return created
