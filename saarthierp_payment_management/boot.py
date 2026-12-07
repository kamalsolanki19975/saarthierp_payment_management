"""`extend_bootinfo` hook: marks users who may see the Desk home "Payment Management" button.

The key is present only when access.current_access() admits the user, the same rule the portal page and every portal
API enforce on the server. Hiding or showing the button is presentation only. Nothing here reads payment data.
"""

import frappe

from saarthierp_payment_management import access

BOOT_KEY = "saarthierp_payment_management"


def entry_for(descriptor):
	if not descriptor:
		return None
	return {"route": access.APP_ROUTE, "page": access.PAGE_NAME, "label": "SaarthiERP Payments"}


def extend_bootinfo(bootinfo):
	"""Never raises, so Desk always boots."""
	try:
		entry = entry_for(access.current_access())
		if entry:
			bootinfo[BOOT_KEY] = entry
	except Exception:
		frappe.log_error(title="SaarthiERP Payment Management: boot entry failed")
		frappe.clear_last_message()
