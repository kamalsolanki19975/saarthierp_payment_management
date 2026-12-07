"""SaarthiERP application page: /saarthierp and every /saarthierp/<path> (website_route_rules in hooks.py).

Serves a standalone single-page application shell. No Desk, no website chrome. The page carries no data: the
application reads everything through the permission-checked API in saas_api.py after the session is verified.
"""

import json

import frappe

from saarthierp_payment_management import __version__, access

# 0.2.0-rc.3: strict policy for this page only (Desk and other Frappe pages are unaffected). Everything the page loads
# is same-origin: bundled script and style, the theme bootstrap file, Inter served by Frappe, attachments under /files
# and /private/files, and API calls. No inline script or style is allowed (no 'unsafe-inline', no 'unsafe-eval');
# the CSRF token is delivered in a meta tag, and components set styles through the CSS object model.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
	"connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")

no_cache = 1
sitemap = 0


def get_context(context):
	req_path = getattr(getattr(frappe, "request", None), "path", "") or ""
	if req_path == "/saarthierp" or req_path.startswith("/saarthierp/"):
		suffix = req_path[len("/saarthierp"):]
		frappe.local.flags.redirect_location = "/payment-management" + suffix
		raise frappe.Redirect
	context.no_cache = 1
	context.no_breadcrumbs = 1
	user = frappe.session.user
	is_guest = user == "Guest"
	descriptor = None if is_guest else access.current_access()
	theme = None
	if not is_guest:
		theme = frappe.defaults.get_user_default("saarthierp_theme")
		# Security fix (0.2.0-rc.2, found by the real-browser run): Frappe enforces CSRF only once the session holds a
		# token, and only the Desk generated one. A user who signed in here and never opened the Desk had no token, so
		# CSRF checks were skipped. Generate it exactly as frappe/www/desk.py does; Frappe injects it into the page.
		context.csrf_token = frappe.sessions.get_csrf_token()
	context.boot_json = json.dumps({
		"is_guest": is_guest,
		"has_access": bool(descriptor),
		"theme": theme if theme in ("light", "dark", "system") else "system",
	})
	context.csrf_token = context.get("csrf_token") or ""
	context.app_version = __version__
	frappe.local.response_headers.set("Content-Security-Policy", CSP)
	context.title = "SaarthiERP"
	return context
