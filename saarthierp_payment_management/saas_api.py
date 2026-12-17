"""Whitelisted API of the SaarthiERP application (independent SaaS frontend served at /saarthierp).

Security model (same as portal.py, which stays in place for the Desk page):
1. Every endpoint requires Administrator or a signed-in, enabled System User holding a SaarthiERP role
   (access.current_access); Guest never enters. View-specific roles are re-checked per endpoint.
2. Payment rows are the caller's VISIBLE workflow records only: the engine's rules (companies from Company User
   Permissions, Creator-only users see their own payments) applied to the workflow store, then Payment Entry fields
   read through the permission-scoped frappe.get_list (standard, user-permission and match conditions), with the live
   company re-checked. Missing and inaccessible records look identical.
3. Metrics are computed from visible rows only; no count or total ever includes records the caller cannot see.
4. Client-supplied companies, names, roles and amounts are never trusted: companies must be one of the caller's,
   names are re-read under permission, amounts are validated and re-checked against the database.
5. Workflow ACTIONS are not here: the frontend calls the existing CSRF-protected, idempotent POST endpoints in api.py.
   The only writes here are: creating a DRAFT Payment Entry (standard ERPNext validation and permissions, never
   submitted), marking the caller's own notifications read, and the caller's own theme preference.
"""

import datetime
import hashlib
import inspect
import json
from urllib.parse import quote

import frappe

from saarthierp_payment_management import access, config, portal, saas_logic, saas_query
from saarthierp_payment_management.constants import (
	ADMINISTRATOR,
	AUDIT_DOCTYPE,
	PAYMENT_ENTRY,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_PLATFORM_SUPER_ADMIN,
	ROLE_VERIFIER,
)
from saarthierp_payment_management.workflow import errors
from saarthierp_payment_management.workflow import states as S
from saarthierp_payment_management.workflow.store import FrappeStore

APP_ROUTE = "/payment-management"
PE_FIELDS = ("name", "party", "party_name", "paid_amount", "paid_from_account_currency", "posting_date", "company",
	"docstatus", "mode_of_payment", "reference_no", "modified", "owner")
PAYMENT_ROLES = frozenset({ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER})
REVIEW_ROLES = frozenset({ROLE_VERIFIER, ROLE_APPROVER})
THEME_KEY = "saarthierp_theme"
PRINT_FORMAT_KEY = "saarthierp_default_print_format"
POST_APPROVAL_STAGES = frozenset({S.APPROVED, S.SUBMITTED, S.SUBMISSION_FAILED})
NOTIFY_LINK_PREFIXES = ("/payment-management/", "/desk/payment-management")
LEDGER_REPORT_CACHE_TTL = 120
LEDGER_REPORT_CACHE_MAX_BYTES = 2_000_000

# Navigation: id, label, section, roles that may see it. The server decides; the client only renders.
NAV = (
	("overview", "Overview", "workspace", PAYMENT_ROLES),
	("payments", "Payments", "workspace", PAYMENT_ROLES),
	("new", "New payment", "workspace", frozenset({ROLE_CREATOR})),
	("history", "Payment History", "workspace", PAYMENT_ROLES),
	("verification", "Verification Centre", "workspace", frozenset({ROLE_VERIFIER})),
	("approval", "Approval Centre", "workspace", frozenset({ROLE_APPROVER})),
	("rejected", "Rejected Payments", "workspace", PAYMENT_ROLES),
	("audit", "Audit Centre", "workspace", PAYMENT_ROLES),
	("suppliers", "Suppliers", "suppliers", PAYMENT_ROLES),
	("roles", "Users & Roles", "admin", frozenset({ROLE_PLATFORM_SUPER_ADMIN})),
	("settings", "System Settings", "admin", frozenset({ROLE_PLATFORM_SUPER_ADMIN})),
)


# ---------------------------------------------------------------- helpers

def _fail(exc):
	frappe.local.response["http_status_code"] = exc.http_status
	return {"ok": False, "error": exc.as_dict()}


def _denied():
	return _fail(errors.NotPermitted(access.DENIED_MESSAGE, code="ACCESS_DENIED"))


def _guard(roles_needed=None):
	"""(descriptor, roles, None) or (None, None, error response)."""
	descriptor = access.current_access()
	if descriptor is None:
		return None, None, _denied()
	roles = set(descriptor["roles"])
	if roles_needed is not None and not roles & set(roles_needed):
		return None, None, _denied()
	return descriptor, roles, None


def _api(roles_needed=None):
	"""Decorator: entry guard plus uniform WorkflowError handling."""
	def wrap(fn):
		def inner(*args, **kwargs):
			descriptor, roles, err = _guard(roles_needed)
			if err:
				return err
			try:
				return fn(descriptor, roles, *args, **kwargs)
			except errors.WorkflowError as exc:
				return _fail(exc)
		inner.__name__ = fn.__name__
		inner.__qualname__ = fn.__qualname__
		inner.__doc__ = fn.__doc__
		inner.__module__ = fn.__module__
		# Public signature without the injected (descriptor, roles): frappe.call passes only these request
		# parameters (frappe.get_newargs uses inspect.signature), so a client can never supply descriptor or roles.
		sig = inspect.signature(fn)
		inner.__signature__ = sig.replace(parameters=list(sig.parameters.values())[2:])
		return inner
	return wrap


def _json_arg(value, default=None):
	if value in (None, ""):
		return default
	if isinstance(value, dict | list):
		return value
	try:
		return json.loads(value)
	except (TypeError, ValueError):
		raise errors.InvalidInput("Malformed request data.") from None


def _people(users):
	users = sorted({u for u in users if u})
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ["in", users]}, fields=["name", "full_name", "user_image"])
	return {r["name"]: {"name": r["name"], "full_name": r.get("full_name") or r["name"],
		"image": r.get("user_image")} for r in rows}


def _iso(value):
	if isinstance(value, datetime.datetime | datetime.date):
		return value.isoformat()
	return value


def _clean(obj):
	if isinstance(obj, dict):
		return {k: _clean(v) for k, v in obj.items()}
	if isinstance(obj, list | tuple):
		return [_clean(v) for v in obj]
	return _iso(obj)


def _audit_companies(user):
	return sorted(FrappeStore().user_companies(user, doctype=AUDIT_DOCTYPE))


# ---------------------------------------------------------------- session / shell

@frappe.whitelist(methods=["GET"])
def get_app_session():
	"""Who the caller is and what the application shell may offer them. No payment data."""
	descriptor = access.current_access()
	if descriptor is None:
		return _denied()
	user = frappe.session.user
	roles = set(descriptor["roles"])
	info = frappe.db.get_value("User", user, ["full_name", "user_image"], as_dict=True) or {}
	store = FrappeStore()
	companies = sorted(store.user_companies(user))
	unread = frappe.db.count("Notification Log", {"for_user": user, "read": 0, "document_type": PAYMENT_ENTRY})
	nav = [{"id": i, "label": label, "section": sec} for i, label, sec, needed in NAV if roles & needed]
	return {
		"ok": True,
		"user": user,
		"full_name": info.get("full_name") or user,
		"user_image": info.get("user_image"),
		"roles": sorted(roles),
		"companies": companies,
		"nav": nav,
		"payment_access": descriptor["payment_access"],
		"super_admin": descriptor["super_admin"],
		"financial_writes_enabled": config.financial_writes_enabled(frappe.conf),
		"theme": frappe.defaults.get_user_default(THEME_KEY) or "system",
		"unread_notifications": unread,
		"version": _app_version(),
	}


def _app_version():
	from saarthierp_payment_management import __version__

	return __version__


def _print_format_options():
	rows = frappe.get_all("Print Format", filters={"doc_type": PAYMENT_ENTRY, "disabled": 0}, pluck="name",
		order_by="name asc") or []
	out = ["Standard"]
	for name in rows:
		if isinstance(name, str) and name and name not in out:
			out.append(name)
	return out


def _default_print_format(options=None):
	getter = getattr(frappe.defaults, "get_global_default", None)
	val = getter(PRINT_FORMAT_KEY) if callable(getter) else None
	options = options if options is not None else _print_format_options()
	return val if isinstance(val, str) and val in options else "Standard"


@frappe.whitelist(methods=["POST"])
def set_theme(theme):
	descriptor = access.current_access()
	if descriptor is None:
		return _denied()
	try:
		theme = saas_logic.clean_theme(theme)
	except errors.WorkflowError as exc:
		return _fail(exc)
	frappe.defaults.set_user_default(THEME_KEY, theme)
	return {"ok": True, "theme": theme}


# ---------------------------------------------------------------- overview

@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def get_overview(descriptor, roles, from_date=None, to_date=None, company=None):
	"""Metrics over the caller's COMPLETE visible history (SQL aggregation; 0.2.0-rc.3), optional payment-date range
	and company, plus the most recent payments and activity."""
	user = frappe.session.user
	companies = sorted(FrappeStore().user_companies(user))
	f = saas_logic.payment_filters({"from_date": from_date, "to_date": to_date, "company": company}, companies)
	now = frappe.utils.now_datetime()
	groups = saas_query.stage_groups(user, f)
	waiting = saas_query.waiting_count(user, f, now - datetime.timedelta(days=saas_logic.WAITING_DAYS))
	months = saas_query.month_groups(user, f, saas_logic.trend_start(now.date()))
	metrics = saas_logic.metrics_from_groups(groups, waiting, months, now)
	queues = []
	if ROLE_VERIFIER in roles:
		queues.append({"key": "verification", "label": "Awaiting your verification",
			"count": metrics["stage_counts"].get(S.PENDING_VERIFICATION, 0)})
	if ROLE_APPROVER in roles:
		queues.append({"key": "approval", "label": "Awaiting approval",
			"count": metrics["stage_counts"].get(S.PENDING_APPROVAL, 0)})
	if ROLE_CREATOR in roles:
		queues.append({"key": "returned", "label": "Returned to you for correction",
			"count": saas_query.count(user, f, stage=S.RETURNED, creator=user)})
	recent, _n = saas_query.page(user, f, limit=8, with_count=False)
	activity = _audit_rows(user, roles, start=0, limit=10)
	people = _people([r.get("creator") for r in recent] + [a.get("actor") for a in activity])
	return _clean({"ok": True, "metrics": metrics, "queues": queues, "recent": recent, "activity": activity,
		"people": people, "companies": companies,
		"filters": {"from_date": f["from_date"], "to_date": f["to_date"], "company": company if f["company"] else None}})


@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def get_payment_ledger_page(descriptor, roles, payment_entry, report_type, from_date, to_date, start=0, limit=50,
		refresh=0):
	"""Return one permission-checked page from an ERPNext ledger report for a payment's supplier and company."""
	name = saas_logic.clean_name(payment_entry, "payment")
	base = portal.get_payment(name)
	if not isinstance(base, dict) or not base.get("ok"):
		return base
	stage = (base.get("workflow") or {}).get("stage")
	if stage not in POST_APPROVAL_STAGES:
		raise errors.NotPermitted(
			"Supplier and general ledger reports are available after approval.",
			action="Open these reports after the payment has been approved.",
		)
	payment = base["payment"]
	if payment.get("party_type") != "Supplier" or not payment.get("party") or not payment.get("company"):
		raise errors.NotFound("Supplier payment not found.", why="It does not exist or you do not have access to it.")
	reports = {"supplier": "Supplier Ledger Summary", "general": "General Ledger"}
	if report_type not in reports:
		raise errors.InvalidInput("Choose a valid ledger report.")
	report_name = reports[report_type]
	if not _ledger_report_access(report_name):
		raise errors.NotPermitted(f"You do not have permission to run {report_name}.")
	start, limit = saas_logic.paging(start, limit, default=50)
	from_date = saas_logic.clean_date(from_date, "from date")
	to_date = saas_logic.clean_date(to_date, "to date")
	if not from_date or not to_date:
		raise errors.InvalidInput("Both report dates are required.")
	if from_date > to_date:
		raise errors.InvalidInput("From date must be on or before to date.")
	filters = {"company": payment["company"], "from_date": from_date, "to_date": to_date}
	if report_type == "supplier":
		filters["party"] = payment["party"]
	else:
		filters["party_type"] = "Supplier"
		filters["party"] = [payment["party"]]
	force_refresh = str(refresh).lower() in ("1", "true")
	report_data = _ledger_report_data(report_type, filters, refresh=force_refresh)
	rows = report_data["rows"]
	items = [dict(row) for row in rows[start:start + limit]]
	return _clean({"ok": True, "columns": report_data["columns"], "items": items, "start": start, "limit": limit,
		"matching": len(rows), "has_more": start + len(items) < len(rows), "report_name": report_name,
		"company": payment["company"], "supplier": payment["party"]})


def _ledger_report_data(report_type, filters, refresh=False):
	"""Reuse the standard report columns and rows across pages for the same user and filters."""
	cache_key = "saarthierp_payment_ledger_report:v2:" + hashlib.sha256(
		json.dumps([report_type, filters], sort_keys=True, default=str, separators=(",", ":")).encode()
	).hexdigest()
	user = frappe.session.user
	report_data = None if refresh else frappe.cache().get_value(cache_key, user=user)
	if report_data is None:
		if report_type == "supplier":
			columns, report_rows = _supplier_ledger_report_rows(filters)
		else:
			columns, report_rows = _general_ledger_report_rows(filters)
		report_data = {
			"columns": [_clean({key: column[key] for key in ("label", "fieldname", "fieldtype", "options", "width", "hidden")
				if key in column}) for column in columns if isinstance(column, dict) and column.get("fieldname")],
			"rows": [_clean(dict(row)) for row in report_rows],
		}
		if len(json.dumps(report_data, default=str, separators=(",", ":")).encode()) <= LEDGER_REPORT_CACHE_MAX_BYTES:
			frappe.cache().set_value(cache_key, report_data, user=user, expires_in_sec=LEDGER_REPORT_CACHE_TTL)
	return report_data


def _ledger_report_access(report_name):
	"""Use ERPNext's own report-role and reference-DocType permissions before reading ledger data."""
	report = frappe.get_doc("Report", report_name)
	return bool(not report.disabled and report.is_permitted()
		and frappe.has_permission(report.ref_doctype, "report"))


def _supplier_ledger_report_rows(filters):
	"""Run ERPNext's standard Supplier Ledger Summary calculation."""
	from erpnext.accounts.report.supplier_ledger_summary.supplier_ledger_summary import execute

	return execute(frappe._dict(filters))


def _general_ledger_report_rows(filters):
	"""Run ERPNext's standard General Ledger calculation, including its opening, closing and running balances."""
	from erpnext.accounts.report.general_ledger.general_ledger import execute

	return execute(frappe._dict(filters))


# ---------------------------------------------------------------- payments

@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def list_payments(descriptor, roles, view="all", start=0, limit=20, sort_by="submitted", sort_order="desc",
		filters=None):
	"""Filtered, sorted, paged list of the caller's visible payments. `view` presets a stage: verification,
	approval, rejected, failed, or all/history."""
	user = frappe.session.user
	presets = {"verification": S.PENDING_VERIFICATION, "approval": S.PENDING_APPROVAL, "rejected": S.REJECTED,
		"returned": S.RETURNED, "failed": S.SUBMISSION_FAILED, "approved": S.APPROVED, "all": None, "history": None}
	if view not in presets:
		raise errors.InvalidInput("Unknown view.")
	if view == "verification" and ROLE_VERIFIER not in roles:
		return _denied()
	if view == "approval" and ROLE_APPROVER not in roles:
		return _denied()
	start, limit = saas_logic.paging(start, limit)
	companies = sorted(FrappeStore().user_companies(user))
	f = saas_logic.payment_filters(_json_arg(filters, {}), companies)
	key, order = saas_logic.sort_spec(sort_by, sort_order)
	items, matching = saas_query.page(user, f, stage=presets[view], sort_key=key, order=order, start=start, limit=limit)
	people = _people([r.get("creator") for r in items])
	return _clean({"ok": True, "items": items, "people": people, "start": start, "limit": limit,
		"has_more": matching > start + len(items), "matching": matching,
		"sort_by": key, "sort_order": order, "companies": companies})


@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_CREATOR}))
def list_drafts(descriptor, roles, start=0, limit=20):
	"""The creator's own draft supplier payments (with or without a workflow record)."""
	return portal.list_my_payments(start=start, limit=limit)


@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def get_payment_workspace(descriptor, roles, payment_entry):
	"""Everything the payment detail workspace shows, for one payment the caller may see."""
	name = saas_logic.clean_name(payment_entry, "payment")
	base = portal.get_payment(name)  # authorises through the engine; uniform not-found
	if not isinstance(base, dict) or not base.get("ok"):
		return base
	user = frappe.session.user
	pay = base["payment"]
	supplier = pay.get("party")
	company = pay.get("company")
	history = []
	if supplier:
		history, _n = saas_query.page(user, supplier_exact=supplier, exclude=name, limit=10, with_count=False)
	open_items = _open_items(supplier, [company]) if supplier and company else {"invoices": [], "advances": []}
	procurement = _procurement(pay.get("references") or [])
	attachments = [dict(r) for r in frappe.get_all("File", filters={"attached_to_doctype": PAYMENT_ENTRY,
		"attached_to_name": name}, fields=["name", "file_name", "file_url", "is_private", "file_size", "creation"],
		order_by="creation asc", limit_page_length=50)]
	po_names = sorted({r.get("reference_name") for r in pay.get("references") or []
		if r.get("reference_doctype") == "Purchase Order" and r.get("reference_name")})
	pi_names = sorted({r.get("reference_name") for r in pay.get("references") or []
		if r.get("reference_doctype") == "Purchase Invoice" and r.get("reference_name")})
	po_attachments = []
	pi_attachments = []
	if po_names and frappe.has_permission("Purchase Order", "read"):
		readable_pos = {r["name"] for r in frappe.get_list("Purchase Order",
			filters={"name": ["in", po_names]}, fields=["name"], limit_page_length=len(po_names))}
		if readable_pos:
			po_attachments = [dict(r, purchase_order=r.get("attached_to_name")) for r in frappe.get_all("File",
				filters={"attached_to_doctype": "Purchase Order", "attached_to_name": ["in", sorted(readable_pos)]},
				fields=["name", "file_name", "file_url", "is_private", "file_size", "creation", "attached_to_name"],
				order_by="creation asc", limit_page_length=100)]
	if pi_names and frappe.has_permission("Purchase Invoice", "read"):
		readable_pis = {r["name"] for r in frappe.get_list("Purchase Invoice",
			filters={"name": ["in", pi_names]}, fields=["name"], limit_page_length=len(pi_names))}
		if readable_pis:
			pi_attachments = [dict(r, purchase_invoice=r.get("attached_to_name")) for r in frappe.get_all("File",
				filters={"attached_to_doctype": "Purchase Invoice", "attached_to_name": ["in", sorted(readable_pis)]},
				fields=["name", "file_name", "file_url", "is_private", "file_size", "creation", "attached_to_name"],
				order_by="creation asc", limit_page_length=100)]
	wf = base["workflow"]
	can_print = wf.get("stage") in POST_APPROVAL_STAGES
	print_formats = _print_format_options()
	ids = [wf.get(k) for k in ("creator", "submitted_by", "verifier", "returned_by", "approver", "rejected_by")]
	ids += [e.get("actor") for e in base.get("events") or []] + [pay.get("owner")]
	return _clean({**base, "supplier_history": history, "open_items": open_items, "procurement": procurement,
		"attachments": attachments, "purchase_order_attachments": po_attachments,
		"purchase_invoice_attachments": pi_attachments, "people": _people(ids),
		"can_print": can_print,
		"default_print_format": _default_print_format(print_formats),
		"print_formats": print_formats if can_print else [],
		"financial_writes_enabled": config.financial_writes_enabled(frappe.conf),
		"app_url": f"{APP_ROUTE}/payments/{quote(name, safe='')}"})


def _paid_invoices(supplier, companies):
	"""Up to 5 previous paid non-return Purchase Invoices of `supplier` in `companies`, with payment date and aging."""
	paid = frappe.get_list("Purchase Invoice", filters=[["supplier", "=", supplier], ["company", "in", companies],
		["docstatus", "=", 1], ["is_return", "=", 0], ["outstanding_amount", "<=", 0]],
		fields=["name", "bill_no", "bill_date", "posting_date", "grand_total", "currency", "company", "is_paid"],
		order_by="posting_date desc, name desc", limit_page_length=20)
	if not paid:
		return []
	pi_names = [r["name"] for r in paid if r.get("name")]
	pe_refs = frappe.get_all("Payment Entry Reference", filters={"reference_doctype": "Purchase Invoice",
		"reference_name": ["in", pi_names], "docstatus": 1}, fields=["parent", "reference_name"]) or []
	pe_names = sorted({r["parent"] for r in pe_refs if r.get("parent")})
	payments = {}
	if pe_names:
		pe_rows = frappe.get_list(PAYMENT_ENTRY, filters=[["name", "in", pe_names], ["docstatus", "=", 1],
			["payment_type", "=", "Pay"]], fields=["name", "posting_date"], limit_page_length=len(pe_names))
		payments = {r["name"]: dict(r) for r in pe_rows}
	return saas_logic.format_paid_invoices([dict(r) for r in paid], [dict(r) for r in pe_refs], payments, limit=5)


def _open_items(supplier, companies, purchase_order_start=0, purchase_order_limit=50, include_purchase_orders=False):
	"""Supplier invoices, debit notes and advances in the given companies, read under the caller's permissions."""
	companies = [c for c in companies if c]
	if not supplier or not companies:
		return {"invoices": [], "debit_notes": [], "advances": [], "paid_invoices": [],
			"purchase_orders": [], "purchase_orders_has_more": False, "purchase_orders_start": 0,
			"purchase_orders_available": include_purchase_orders}
	invoices = frappe.get_list("Purchase Invoice", filters=[["supplier", "=", supplier], ["company", "in", companies],
		["docstatus", "=", 1], ["is_return", "=", 0], ["outstanding_amount", ">", 0]], fields=["name", "bill_no", "posting_date", "due_date",
		"grand_total", "outstanding_amount", "currency", "company"], order_by="posting_date asc, name asc",
		limit_page_length=100)
	debit_notes = frappe.get_list("Purchase Invoice", filters=[["supplier", "=", supplier], ["company", "in", companies],
		["docstatus", "=", 1], ["is_return", "=", 1], ["outstanding_amount", "!=", 0]],
		fields=["name", "bill_no", "posting_date", "grand_total", "outstanding_amount", "currency", "return_against"],
		order_by="posting_date desc, name desc",
		limit_page_length=100)
	advances = frappe.get_list(PAYMENT_ENTRY, filters=[["party_type", "=", "Supplier"], ["party", "=", supplier],
		["company", "in", companies], ["docstatus", "=", 1], ["payment_type", "=", "Pay"],
		["unallocated_amount", ">", 0]], fields=["name", "posting_date", "paid_amount", "unallocated_amount",
		"paid_from_account_currency", "company"], order_by="posting_date asc, name asc", limit_page_length=100)
	purchase_orders, purchase_orders_has_more, purchase_orders_available = [], False, False
	purchase_orders_start = 0
	if include_purchase_orders:
		purchase_orders_start, purchase_order_limit = saas_logic.paging(purchase_order_start, purchase_order_limit)
		orders = frappe.get_list("Purchase Order", filters=[["supplier", "=", supplier], ["company", "in", companies],
			["docstatus", "=", 1], ["status", "!=", "Closed"], ["per_billed", "<", 99.99]],
			fields=["name", "transaction_date", "schedule_date", "grand_total", "rounded_total", "base_grand_total",
				"base_rounded_total", "advance_paid", "per_billed", "currency", "status"],
			order_by="transaction_date desc, name desc", start=purchase_orders_start,
			limit_page_length=purchase_order_limit + 1)
		purchase_orders_has_more = len(orders) > purchase_order_limit
		for row in orders[:purchase_order_limit]:
			order = dict(row)
			order["outstanding_amount"] = max(
				0, float(saas_logic._money(order.get("base_rounded_total") or order.get("base_grand_total"))
					- saas_logic._money(order.get("advance_paid"))))
			purchase_orders.append(order)
		purchase_orders_available = True
	else:
		purchase_order_limit = 0
	return {"invoices": [dict(r) for r in invoices], "debit_notes": [dict(r) for r in debit_notes],
		"advances": [dict(r) for r in advances], "paid_invoices": _paid_invoices(supplier, companies),
		"purchase_orders": purchase_orders, "purchase_orders_has_more": purchase_orders_has_more,
		"purchase_orders_start": purchase_orders_start, "purchase_orders_limit": purchase_order_limit,
		"purchase_orders_available": purchase_orders_available}


def _procurement(references):
	"""Purchase Order / Purchase Receipt references of the purchase invoices this payment allocates to. Invoice
	rows are only read for invoices the caller may read."""
	pis = sorted({r.get("reference_name") for r in references if r.get("reference_doctype") == "Purchase Invoice"
		and r.get("reference_name")})
	if not pis:
		return []
	allowed = {r["name"]: r for r in frappe.get_list("Purchase Invoice", filters=[["name", "in", pis]],
		fields=["name", "bill_no", "bill_date", "posting_date"], limit_page_length=len(pis))}
	if not allowed:
		return []
	items = frappe.get_all("Purchase Invoice Item", filters={"parent": ["in", sorted(allowed)],
		"parenttype": "Purchase Invoice"}, fields=["parent", "purchase_order", "purchase_receipt"])
	items_by_invoice = {}
	for item in items:
		items_by_invoice.setdefault(item["parent"], []).append(item)
	out = []
	for name, inv in sorted(allowed.items()):
		rows = items_by_invoice.get(name, [])
		out.append({"invoice": name, "bill_no": inv.get("bill_no"), "bill_date": inv.get("bill_date"),
			"purchase_orders": sorted({i["purchase_order"] for i in rows if i.get("purchase_order")}),
			"purchase_receipts": sorted({i["purchase_receipt"] for i in rows if i.get("purchase_receipt")})})
	return out


# ---------------------------------------------------------------- audit centre

def _audit_rows(user, roles, start=0, limit=20, payment_entry=None, event_type=None):
	"""Audit events across the caller's visible scope, newest first. Event-time company rule (OWN-D-06): each
	event's own company must be one of the caller's; Creator-only users see events of payments they created."""
	if not roles & PAYMENT_ROLES:
		return []
	companies = _audit_companies(user)
	if not companies:
		return []
	filters = [["company", "in", companies]]
	if payment_entry:
		filters.append(["payment_entry", "=", payment_entry])
	if event_type:
		if event_type not in S.EVENT_TYPES:
			raise errors.InvalidInput("Unknown event type.")
		filters.append(["event_type", "=", event_type])
	if not roles & REVIEW_ROLES:
		filters.append(saas_query.audit_criterion_for_creator(user))  # subquery, no unbounded IN list
	rows = frappe.get_all(AUDIT_DOCTYPE, filters=filters, fields=["name", "payment_entry", "event_type", "from_state",
		"to_state", "actor", "event_time", "cycle", "comment", "reason", "changed_fields", "company"],
		order_by="event_time desc, creation desc", limit_start=start, limit_page_length=limit)
	return [dict(r) for r in rows if r.get("company") in companies]


@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def get_audit_feed(descriptor, roles, start=0, limit=25, payment_entry=None, event_type=None):
	start, limit = saas_logic.paging(start, limit, default=25)
	pe = saas_logic.clean_name(payment_entry, "payment") if payment_entry else None
	rows = _audit_rows(frappe.session.user, roles, start, limit + 1, pe, event_type or None)
	page = rows[:limit]
	return _clean({"ok": True, "events": page, "has_more": len(rows) > limit, "start": start, "limit": limit,
		"people": _people([r.get("actor") for r in page]), "event_types": list(S.EVENT_TYPES)})


# ---------------------------------------------------------------- suppliers

@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def list_suppliers(descriptor, roles, search=None, start=0, limit=20):
	"""Suppliers that appear in the caller's visible payments (complete history, SQL aggregation)."""
	start, limit = saas_logic.paging(start, limit)
	needle = saas_logic.clean_text(search)
	groups = saas_query.supplier_groups(frappe.session.user, {"supplier": needle} if needle else None)
	items = sorted(groups.values(), key=lambda i: (i["last_payment_date"] or "", i["supplier"]), reverse=True)
	return _clean({"ok": True, "items": items[start:start + limit], "has_more": len(items) > start + limit,
		"start": start, "limit": limit, "matching": len(items)})


@frappe.whitelist(methods=["GET"])
@_api(PAYMENT_ROLES)
def get_supplier(descriptor, roles, supplier, start=0, limit=50):
	"""Supplier profile (permission-scoped read), the caller's visible payments to it (paged), and its open items in
	the caller's companies."""
	name = saas_logic.clean_name(supplier, "supplier")
	start, limit = saas_logic.paging(start, limit, default=50)
	user = frappe.session.user
	found = frappe.get_list("Supplier", filters={"name": name}, fields=["name", "supplier_name", "supplier_group",
		"supplier_type", "country", "tax_id", "default_currency", "disabled", "on_hold"], limit_page_length=1)
	payments, matching = saas_query.page(user, supplier_exact=name, start=start, limit=limit)
	if not found and not matching:
		raise errors.NotFound("Supplier not found.", why="It does not exist or you do not have access to it.")
	summary = saas_query.supplier_groups(user, supplier_exact=name).get(name)
	companies = sorted(FrappeStore().user_companies(user))
	return _clean({"ok": True, "supplier": dict(found[0]) if found else {"name": name,
		"supplier_name": (payments[0]["payment"].get("party_name") if payments else name)},
		"summary": summary, "payments": payments, "has_more_payments": matching > start + len(payments),
		"payments_matching": matching, "open_items": _open_items(name, companies)})


# ---------------------------------------------------------------- payment creation (draft only)

# Fields the creation form sets itself (or ERPNext derives during validation).
FORM_FIELDS = frozenset({"payment_type", "party_type", "party", "company", "posting_date", "mode_of_payment", "paid_from",
	"paid_to", "paid_amount", "received_amount", "source_exchange_rate", "target_exchange_rate", "reference_no",
	"reference_date", "remarks", "references", "favouring_name"})


def _extra_fields():
	"""Site-specific mandatory CUSTOM fields of Payment Entry (added by the site's own customisation) that the form
	must collect. Standard ERPNext fields are handled by the form or by ERPNext; unsupported field types are reported
	so the user knows to create the payment in ERPNext instead."""
	meta = frappe.get_meta(PAYMENT_ENTRY)
	fields, unsupported = [], []
	for df in meta.fields:
		if not df.get("is_custom_field") or not df.reqd or df.fieldname in FORM_FIELDS or df.get("default"):
			continue
		if df.fieldtype not in saas_logic.EXTRA_TYPES:
			unsupported.append(df.label or df.fieldname)
			continue
		spec = {"fieldname": df.fieldname, "label": df.label or df.fieldname, "fieldtype": df.fieldtype,
			"description": frappe.utils.strip_html(df.description or "")[:200] or None}
		if df.fieldtype == "Select":
			spec["options"] = [o for o in (df.options or "").split("\n") if o.strip()]
		if df.fieldtype == "Link":
			spec["link_doctype"] = df.options
		fields.append(spec)
	return fields, unsupported


def _favouring_name_field():
	"""Optional Amba custom field shown on the creation form when installed on Payment Entry."""
	meta = frappe.get_meta(PAYMENT_ENTRY)
	get_field = getattr(meta, "get_field", None)
	field = get_field("favouring_name") if callable(get_field) else None
	if not field:
		return None
	return {"fieldname": "favouring_name", "label": field.get("label") or "Favouring Name",
		"required": bool(field.get("reqd"))}


def _link_choices(spec, limit=50):
	"""Values a Link field may take, read under the caller's permissions."""
	try:
		rows = frappe.get_list(spec["link_doctype"], pluck="name", order_by="name asc", limit_page_length=limit + 1)
		return list(rows[:limit]), len(rows) > limit
	except frappe.PermissionError:
		return [], False


@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_CREATOR}))
def get_creation_context(descriptor, roles):
	companies = sorted(FrappeStore().user_companies(frappe.session.user))
	comp = frappe.get_list("Company", filters=[["name", "in", companies or [""]]],
		fields=["name", "default_currency"], limit_page_length=len(companies) or 1)
	modes = frappe.get_list("Mode of Payment", filters={"enabled": 1}, fields=["name", "type"],
		order_by="name asc", limit_page_length=100)
	mode_names = [m["name"] for m in modes]
	company_names = [c["name"] for c in comp]
	mode_accounts = frappe.get_all("Mode of Payment Account", filters={"parent": ["in", mode_names or [""]],
		"company": ["in", company_names or [""]]}, fields=["parent", "company", "default_account"])
	accounts = sorted({r["default_account"] for r in mode_accounts if r.get("default_account")})
	account_types = {a["name"]: a["account_type"] for a in frappe.get_all("Account",
		filters={"name": ["in", accounts or [""]]}, fields=["name", "account_type"])}
	requirements = saas_logic.reference_requirements([dict(m) for m in modes], [dict(r) for r in mode_accounts],
		account_types)
	modes = [{**dict(m), **requirements.get(m["name"], {})} for m in modes]
	extra, unsupported = _extra_fields()
	for spec in extra:
		if spec["fieldtype"] == "Link":
			spec["choices"], spec["has_more"] = _link_choices(spec)
	favouring_name = _favouring_name_field()
	return _clean({"ok": True, "companies": [dict(c) for c in comp], "modes_of_payment": modes,
		"extra_fields": extra, "unsupported_fields": unsupported, "favouring_name": favouring_name,
		"financial_writes_enabled": config.financial_writes_enabled(frappe.conf),
		"today": frappe.utils.today()})


@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_CREATOR}))
def search_extra_link(descriptor, roles, fieldname, query=None):
	"""Search choices for a mandatory custom Link field of Payment Entry (scoped to declared fields only)."""
	name = saas_logic.clean_name(fieldname, "field")
	extra, _unsupported = _extra_fields()
	spec = next((s for s in extra if s["fieldname"] == name and s["fieldtype"] == "Link"), None)
	if not spec:
		raise errors.InvalidInput("Unknown link field.")
	q = saas_logic.clean_text(query)
	filters = [["name", "like", f"%{q}%"]] if q else None
	try:
		items = frappe.get_list(spec["link_doctype"], filters=filters, pluck="name", order_by="name asc",
			limit_page_length=30)
	except frappe.PermissionError:
		items = []
	return {"ok": True, "items": list(items)}


@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_CREATOR}))
def search_suppliers(descriptor, roles, query=None):
	q = saas_logic.clean_text(query)
	filters = [["disabled", "=", 0]]
	or_filters = [["name", "like", f"%{q}%"], ["supplier_name", "like", f"%{q}%"]] if q else None
	rows = frappe.get_list("Supplier", filters=filters, or_filters=or_filters,
		fields=["name", "supplier_name", "supplier_group", "on_hold"], order_by="supplier_name asc",
		limit_page_length=20)
	return {"ok": True, "items": [dict(r) for r in rows]}


@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_CREATOR}))
def get_supplier_open_items(descriptor, roles, supplier, company, purchase_order_start=0, purchase_order_limit=50,
		include_purchase_orders=0):
	name = saas_logic.clean_name(supplier, "supplier")
	companies = sorted(FrappeStore().user_companies(frappe.session.user))
	if company not in companies:
		raise errors.NotFound("Company not found.", why="It does not exist or you do not have access to it.")
	if not frappe.get_list("Supplier", filters={"name": name}, pluck="name", limit_page_length=1):
		raise errors.NotFound("Supplier not found.", why="It does not exist or you do not have access to it.")
	include_purchase_orders = str(include_purchase_orders).lower() in ("1", "true")
	return _clean({"ok": True, **_open_items(name, [company], purchase_order_start, purchase_order_limit,
		include_purchase_orders=include_purchase_orders)})


@frappe.whitelist(methods=["POST"])
@_api(frozenset({ROLE_CREATOR}))
def create_payment(descriptor, roles, data=None):
	"""Create a DRAFT outgoing supplier Payment Entry (never submitted) from validated input. Standard ERPNext
	validation and the caller's own create permission apply (no ignore_permissions). Submission to accounts only ever
	happens through the approval workflow, and only when financial writes are enabled."""
	user = frappe.session.user
	companies = sorted(FrappeStore().user_companies(user))
	payload = _json_arg(data, {})
	if not isinstance(payload, dict):
		raise errors.InvalidInput("Malformed request data.")
	req = saas_logic.validate_new_payment(payload, companies)
	favouring_field = _favouring_name_field()
	favouring_name = None
	if favouring_field:
		favouring_name = saas_logic.clean_text(payload.get("favouring_name"), "favouring name",
			max_len=saas_logic.NAME_MAX)
		if favouring_field["required"] and not favouring_name:
			raise errors.InvalidInput("Favouring Name is required.")
	elif payload.get("favouring_name") not in (None, ""):
		raise errors.InvalidInput("Favouring Name is not available on this site.")
	extra_specs, unsupported = _extra_fields()
	if unsupported:
		raise errors.InvalidInput("This site requires payment fields that this application cannot collect: "
			+ ", ".join(unsupported) + ".", action="Create this payment in SaarthiERP.")
	extra = saas_logic.validate_extra(payload.get("extra"), extra_specs)
	for spec in extra_specs:
		if spec["fieldtype"] == "Link" and not frappe.get_list(spec["link_doctype"],
				filters={"name": extra[spec["fieldname"]]}, pluck="name", limit_page_length=1):
			raise errors.InvalidInput(f"Choose a valid value for {spec['label']}.")
	if not frappe.get_list("Supplier", filters={"name": req["supplier"], "disabled": 0}, pluck="name",
			limit_page_length=1):
		raise errors.InvalidInput("Supplier not found.", why="It does not exist, is disabled, or you have no access.")
	if not frappe.get_list("Mode of Payment", filters={"name": req["mode_of_payment"], "enabled": 1}, pluck="name",
			limit_page_length=1):
		raise errors.InvalidInput("Mode of payment not found.")
	company_currency = frappe.db.get_value("Company", req["company"], "default_currency")
	if req["allocations"]:
		names = [a["invoice"] for a in req["allocations"]]
		invoices = {r["name"]: dict(r) for r in frappe.get_list("Purchase Invoice", filters=[["name", "in", names]],
			fields=["name", "supplier", "company", "docstatus", "outstanding_amount", "currency", "credit_to"],
			limit_page_length=len(names))}
		saas_logic.check_allocations_against_invoices(req["allocations"], invoices, req["supplier"], req["company"])
		invoice_party_account = saas_logic.invoice_party_account(req["allocations"], invoices)
	else:
		invoice_party_account = None
	if req["purchase_order_allocations"]:
		names = [a["purchase_order"] for a in req["purchase_order_allocations"]]
		orders = {r["name"]: dict(r) for r in frappe.get_list("Purchase Order",
			filters=[["name", "in", names]], fields=["name", "supplier", "company", "docstatus", "status",
				"grand_total", "rounded_total", "base_grand_total", "base_rounded_total", "advance_paid",
				"per_billed", "currency"], limit_page_length=len(names))}
		saas_logic.check_purchase_order_allocations(req["purchase_order_allocations"], orders, req["supplier"],
			req["company"], company_currency)
	account = frappe.db.get_value("Mode of Payment Account", {"parent": req["mode_of_payment"],
		"company": req["company"]}, "default_account")
	if not account:
		raise errors.InvalidInput("This mode of payment has no default account for the company.",
			action="Ask an accounts administrator to set the Mode of Payment account.")
	# Same rule as reference_requirements() (shown in the form): the paying account's type, not the mode's name.
	if frappe.db.get_value("Account", account, "account_type") == "Bank" and not (req["reference_no"] and req["reference_date"]):
		raise errors.InvalidInput("Reference number and reference date are required for bank payments.",
			why="SaarthiERP requires them for every payment from a bank account.", action="Enter the cheque or UTR details.")
	from erpnext.accounts.doctype.account.account import get_account_currency
	from erpnext.accounts.party import get_party_account

	party_account = invoice_party_account or get_party_account("Supplier", req["supplier"], req["company"])
	if not party_account:
		raise errors.InvalidInput("No payable account is configured for this supplier and company.",
			action="Ask an accounts administrator to configure the default payable account.")
	if not company_currency or get_account_currency(account) != company_currency or get_account_currency(party_account) != company_currency:
		raise errors.InvalidInput("Multi-currency payments are not supported in this release.",
			why="The bank or supplier account is not in the company currency.",
			action="Create this payment in SaarthiERP.")
	doc = frappe.new_doc(PAYMENT_ENTRY)
	payment_fields = {
		"payment_type": "Pay", "party_type": "Supplier", "party": req["supplier"], "company": req["company"],
		"posting_date": req["posting_date"], "mode_of_payment": req["mode_of_payment"], "paid_from": account,
		"paid_to": party_account, "paid_amount": float(req["paid_amount"]), "received_amount": float(req["paid_amount"]),
		"source_exchange_rate": 1, "target_exchange_rate": 1,
		"reference_no": req["reference_no"], "reference_date": req["reference_date"], "remarks": req["remarks"],
	}
	if favouring_field:
		payment_fields["favouring_name"] = favouring_name
	doc.update(payment_fields)
	if req["remarks"]:
		# ERPNext's set_remarks() replaces the remarks with a generated summary unless custom_remarks is set (found by
		# the real-site browser run: user remarks were silently discarded).
		doc.custom_remarks = 1
	doc.update(extra)
	for a in req["allocations"]:
		doc.append("references", {"reference_doctype": "Purchase Invoice", "reference_name": a["invoice"],
			"allocated_amount": float(a["allocated_amount"])})
	for a in req["purchase_order_allocations"]:
		doc.append("references", {"reference_doctype": "Purchase Order", "reference_name": a["purchase_order"],
			"allocated_amount": float(a["allocated_amount"])})
	savepoint = "saarthierp_create_payment"
	frappe.db.savepoint(savepoint)
	try:
		doc.insert()  # standard permissions and ERPNext validation; docstatus stays 0
	except frappe.PermissionError:
		frappe.db.rollback(save_point=savepoint)
		frappe.local.message_log = []
		raise errors.NotPermitted("You are not allowed to create payments for this company.") from None
	except frappe.MandatoryError as exc:
		frappe.db.rollback(save_point=savepoint)
		frappe.local.message_log = []
		missing = [f.strip() for f in str(exc).split(":")[-1].split(",") if f.strip()]
		labels = [doc.meta.get_label(f) or f for f in missing]
		raise errors.InvalidInput("SaarthiERP requires more information: " + ", ".join(labels) + ".",
			action="Complete these fields, or create this payment in SaarthiERP.") from None
	except frappe.ValidationError as exc:
		frappe.db.rollback(save_point=savepoint)
		frappe.local.message_log = []
		raise errors.InvalidInput("SaarthiERP did not accept this payment.", why=frappe.utils.strip_html(str(exc))[:500],
			action="Correct the details and try again.") from None
	return _clean({"ok": True, "payment_entry": doc.name, "docstatus": doc.docstatus,
		"app_url": f"{APP_ROUTE}/payments/{quote(doc.name, safe='')}"})


# ---------------------------------------------------------------- notifications

@frappe.whitelist(methods=["GET"])
@_api()
def get_notifications(descriptor, roles, start=0, limit=20, unread_only=0):
	"""The caller's own in-app notifications about payments (Notification Log, type Alert)."""
	start, limit = saas_logic.paging(start, limit)
	user = frappe.session.user
	filters = {"for_user": user, "document_type": PAYMENT_ENTRY}
	if str(unread_only) in ("1", "true", "True"):
		filters["read"] = 0
	rows = frappe.get_all("Notification Log", filters=filters, fields=["name", "subject", "read", "creation",
		"document_name", "from_user", "link", "type"], order_by="creation desc", limit_start=start,
		limit_page_length=limit + 1)
	items = []
	for r in rows[:limit]:
		item = dict(r)
		item["subject"] = frappe.utils.strip_html(item.get("subject") or "")
		item["app_url"] = f"{APP_ROUTE}/payments/{quote(item.get('document_name') or '', safe='')}"
		items.append(item)
	unread = frappe.db.count("Notification Log", {"for_user": user, "read": 0, "document_type": PAYMENT_ENTRY})
	return _clean({"ok": True, "items": items, "has_more": len(rows) > limit, "unread": unread,
		"people": _people([i.get("from_user") for i in items])})


@frappe.whitelist(methods=["POST"])
@_api()
def mark_notifications_read(descriptor, roles, names=None, all=0):
	"""Mark the caller's OWN payment notifications as read (others' notifications are never touched)."""
	user = frappe.session.user
	if str(all) in ("1", "true", "True"):
		targets = frappe.get_all("Notification Log", filters={"for_user": user, "read": 0,
			"document_type": PAYMENT_ENTRY}, pluck="name", limit_page_length=500)
	else:
		requested = _json_arg(names, [])
		if not isinstance(requested, list) or len(requested) > 100:
			raise errors.InvalidInput("Invalid notification list.")
		targets = frappe.get_all("Notification Log", filters={"name": ["in", [str(n) for n in requested] or [""]],
			"for_user": user}, pluck="name")
	from frappe.desk.doctype.notification_log.notification_log import mark_as_read

	for name in targets:
		mark_as_read(name)  # Frappe's own API: updates only the session user's unread row
	return {"ok": True, "marked": len(targets)}


# ---------------------------------------------------------------- administration

@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_PLATFORM_SUPER_ADMIN}))
def get_roles_overview(descriptor, roles):
	return portal.get_role_overview()


@frappe.whitelist(methods=["GET"])
@_api(frozenset({ROLE_PLATFORM_SUPER_ADMIN}))
def get_settings(descriptor, roles):
	"""Read-only system settings and Administrator print-format configuration."""
	options = _print_format_options()
	default_pf = _default_print_format(options)
	return {"ok": True, "settings": [
		{"key": "version", "label": "Application version", "value": _app_version()},
		{"key": "financial_writes", "label": "Posting to accounts after approval",
			"value": "Enabled" if config.financial_writes_enabled(frappe.conf) else "Disabled",
			"note": "Controlled by the site configuration key saarthierp_payments_financial_writes. Not changeable here."},
		{"key": "default_print_format", "label": "Default print format", "value": default_pf,
			"note": "Used when printing verified payments from the panel (configurable by Administrator below)."},
		{"key": "notifications", "label": "Notifications", "value": "In-app only",
			"note": "Frappe Notification Log (type Alert). No e-mail, no SMS, no WhatsApp."},
		{"key": "waiting_threshold", "label": "Waiting-time indicator",
			"value": f"{saas_logic.WAITING_DAYS} days", "note": "Payments waiting longer are highlighted on Overview."},
		{"key": "branch", "label": "Branch filtering", "value": "Not supported",
			"note": "SaarthiERP Branch has no company link and Payment Entry has no branch field."},
	], "print_config": {
		"default_print_format": default_pf,
		"print_formats": options,
		"can_edit": frappe.session.user == ADMINISTRATOR,
	}}


@frappe.whitelist(methods=["POST"])
@_api(frozenset({ROLE_PLATFORM_SUPER_ADMIN}))
def set_default_print_format(descriptor, roles, print_format=None):
	"""Set the site-wide default Payment Entry print format used by the panel (Administrator only)."""
	if frappe.session.user != ADMINISTRATOR:
		raise errors.NotPermitted("Only Administrator can change the default print format.")
	pf = str(print_format or "").strip()
	options = _print_format_options()
	if not pf or pf not in options:
		raise errors.InvalidInput("Choose a valid active Payment Entry print format.")
	setter = getattr(frappe.defaults, "set_global_default", None)
	if callable(setter):
		setter(PRINT_FORMAT_KEY, pf)
	return {"ok": True, "default_print_format": pf, "print_formats": options}
