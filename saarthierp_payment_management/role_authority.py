"""SaarthiERP role authority: Super Admin bootstrap (D-01) and the locked read used by the role guard (D-02).

NOT whitelisted, NOT referenced from hooks as an endpoint. The bootstrap can only be run by someone with shell
access to the bench, e.g.:

	bench --site <site> execute saarthierp_payment_management.role_authority.bootstrap_platform_super_admin \
		--kwargs "{'user': 'named.person@example.com'}"

It refuses inside HTTP requests and cannot be reached from Server Scripts (the sandbox only offers whitelisted
methods through frappe.call and cannot import modules). It is inert once any Super Admin exists.
NOT EXECUTED on any site in Phase 1.2.
"""

import frappe

from saarthierp_payment_management.constants import ROLE_PLATFORM_SUPER_ADMIN, STANDARD_USERS

BOOTSTRAP_FLAG = "saarthierp_super_admin_bootstrap_target"


def super_admin_holders(lock=False) -> list[str]:
	"""All users holding the Super Admin role (enabled or not). With lock=True the Role record is locked first
	(serialisation point for every Super Admin change; the row always exists after the roles patch) and the
	holder rows are read with a locking read, so concurrent removals cannot both pass the last-admin check
	under REPEATABLE READ."""
	if lock:
		frappe.db.get_value("Role", ROLE_PLATFORM_SUPER_ADMIN, "name", for_update=True)
	rows = frappe.db.get_values("Has Role", {"role": ROLE_PLATFORM_SUPER_ADMIN, "parenttype": "User"}, "parent",
		for_update=lock)
	return sorted({r[0] for r in rows or []})


def active_super_admins(exclude=None) -> set[str]:
	"""Enabled Super Admin holders other than `exclude`, read under lock."""
	active = set()
	for user in super_admin_holders(lock=True):
		if user == exclude or user in STANDARD_USERS:
			continue
		if frappe.db.get_value("User", user, "enabled"):
			active.add(user)
	return active


def _refuse(reason, user=None):
	result = {"ok": False, "user": user, "reason": reason}
	# Recorded in Error Log so that refused attempts leave a trace (bench execute commits after a normal return).
	frappe.log_error(title="SaarthiERP Platform Super Admin bootstrap refused",
		message=f"target={user!r}; reason={reason}")
	print(f"REFUSED: {reason}")
	return result


def bootstrap_platform_super_admin(user=None):
	"""One-time appointment of the first SaarthiERP Platform Super Admin. Grants exactly that one role."""
	if getattr(frappe.local, "request", None) is not None:
		# Never reachable over HTTP (not whitelisted); this is defence in depth.
		raise frappe.PermissionError("The SaarthiERP Super Admin bootstrap can only run from the bench command line.")
	if not isinstance(user, str) or not user.strip():
		return _refuse("an explicit target user is required (--kwargs \"{'user': '<user id>'}\")", user)
	user = user.strip()
	if not frappe.db.exists("Role", ROLE_PLATFORM_SUPER_ADMIN):
		return _refuse("the SaarthiERP Platform Super Admin role does not exist yet (install the roles patch first)", user)
	if user in STANDARD_USERS:
		return _refuse(f"{user} can never be a SaarthiERP Platform Super Admin", user)
	holders = super_admin_holders(lock=True)
	if holders:
		return _refuse(f"a Platform Super Admin already exists ({len(holders)} holder(s)); the bootstrap is single-use", user)
	target = frappe.db.get_value("User", user, ["name", "enabled", "user_type"], as_dict=True)
	if not target:
		return _refuse("the target user does not exist", user)
	if not target.enabled:
		return _refuse("the target user is disabled", user)
	if target.user_type != "System User":
		return _refuse("the target must be a System User", user)

	doc = frappe.get_doc("User", user)
	previous = frappe.flags.get(BOOTSTRAP_FLAG)
	frappe.flags[BOOTSTRAP_FLAG] = user
	try:
		doc.add_roles(ROLE_PLATFORM_SUPER_ADMIN)  # User.save -> validate -> role guard (bootstrap branch); Permission Log
	finally:
		frappe.flags[BOOTSTRAP_FLAG] = previous
	print(f"OK: {user} is now the SaarthiERP Platform Super Admin. No other role was granted.")
	return {"ok": True, "user": user, "granted": [ROLE_PLATFORM_SUPER_ADMIN]}
