"""Hooks of the standalone SaarthiERP Payment Management app.

Every SaarthiERP registration of the Phase 1-1.4.2 reference implementation is reproduced here under this app's own
namespace, unchanged in behaviour, plus the Phase 1.6 portal entry points. No other custom app is referenced.
"""

from . import __version__ as app_version  # noqa: F401  (read by bench / Frappe)

app_name = "saarthierp_payment_management"
app_title = "SaarthiERP Payment Management"
app_publisher = "SaarthiERP by Xoloteq Labs"  # confirmed by the product owner (Phase 1.7.1); see NOTICE.txt
app_description = (
	"Creator -> Verifier -> Approver workflow, append-only audit trail and portal for ERPNext supplier Payment Entries"
)
app_email = ""  # no support contact authorised; intentionally empty
app_license = "Proprietary"

# The Payment Entry DocType and the accounting lifecycle belong to ERPNext.
required_apps = ["frappe/erpnext"]

# Independent SaarthiERP application: /payment-management and every /payment-management/<path> render
# www/saarthierp.html (a standalone single-page shell; the client router handles the sub-path, so direct URLs
# and refresh work). Legacy /saarthierp paths redirect to /payment-management.
website_route_rules = [
	{"from_route": "/payment-management", "to_route": "saarthierp"},
	{"from_route": "/payment-management/<path:app_path>", "to_route": "saarthierp"},
	{"from_route": "/saarthierp/<path:app_path>", "to_route": "saarthierp"},
]

# After a normal /login, users admitted to the SaarthiERP application (including Administrator) land on
# /payment-management; everyone else keeps Frappe's normal landing. The website hook is consulted only when no
# Role.home_page / Portal Settings home applies; on_session_creation also sets the landing for login responses.
get_website_user_home_page = "saarthierp_payment_management.landing.home_page_for"
on_session_creation = ["saarthierp_payment_management.landing.on_session_creation"]

add_to_apps_screen = [
	{
		"name": "saarthierp_payment_management",
		"logo": "/assets/saarthierp_payment_management/images/payment_management_64.png",
		"title": "Payment Management",
		"route": "/payment-management",
		"has_permission": "saarthierp_payment_management.access.has_app_permission",
	}
]

# Desk home "Payment Management" button. A content-hashed bundle (built by bench build) so browsers never keep a
# stale copy behind nginx's one-year /assets cache. The button is drawn only when extend_bootinfo marked the user.
app_include_js = ["saarthierp_payment_management_home.bundle.js"]
extend_bootinfo = ["saarthierp_payment_management.boot.extend_bootinfo"]

# Installation lifecycle.
before_install = "saarthierp_payment_management.install.before_install"  # adopts existing DocTypes (idempotent)
after_install = "saarthierp_payment_management.install.after_install"  # creates the four roles (idempotent)
before_uninstall = "saarthierp_payment_management.install.before_uninstall"  # refuses to drop audit history
after_migrate = ["saarthierp_payment_management.install.after_migrate"]  # re-checks override precedence

doc_events = {
	# Workflow reset on edits, lifecycle recording. Records workflow metadata only; never changes the Payment Entry.
	"Payment Entry": {
		# 0.2.0-rc.4 (D-1): outgoing supplier payments may be submitted only by SaarthiERP's own posting after a valid
		# approval (every submission path runs this hook; cancellation and other payment types are untouched).
		"before_submit": "saarthierp_payment_management.submission_guard.payment_entry_before_submit",
		"on_update": "saarthierp_payment_management.doc_hooks.payment_entry_on_update",
		"on_submit": "saarthierp_payment_management.doc_hooks.payment_entry_on_submit",
		"on_cancel": "saarthierp_payment_management.doc_hooks.payment_entry_on_cancel",
		# Phase 1.4: a Payment Entry with SaarthiERP records is not deletable; runs before Frappe's link check.
		"on_trash": "saarthierp_payment_management.deletion_guard.payment_entry_on_trash",
	},
	# Role authority (owner decisions D-01/D-02): only an active Platform Super Admin may grant or remove SaarthiERP
	# roles; the last active Super Admin cannot be removed, disabled or deleted. before_validate always runs, even when
	# flags.ignore_validate is set (frappe document.py); validate runs again after Role Profile roles are applied.
	"User": {
		"before_validate": "saarthierp_payment_management.doc_hooks.user_validate",
		"validate": "saarthierp_payment_management.doc_hooks.user_validate",
		"on_trash": "saarthierp_payment_management.doc_hooks.user_on_trash",
	},
	# SaarthiERP role definitions cannot be disabled, deleted or renamed; Role Profiles that carry SaarthiERP roles
	# need Super Admin authority.
	"Role": {
		"before_validate": "saarthierp_payment_management.doc_hooks.role_before_validate",
		"on_trash": "saarthierp_payment_management.doc_hooks.role_on_trash",
		"before_rename": "saarthierp_payment_management.doc_hooks.role_before_rename",
	},
	"Role Profile": {
		"before_validate": "saarthierp_payment_management.doc_hooks.role_profile_validate",
		"validate": "saarthierp_payment_management.doc_hooks.role_profile_validate",
	},
}

# Company isolation of the two workflow DocTypes on standard Frappe paths (list, report, export, REST, single-document
# reads), using standard Company User Permissions, fail-closed.
permission_query_conditions = {
	"SaarthiERP Payment Workflow State": "saarthierp_payment_management.permissions.state_query_conditions",
	"SaarthiERP Payment Workflow Audit Log": "saarthierp_payment_management.permissions.audit_query_conditions",
}
has_permission = {
	"SaarthiERP Payment Workflow State": "saarthierp_payment_management.permissions.has_permission",
	"SaarthiERP Payment Workflow Audit Log": "saarthierp_payment_management.permissions.has_permission",
}

# Phase 1.3 / 1.4: narrow overrides of eight standard whitelisted methods. Each wrapper changes behaviour only for the
# two SaarthiERP DocTypes and protected Payment Entries, and otherwise delegates to Frappe's original function with
# the same arguments. They apply at the RPC entry points only (no monkeypatching). See docs/OVERRIDES.md.
# Must stay identical to frappe_overrides.OVERRIDES (asserted by tests).
override_whitelisted_methods = {
	"frappe.desk.form.linked_with.get": "saarthierp_payment_management.frappe_overrides.linked_with_get",
	"frappe.desk.notifications.get_open_count": "saarthierp_payment_management.frappe_overrides.get_open_count",
	"frappe.desk.doctype.dashboard_chart.dashboard_chart.get": "saarthierp_payment_management.frappe_overrides.dashboard_chart_get",
	"frappe.desk.search.search_link": "saarthierp_payment_management.frappe_overrides.search_link",
	"frappe.desk.search.search_widget": "saarthierp_payment_management.frappe_overrides.search_widget",
	"frappe.client.validate_link_and_fetch": "saarthierp_payment_management.frappe_overrides.validate_link_and_fetch",
	"frappe.desk.form.linked_with.get_linked_docs_to_delete": "saarthierp_payment_management.frappe_overrides.get_linked_docs_to_delete",
	"frappe.desk.form.linked_with.delete_all_linked_docs": "saarthierp_payment_management.frappe_overrides.delete_all_linked_docs",
}
