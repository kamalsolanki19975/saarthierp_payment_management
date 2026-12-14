"""Whitelisted read API of the SaarthiERP Payment Management portal (Desk page /desk/payment-management).

Every function:
1. enforces portal entry on the server (access.require_access: Administrator or signed-in enabled System User with
   a SaarthiERP role, never Guest), and the view-specific role;
2. obtains every payment record through the workflow engine, which re-checks the payment role, the LIVE Payment
   Entry company against the user's Company User Permissions, standard Payment Entry read permission and the
   Creator-own-records rule (engine._authorize_view / list_workflows). Missing and out-of-scope look identical;
3. reads Payment Entry / Supplier fields only through permission-checked Frappe calls (doc.check_permission,
   apply_fieldlevel_read_permissions, frappe.get_list), so standard and field-level permissions still apply.

There are no totals or counts of records the user cannot see; lists return pages with a `has_more` flag only.
Workflow ACTIONS are not here: the page calls the existing POST endpoints in api.py (CSRF-protected, idempotent).
Nothing in this module writes.
"""

from urllib.parse import quote

import frappe

from saarthierp_payment_management import access, config
from saarthierp_payment_management.constants import (
	ADMINISTRATOR,
	GOVERNED_ROLES,
	GUEST,
	PAYMENT_ENTRY,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_PLATFORM_SUPER_ADMIN,
	ROLE_VERIFIER,
	STANDARD_USERS,
)
from saarthierp_payment_management.workflow import engine, errors, rules
from saarthierp_payment_management.workflow import states as S
from saarthierp_payment_management.workflow.store import FrappeStore

PAGE_MAX = 50
DASHBOARD_ITEMS = 5


def _list_fields():
	fields = list(LIST_FIELDS)
	meta = frappe.get_meta(PAYMENT_ENTRY)
	get_field = getattr(meta, "get_field", None)
	if callable(get_field) and get_field("favouring_name"):
		fields.append("favouring_name")
	return fields
LIST_FIELDS = ("name", "party", "party_name", "paid_amount", "paid_from_account_currency", "posting_date",
	"company", "docstatus", "mode_of_payment")
DETAIL_FIELDS = ("name", "docstatus", "payment_type", "company", "posting_date", "party_type", "party", "party_name",
	"paid_from", "paid_to", "paid_amount", "received_amount", "paid_from_account_currency",
	"paid_to_account_currency", "mode_of_payment", "reference_no", "reference_date", "remarks",
	"total_allocated_amount", "unallocated_amount", "difference_amount", "owner", "creation", "modified",
	"favouring_name")
REFERENCE_FIELDS = ("reference_doctype", "reference_name", "due_date", "total_amount", "outstanding_amount",
	"allocated_amount")
DEDUCTION_FIELDS = ("account", "cost_center", "amount", "description")
SUPPLIER_FIELDS = ("name", "supplier_name", "supplier_group", "supplier_type", "country")

# view -> workflow stage filter (None = every stage the user may see)
VIEW_STAGES = {
	"verification": S.PENDING_VERIFICATION,
	"approval": S.PENDING_APPROVAL,
	"rejected": S.REJECTED,
	"history": None,
}


# ---------------------------------------------------------------- helpers

def _fail(exc):
	frappe.local.response["http_status_code"] = exc.http_status
	return {"ok": False, "error": exc.as_dict()}


def _denied():
	return _fail(errors.NotPermitted(access.DENIED_MESSAGE, code="ACCESS_DENIED"))


def _entry(view=None):
	"""(access descriptor, None) or (None, error response)."""
	descriptor = access.current_access()
	if descriptor is None or (view is not None and not access.view_allowed(descriptor, view)):
		return None, _denied()
	return descriptor, None


def _paging(start, limit, default=20):
	try:
		start, limit = int(start or 0), int(limit or default)
	except (TypeError, ValueError):
		raise errors.InvalidInput("Paging values must be numbers.") from None
	return max(0, start), max(1, min(limit, PAGE_MAX))


def _headers(names):
	"""Payment Entry list fields for `names`, through the permission-scoped list API."""
	if not names:
		return {}
	rows = frappe.get_list(PAYMENT_ENTRY, filters={"name": ["in", list(names)]}, fields=_list_fields(),
		limit_page_length=len(names))
	return {r["name"]: dict(r) for r in rows}


def _with_headers(items):
	heads = _headers([i["payment_entry"] for i in items])
	out = []
	for item in items:
		head = heads.get(item["payment_entry"])
		if head is None:  # read permission changed between the engine check and this read: drop, never guess
			continue
		out.append({**item, "payment": head})
	return out


def _workflow_page(user, stage, start, limit):
	"""One page from engine.list_workflows plus a has_more flag (fetches limit + 1; no totals)."""
	rows = engine.list_workflows(FrappeStore(), user, stage, limit + 1, start)
	return _with_headers(rows[:limit]), len(rows) > limit


# ---------------------------------------------------------------- endpoints

@frappe.whitelist(methods=["GET"])
def get_portal_context():
	"""Entry check for the page. Contains no payment data."""
	descriptor, err = _entry()
	if err:
		return err
	user = frappe.session.user
	return {
		"ok": True,
		"user": user,
		"full_name": frappe.utils.get_fullname(user),
		"roles": descriptor["roles"],
		"views": descriptor["views"],
		"payment_access": descriptor["payment_access"],
		"super_admin": descriptor["super_admin"],
		"financial_writes_enabled": config.financial_writes_enabled(frappe.conf),
		"home_route": access.DESK_HOME,
		"new_payment_route": "/desk/payment-entry/new",
	}


@frappe.whitelist(methods=["GET"])
def get_dashboard():
	"""The first few items of each queue this user works on (no totals)."""
	descriptor, err = _entry("dashboard")
	if err:
		return err
	user = frappe.session.user
	sections = []
	plan = []
	held = set(descriptor["roles"])
	if ROLE_VERIFIER in held:
		plan.append(("verification", "Waiting for verification", S.PENDING_VERIFICATION))
	if ROLE_APPROVER in held:
		plan.append(("approval", "Waiting for approval", S.PENDING_APPROVAL))
	if ROLE_CREATOR in held:
		plan.append(("returned", "Returned to you for correction", S.RETURNED))
	plan.append(("recent", "Recently updated", None))
	try:
		for key, title, stage in plan:
			items, more = _workflow_page(user, stage, 0, DASHBOARD_ITEMS)
			if key == "returned":  # a Creator who also reviews sees every returned payment; show only their own here
				items = [i for i in items if i.get("creator") == user]
			sections.append({"key": key, "title": title, "items": items, "has_more": more})
	except errors.WorkflowError as exc:
		return _fail(exc)
	return {"ok": True, "sections": sections}


@frappe.whitelist(methods=["GET"])
def list_payments(view, start=0, limit=20, stage=None):
	"""A page of workflow records for one portal view. `stage` narrows the history view only."""
	if view not in VIEW_STAGES:
		return _fail(errors.InvalidInput("Unknown view."))
	_descriptor, err = _entry(view)
	if err:
		return err
	try:
		start, limit = _paging(start, limit)
		chosen = VIEW_STAGES[view]
		if view == "history" and stage:
			if stage not in S.ALL_STATES:
				raise errors.InvalidInput("Unknown workflow stage.", action="Choose a stage from the list.")
			chosen = stage
		items, more = _workflow_page(frappe.session.user, chosen, start, limit)
	except errors.WorkflowError as exc:
		return _fail(exc)
	return {"ok": True, "items": items, "has_more": more, "start": start, "limit": limit}


@frappe.whitelist(methods=["GET"])
def list_my_payments(start=0, limit=20):
	"""Payment Creation view: the creator's own outgoing supplier payments that are still drafts (with or without a
	workflow record), newest first, through the permission-scoped list API."""
	_descriptor, err = _entry("create")
	if err:
		return err
	user = frappe.session.user
	try:
		start, limit = _paging(start, limit)
	except errors.WorkflowError as exc:
		return _fail(exc)
	rows = frappe.get_list(PAYMENT_ENTRY,
		filters={"owner": user, "docstatus": 0, "payment_type": "Pay", "party_type": "Supplier"},
		fields=_list_fields(), order_by="modified desc, name desc", limit_start=start, limit_page_length=limit + 1)
	store = FrappeStore()
	items = []
	for row in rows[:limit]:
		try:
			wf = engine.get_workflow(store, user, row["name"])
		except errors.WorkflowError:
			continue  # not visible to the engine (e.g. company permission missing): never shown
		items.append({"payment_entry": row["name"], "stage": wf["stage"], "display_status": wf["display_status"],
			"version": wf.get("version", 0), "payment": dict(row)})
	return {"ok": True, "items": items, "has_more": len(rows) > limit, "start": start, "limit": limit}


def _allowed_actions(wf, user, roles, doc):
	actions = list(wf.get("allowed_actions") or [])
	if wf.get("stage") == S.CLOSED_INELIGIBLE and not rules.in_workflow_scope(doc.payment_type, doc.party_type):
		# P20-W1: a closed payment can re-enter only through a new submission once it is eligible again.
		actions = [a for a in actions if a != S.SUBMIT_FOR_VERIFICATION]
	# A draft with no workflow record yet: its owner (a Creator) may submit it for verification (the engine re-checks
	# creator, scope and company on the action itself).
	if (wf.get("stage") == S.DRAFT and not wf.get("version") and ROLE_CREATOR in roles and doc.owner == user
			and doc.docstatus == 0 and rules.in_workflow_scope(doc.payment_type, doc.party_type)):
		actions.append(S.SUBMIT_FOR_VERIFICATION)
	return actions


@frappe.whitelist(methods=["GET"])
def get_payment(payment_entry):
	"""Payment details, supplier and procurement references, workflow and audit history for one payment."""
	descriptor, err = _entry()
	if err:
		return err
	if not descriptor["payment_access"]:
		return _denied()
	user = frappe.session.user
	store = FrappeStore()
	try:
		wf = engine.get_workflow(store, user, payment_entry)  # authorises (out of scope == not found)
		page = engine.AUDIT_PAGE_MAX
		events = engine.audit_history(store, user, payment_entry, limit=page)
		# Final review F-03: say whether more visible events exist (one-row probe; still no total count), so the page
		# can load the rest through api.get_audit_history instead of silently showing only the oldest page.
		events_has_more = len(events) == page and bool(engine.audit_history(store, user, payment_entry, limit=1,
			start=page))
	except errors.WorkflowError as exc:
		return _fail(exc)
	doc = frappe.get_doc(PAYMENT_ENTRY, payment_entry)
	doc.check_permission("read")
	doc.apply_fieldlevel_read_permissions()
	payment = {f: doc.get(f) for f in DETAIL_FIELDS}
	payment["references"] = [{f: r.get(f) for f in REFERENCE_FIELDS} for r in (doc.get("references") or [])]
	payment["deductions"] = [{f: r.get(f) for f in DEDUCTION_FIELDS} for r in (doc.get("deductions") or [])]
	supplier = None
	if doc.party_type == "Supplier" and doc.party:
		found = frappe.get_list("Supplier", filters={"name": doc.party}, fields=list(SUPPLIER_FIELDS),
			limit_page_length=1)
		supplier = dict(found[0]) if found else None
	wf = {**wf, "allowed_actions": _allowed_actions(wf, user, set(frappe.get_roles(user)), doc)}
	return {
		"ok": True,
		"payment": payment,
		"supplier": supplier,
		"workflow": wf,
		"events": events,
		"events_has_more": events_has_more,
		"events_next_start": page if events_has_more else None,
		"desk_url": f"/desk/payment-entry/{quote(doc.name, safe='')}",
	}


@frappe.whitelist(methods=["GET"])
def get_role_overview():
	"""Role Administration view (Platform Super Admin only): who holds each SaarthiERP role. No payment data.
	Assignments are made on the standard User form, where the role-authority hooks enforce D-01/D-02."""
	descriptor, err = _entry("roles")
	if err:
		return err
	user = frappe.session.user
	if user == GUEST or (user != ADMINISTRATOR and ROLE_PLATFORM_SUPER_ADMIN not in descriptor["roles"]):
		return _denied()
	roles = []
	for role in GOVERNED_ROLES:
		holders = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
		users = frappe.get_all("User", filters={"name": ["in", holders or [""]], "enabled": 1},
			fields=["name", "full_name"], order_by="full_name asc")
		roles.append({"role": role, "users": [dict(u) for u in users if u["name"] not in STANDARD_USERS]})
	return {"ok": True, "roles": roles, "manage_route": "/desk/user"}
