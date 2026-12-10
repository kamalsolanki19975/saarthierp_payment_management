"""Post-login landing page for SaarthiERP users (Frappe hook `get_website_user_home_page`).

Frappe resolves a signed-in user's home page in this order (frappe/website/utils.py get_home_page): Role.home_page,
Portal Settings, then this hook, then Website Settings, then the Desk. This hook sends users whom the SaarthiERP application admits (enabled System User with a SaarthiERP role), including
Administrator, to /payment-management after a normal /login. Everyone else keeps Frappe's normal landing. The Desk
stays reachable for admitted users at /desk (the application's profile menu links to it). Never raises.
"""

import frappe

from saarthierp_payment_management import access

APP_HOME = "payment-management"
APP_PATH = "/payment-management"


def home_page_for(user=None):
	try:
		if not user:
			return None
		return APP_HOME if access.current_access(user) else None
	except Exception:
		frappe.log_error(title="SaarthiERP Payment Management: landing page resolution failed")
		return None


def on_session_creation(login_manager=None):
	"""Login request only (Frappe hook `on_session_creation`, run before the login response is built). Frappe's
	get_home_page() returns frappe.local.flags.home_page unchanged, so the login response carries the absolute
	/payment-management path. Only for admitted users; never raises."""
	try:
		user = getattr(login_manager, "user", None)
		if home_page_for(user):
			frappe.local.flags.home_page = APP_PATH
	except Exception:
		frappe.log_error(title="SaarthiERP Payment Management: login landing failed")
