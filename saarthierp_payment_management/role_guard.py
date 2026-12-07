"""Who may grant or remove SaarthiERP roles. Pure module (no frappe import).

Owner decisions (Phase 1.2):
- D-01: the first Platform Super Admin is appointed only by the one-time CLI bootstrap (role_authority.py).
- D-02: afterwards, Administrator or any existing, active Platform Super Admin may grant or remove any SaarthiERP
  role, including appointing or removing another Platform Super Admin. The last active named Platform Super Admin
  can never be removed, disabled or deleted.

Roles stay standard Role records assigned through the standard User form; this module only decides whether a
given change is allowed. The Frappe-facing callers (doc_hooks.py) supply the facts: actor, actor roles, the target's
roles before/after, enabled before/after, and the *other* active Super Admins read under a lock.
"""

from saarthierp_payment_management.constants import (
	ADMINISTRATOR,
	GOVERNED_ROLES,
	GUEST,
	ROLE_PLATFORM_SUPER_ADMIN,
	STANDARD_USERS,
)
from saarthierp_payment_management.workflow import errors

SA = ROLE_PLATFORM_SUPER_ADMIN


def governed_changes(before_roles, after_roles) -> set:
	before, after = set(before_roles or ()), set(after_roles or ())
	return (before ^ after) & set(GOVERNED_ROLES)


def _require_authority(actor, actor_roles, what):
	if not actor or actor == GUEST:
		raise errors.NotPermitted(
			f"{actor or 'Guest'} cannot change SaarthiERP roles.",
			why="Only Administrator or an active SaarthiERP Platform Super Admin may " + what + ".",
			action="Sign in as Administrator or ask a SaarthiERP Platform Super Admin to make this change.",
			code="ROLE_AUTHORITY_REQUIRED",
		)
	if actor == ADMINISTRATOR:
		return
	if SA not in set(actor_roles or ()):
		raise errors.NotPermitted(
			"You cannot change SaarthiERP roles.",
			why="Only Administrator or an active SaarthiERP Platform Super Admin may " + what + ".",
			action="Ask Administrator or a SaarthiERP Platform Super Admin to make this change.",
			code="ROLE_AUTHORITY_REQUIRED",
		)


def _last_super_admin():
	return errors.NotPermitted(
		"This would leave no active SaarthiERP Platform Super Admin.",
		why="At least one active Platform Super Admin must always remain, otherwise nobody can administer SaarthiERP roles.",
		action="Appoint another Platform Super Admin first, then retry.",
		code="LAST_SUPER_ADMIN",
	)


def check_user_change(actor, actor_roles, target, before_roles, after_roles, before_enabled, after_enabled,
	other_active_super_admins, bootstrap_target=None):
	"""Validate a User save. Returns the set of governed role changes (empty = nothing governed changed).

	`other_active_super_admins`: enabled holders of the Super Admin role other than `target`, read under a lock.
	`bootstrap_target`: set only by the CLI bootstrap for its single, specific grant.
	"""
	changes = governed_changes(before_roles, after_roles)
	had_sa_active = SA in set(before_roles or ()) and bool(before_enabled)
	has_sa_active = SA in set(after_roles or ()) and bool(after_enabled)
	loses_sa_authority = had_sa_active and not has_sa_active  # role removed OR user disabled
	if not changes and not loses_sa_authority:
		return set()

	if SA in set(after_roles or ()) - set(before_roles or ()) and target in STANDARD_USERS:
		raise errors.NotPermitted(
			f"{target} can never be a SaarthiERP Platform Super Admin.",
			why="Built-in Frappe accounts are excluded from SaarthiERP role authority.",
			action="Appoint a named, enabled System User instead.",
			code="INVALID_SUPER_ADMIN_TARGET",
		)

	if bootstrap_target is not None:
		if (bootstrap_target == target and changes == {SA} and SA in set(after_roles or ())
			and not other_active_super_admins and bool(after_enabled)):
			return changes
		raise errors.NotPermitted("The Super Admin bootstrap may only grant the Super Admin role to its one target.",
			code="BOOTSTRAP_SCOPE")

	_require_authority(actor, actor_roles, "grant, remove or disable SaarthiERP role holders")
	if loses_sa_authority and not other_active_super_admins:
		raise _last_super_admin()
	return changes


def check_user_deletion(actor, actor_roles, target, target_roles, target_enabled, other_active_super_admins):
	"""Deleting a user removes their role assignments: governed holders need Super Admin authority."""
	held = set(target_roles or ()) & set(GOVERNED_ROLES)
	if not held:
		return set()
	_require_authority(actor, actor_roles, "delete users who hold SaarthiERP roles")
	if SA in held and target_enabled and not other_active_super_admins:
		raise _last_super_admin()
	return held


def check_role_definition_change(role, disabling=False, deleting=False, renaming=False, holders=0):
	"""SaarthiERP Role records are required definitions: never disabled, deleted or renamed through the
	application (Frappe's Role.disable_role would silently delete every assignment, audit F-12 / M-07)."""
	if role not in GOVERNED_ROLES or not (disabling or deleting or renaming):
		return
	verb = "disabled" if disabling else ("deleted" if deleting else "renamed")
	raise errors.NotPermitted(
		f"The SaarthiERP role '{role}' cannot be {verb}.",
		why=(f"It is a required platform role currently held by {holders} user(s); "
			"Frappe would remove it from all of them without any per-user record."),
		action="To change who holds it, a Platform Super Admin edits the individual users instead.",
		code="PROTECTED_ROLE",
	)


def check_role_profile_change(actor, actor_roles, before_roles, after_roles):
	"""Role Profiles push roles to users in a background job (run as the editor). Refuse governed changes up
	front instead of failing later inside the job."""
	changes = governed_changes(before_roles, after_roles)
	if changes:
		_require_authority(actor, actor_roles, "change Role Profiles that contain SaarthiERP roles")
	return changes
