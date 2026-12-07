"""doc_events handlers (registered in saarthierp_payment_management/hooks.py). Thin: all decisions are in pure modules."""

import frappe

from saarthierp_payment_management import role_authority, role_guard
from saarthierp_payment_management.constants import GOVERNED_ROLES
from saarthierp_payment_management.workflow import engine, errors, rules
from saarthierp_payment_management.workflow.store import FrappeStore


def _deny(exc):
	frappe.throw(f"{exc.what} {exc.why} {exc.action}".strip(), frappe.PermissionError)


# ---------------------------------------------------------------- Payment Entry

def payment_entry_on_update(doc, method=None):
	# Frappe runs on_update for Save AND for Submit (Document.run_post_save_methods): only drafts are edits.
	if doc.docstatus != 0:
		return
	before = doc.get_doc_before_save()  # loaded by Frappe from the DB with FOR UPDATE (document.py:1702)
	if before is None:
		return  # new document: no workflow record can exist yet
	if not (rules.in_workflow_scope(doc.payment_type, doc.party_type)
		or rules.in_workflow_scope(before.payment_type, before.party_type)):
		return  # receipts, customer payments, transfers: never in the workflow
	# `after` is re-read from the database by the store (same transaction), so both sides of the comparison use the
	# persisted representation (audit F-09a).
	engine.on_payment_entry_changed(FrappeStore(), frappe.session.user, doc.name, before.as_dict(), None)


def payment_entry_on_submit(doc, method=None):
	engine.on_payment_entry_submitted(FrappeStore(), frappe.session.user, doc.name)


def payment_entry_on_cancel(doc, method=None):
	engine.on_payment_entry_cancelled(FrappeStore(), frappe.session.user, doc.name)


# ---------------------------------------------------------------- User (role authority, D-01 / D-02)

def _roles(doc):
	return {r.role for r in (doc.get("roles") or [])} if doc is not None else set()


def user_validate(doc, method=None):
	before = doc.get_doc_before_save()
	before_roles, after_roles = _roles(before), _roles(doc)
	before_enabled = bool(before.get("enabled")) if before is not None else False
	after_enabled = bool(doc.get("enabled"))
	changes = role_guard.governed_changes(before_roles, after_roles)
	sa = role_guard.SA
	loses_sa = sa in before_roles and before_enabled and not (sa in after_roles and after_enabled)
	if not changes and not loses_sa:
		return  # nothing governed: no lock taken, ordinary user saves are unaffected
	# The Super Admin lock (Role row + locking read of its holders) is only needed when Super Admin authority is
	# granted or lost; payment-role changes only need the actor's authority.
	others = role_authority.active_super_admins(exclude=doc.name) if (loses_sa or sa in changes) else set()
	try:
		role_guard.check_user_change(frappe.session.user, frappe.get_roles(), doc.name, before_roles, after_roles,
			before_enabled, after_enabled, others, bootstrap_target=frappe.flags.get(role_authority.BOOTSTRAP_FLAG))
	except errors.NotPermitted as exc:
		_deny(exc)


def user_on_trash(doc, method=None):
	roles = _roles(doc)
	if not roles & set(GOVERNED_ROLES):
		return
	others = role_authority.active_super_admins(exclude=doc.name) if role_guard.SA in roles else set()
	try:
		role_guard.check_user_deletion(frappe.session.user, frappe.get_roles(), doc.name, roles,
			bool(doc.get("enabled")), others)
	except errors.NotPermitted as exc:
		_deny(exc)


# ---------------------------------------------------------------- Role / Role Profile (M-07)

def _holders(role):
	return frappe.db.count("Has Role", {"role": role, "parenttype": "User"})


def role_before_validate(doc, method=None):
	# before_validate: runs BEFORE Role.validate, whose disable_role() deletes every assignment (role.py:45-49).
	if doc.name not in GOVERNED_ROLES or not doc.get("disabled"):
		return
	before = doc.get_doc_before_save() if hasattr(doc, "get_doc_before_save") else None
	if before is not None and before.get("disabled"):
		return
	try:
		role_guard.check_role_definition_change(doc.name, disabling=True, holders=_holders(doc.name))
	except errors.NotPermitted as exc:
		_deny(exc)


def role_on_trash(doc, method=None):
	try:
		role_guard.check_role_definition_change(doc.name, deleting=True, holders=_holders(doc.name))
	except errors.NotPermitted as exc:
		_deny(exc)


def role_before_rename(doc, method=None, *args, **kwargs):
	try:
		role_guard.check_role_definition_change(doc.name, renaming=True, holders=_holders(doc.name))
	except errors.NotPermitted as exc:
		_deny(exc)


def role_profile_validate(doc, method=None):
	before = doc.get_doc_before_save()
	try:
		role_guard.check_role_profile_change(frappe.session.user, frappe.get_roles(), _roles(before), _roles(doc))
	except errors.NotPermitted as exc:
		_deny(exc)
