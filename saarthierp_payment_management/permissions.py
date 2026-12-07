"""Application-level read policy for the two SaarthiERP DocTypes (Phase 1.3: OWN-D-05, OWN-D-06).

One policy, enforced on every standard Frappe read path (paths and source locations in PHASE1-3-ACCESS-CONTROL-MATRIX.md):

- single-record loads: `enforce_read()` is called from both controllers' `load_from_db`, which runs inside
  `frappe.get_doc` BEFORE any permission check, so it applies even where Frappe short-circuits Administrator
  (frappe/permissions.py:108). Covers Desk form, REST v1/v2 GET, frappe.client.get, MCP get_document, print views,
  and frappe.has_permission(doctype, doc=<name>);
- list paths: `permission_query_conditions` hooks (Desk list, Report Builder, Export, Data Export, REST list,
  frappe.client.get_value / get_count, link search). The qb engine applies them with no Administrator bypass
  (database/query.py:1660-1712);
- `has_permission` hooks: documents already in memory (doc.check_permission / has_permission(doc=<object>)).

Rules (fail-closed):
- Guest is always denied. Administrator is allowed (and sees all Companies unless explicitly scoped by Company User
  Permissions, and holds all SaarthiERP roles via Frappe).
- Workflow State: the LIVE Payment Entry company (never the stored copy) must be one of the user's Company User
  Permissions, the user must have standard read permission on that Payment Entry, and a user whose only SaarthiERP
  role is Creator may read only payments they created.
- Audit Log: the EVENT's own company (event-time attribution, OWN-D-06) must be one of the user's Company User
  Permissions; a Creator-only user may read only events of payments they created. Current Payment Entry access is
  neither required nor granted, so historical access never exposes the current payment.
- A forbidden record and a missing record raise the same nameless DoesNotExistError.
"""

import frappe
from frappe import _

from saarthierp_payment_management.constants import (
	AUDIT_DOCTYPE,
	GUEST,
	PAYMENT_ENTRY,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_VERIFIER,
	STATE_DOCTYPE,
)
from saarthierp_payment_management.workflow.store import FrappeStore, writer_active

PROTECTED_DOCTYPES = (STATE_DOCTYPE, AUDIT_DOCTYPE)
REVIEW_ROLES = {ROLE_VERIFIER, ROLE_APPROVER}


# ---------------------------------------------------------------- pure helpers

def is_creator_only(roles) -> bool:
	"""True when the user's only SaarthiERP payment role is Creator (own-record restriction applies)."""
	roles = set(roles or ())
	return ROLE_CREATOR in roles and not (roles & REVIEW_ROLES)


def _string_values(values) -> list[str]:
	"""Phase 2.0 (P20-S1/S2 hardening): only non-empty strings may reach SQL text; anything else is dropped."""
	return sorted(v for v in (values or ()) if isinstance(v, str) and v)


def company_condition(doctype, companies, escape) -> str:
	"""Pure: SQL condition restricting `doctype` rows by their stored company; '1=0' when empty (fail-closed).
	Used for the Audit Log, whose stored company IS the event-time company."""
	companies = _string_values(companies)
	if not companies:
		return "1=0"
	values = ", ".join(escape(c) for c in companies)
	return f"`tab{doctype}`.`company` in ({values})"


def live_company_condition(companies, escape, match=None) -> str:
	"""Pure: restrict Workflow State rows by the LIVE Payment Entry company (subquery), not the stored copy, and
	(Phase 2.0, P20-S3) by `match`: Payment Entry's own row-level permission conditions for the user, as produced by
	Frappe (frappe.desk.reportview.build_match_conditions), so a list never shows workflow rows of Payment Entries the
	user cannot read."""
	companies = _string_values(companies)
	if not companies:
		return "1=0"
	values = ", ".join(escape(c) for c in companies)
	# Frappe's permission_query_conditions contract is a SQL string (every Frappe/ERPNext hook returns one, and the
	# legacy query engine still concatenates them). Table names are module constants; every value passes through
	# frappe.db.escape; `match` is SQL produced by Frappe's own permission engine. See PHASE2-0 SQL review (P20-S1).
	extra = f" and ({match})" if match else ""
	return (f"`tab{STATE_DOCTYPE}`.`payment_entry` in (select `name` from `tab{PAYMENT_ENTRY}` "  # noqa: S608
		f"where `company` in ({values}){extra})")


def payment_entry_match_condition(user) -> str | None:
	"""Payment Entry row-level permission conditions for `user` as SQL text ("" when unrestricted), or None when they
	cannot be determined (caller fails closed). Frappe 16.56: desk/reportview.py build_match_conditions."""
	try:
		from frappe.desk.reportview import build_match_conditions

		return build_match_conditions(PAYMENT_ENTRY, user=user, as_condition=True) or ""
	except Exception:
		return None


def creator_condition(doctype, user, escape) -> str:
	if not isinstance(user, str) or not user:
		return "1=0"
	if doctype == STATE_DOCTYPE:
		return f"`tab{STATE_DOCTYPE}`.`creator` = {escape(user)}"
	return (f"`tab{AUDIT_DOCTYPE}`.`workflow_state` in (select `name` from `tab{STATE_DOCTYPE}` "  # noqa: S608
		f"where `creator` = {escape(user)})")


# ---------------------------------------------------------------- policy (Frappe-facing)

def _companies(user, doctype):
	return FrappeStore().user_companies(user, doctype=doctype)


def can_read(doc, user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == GUEST:
		return False
	doctype = doc.doctype
	roles = set(frappe.get_roles(user))
	if doctype == STATE_DOCTYPE:
		pe_name = doc.get("payment_entry")
		pe = frappe.db.get_value(PAYMENT_ENTRY, pe_name, ["company", "owner"], as_dict=True) if pe_name else None
		if not pe or not pe.company:
			return False
		if pe.company not in _companies(user, STATE_DOCTYPE):
			return False
		if not frappe.has_permission(PAYMENT_ENTRY, "read", doc=pe_name, user=user):
			return False
		if is_creator_only(roles) and pe.owner != user:
			return False
		return True
	if doctype == AUDIT_DOCTYPE:
		company = doc.get("company")
		if not company or company not in _companies(user, AUDIT_DOCTYPE):
			return False
		if is_creator_only(roles):
			creator = frappe.db.get_value(STATE_DOCTYPE, doc.get("workflow_state"), "creator")
			return creator == user
		return True
	return False


def raise_not_found(doctype):
	"""Same nameless error for forbidden and missing records (no existence oracle, no record identifiers)."""
	frappe.throw(_("{0} not found").format(_(doctype)), frappe.DoesNotExistError(doctype=doctype))


def _system_context() -> bool:
	"""Engine writes (writer flag) and framework maintenance (migrate/install/patch) only. Background jobs and the
	bench console are NOT exempt: they run as a user and get the same policy."""
	flags = frappe.flags
	return bool(writer_active() or flags.in_migrate or flags.in_install or flags.in_patch or flags.in_uninstall)


def enforce_read(doc):
	"""Called from the controllers' load_from_db (after the row is loaded)."""
	if _system_context():
		return
	if not can_read(doc):
		raise_not_found(doc.doctype)


# ---------------------------------------------------------------- hooks registered in hooks.py

def query_conditions(user=None, doctype=None):
	doctype = doctype or STATE_DOCTYPE
	user = user or frappe.session.user
	if not user or user == GUEST:
		return "1=0"
	escape = frappe.db.escape
	companies = _companies(user, doctype)
	if doctype == STATE_DOCTYPE:
		if not frappe.has_permission(PAYMENT_ENTRY, "read", user=user):
			return "1=0"
		match = payment_entry_match_condition(user)
		if match is None:
			return "1=0"
		cond = live_company_condition(companies, escape, match)
	else:
		cond = company_condition(doctype, companies, escape)
	if cond != "1=0" and is_creator_only(frappe.get_roles(user)):
		cond = f"{cond} and {creator_condition(doctype, user, escape)}"
	return cond


def state_query_conditions(user=None, doctype=None):
	return query_conditions(user, STATE_DOCTYPE)


def audit_query_conditions(user=None, doctype=None):
	return query_conditions(user, AUDIT_DOCTYPE)


def has_permission(doc, ptype=None, user=None, debug=False):
	"""Deny unless the policy allows."""
	return can_read(doc, user)
