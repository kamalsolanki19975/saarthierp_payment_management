"""Who may open the SaarthiERP Payment Management portal, and which views they get (Phase 1.6).

This decides ENTRY to the portal only. It never grants access to a payment record: every record read and every action
still goes through the workflow engine, which re-checks role, live Payment Entry company (Company User Permissions),
standard document permission and the Creator-own-records rule on the server (workflow/engine.py).

Rules (fail-closed):
- Guest never enters. Administrator and enabled System Users holding at least one of the four SaarthiERP roles enter
  (frappe.get_roles("Administrator") includes every role). No other role (System Manager, Accounts Manager, the generic
  Verify roles) admits anyone without a SaarthiERP role.
- A Platform Super Admin enters and gets the role-administration view only. That role carries no payment access:
  payment views are offered only for the three payment roles, and the engine refuses payment reads without them.
"""

import frappe

from saarthierp_payment_management.constants import (
	GOVERNED_ROLES,
	GUEST,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_PLATFORM_SUPER_ADMIN,
	ROLE_VERIFIER,
)

PORTAL_ROUTE = "/desk/payment-management"  # legacy Desk page (kept as a fallback)
APP_ROUTE = "/payment-management"  # independent SaarthiERP application (www/saarthierp.html)
PAGE_NAME = "payment-management"
DESK_HOME = "/desk"
PORTAL_ROLES = frozenset(GOVERNED_ROLES)
PAYMENT_ROLES = frozenset({ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER})

# view id -> (label, roles that unlock it). Order = navigation order.
VIEWS = (
	("dashboard", "Dashboard", PAYMENT_ROLES),
	("create", "Payment Creation", frozenset({ROLE_CREATOR})),
	("verification", "Verification", frozenset({ROLE_VERIFIER})),
	("approval", "Approval", frozenset({ROLE_APPROVER})),
	("rejected", "Rejected Payments", PAYMENT_ROLES),
	("history", "Payment History", PAYMENT_ROLES),
	("roles", "Role Administration", frozenset({ROLE_PLATFORM_SUPER_ADMIN})),
)
VIEW_IDS = tuple(v[0] for v in VIEWS)


# ---------------------------------------------------------------- pure rules

def portal_access(user, user_type, enabled, roles):
	"""Pure. The access descriptor for this user, or None when the portal must be refused."""
	if not user or user == GUEST:
		return None
	if user_type != "System User" or not enabled:
		return None
	held = set(roles or ()) & PORTAL_ROLES
	if not held:
		return None
	views = [{"id": vid, "label": label} for vid, label, needs in VIEWS if held & needs]
	return {
		"roles": sorted(held),
		"views": views,
		"payment_access": bool(held & PAYMENT_ROLES),
		"super_admin": ROLE_PLATFORM_SUPER_ADMIN in held,
	}


def view_allowed(access, view) -> bool:
	return bool(access) and view in {v["id"] for v in access["views"]}


# ---------------------------------------------------------------- frappe wrappers

def current_access(user=None):
	user = user or frappe.session.user
	if not user or user == GUEST:
		return None
	row = frappe.db.get_value("User", user, ["user_type", "enabled"], as_dict=True)
	if not row:
		return None
	return portal_access(user, row.user_type, row.enabled, frappe.get_roles(user))


class PortalAccessDenied(frappe.PermissionError):
	pass


DENIED_MESSAGE = (
	"You do not have access to SaarthiERP Payment Management. "
	"Ask your SaarthiERP Platform Super Admin for a payment role if you need it."
)


def require_access(view=None):
	"""Raise the generic access-denied error (HTTP 403) unless the session user may open the portal (and `view`)."""
	access = current_access()
	if access is None or (view is not None and not view_allowed(access, view)):
		frappe.throw(frappe._(DENIED_MESSAGE), PortalAccessDenied, title=frappe._("Access denied"))
	return access


def has_app_permission() -> bool:
	"""`add_to_apps_screen` has_permission hook. Presentation only; the page and APIs enforce on their own."""
	try:
		return current_access() is not None
	except Exception:
		return False
