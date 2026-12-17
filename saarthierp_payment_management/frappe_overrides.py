"""Narrow overrides of five Frappe whitelisted methods (registered via `override_whitelisted_methods` in hooks.py).

Each wrapper changes behaviour ONLY for the two SaarthiERP DocTypes and otherwise delegates unchanged to Frappe's
original function (same endpoint arguments). RPC-only `cmd` metadata is consumed by the wrapper, not forwarded.
They close standard read paths that bypass both permission
hooks and the controller read guard (sources: PHASE1-3-ACCESS-CONTROL-MATRIX.md):

- frappe.desk.form.linked_with.get: returns `hidden_count` per linked DocType from an unscoped frappe.get_all
  (desk/form/linked_with.py:860-905), i.e. the number of inaccessible SaarthiERP records linked to a payment;
- frappe.desk.notifications.get_open_count: counts caller-supplied linked DocTypes with unscoped frappe.get_all
  (notifications.py:424-427);
- frappe.desk.doctype.dashboard_chart.dashboard_chart.get: accepts an ad-hoc `chart` dict with no permission check;
  its heatmap branch aggregates with unscoped frappe.get_all (dashboard_chart.py:227-250);
- frappe.desk.search.search_link / search_widget and frappe.client.validate_link_and_fetch: a caller-supplied custom
  `query` function could bypass the permission_query_conditions hooks.

Overrides apply at the RPC entry points (handler.py:67, api/v2.py:38, mcp/tools/methods.py:66), i.e. to every
user-reachable call; direct server-side Python calls are unaffected (server code is trusted). In Phase 1.3 no other
installed app overrides these methods (frappe overrides only file/login methods; erpnext and india_compliance
override unrelated methods).
"""

import json

import frappe
from frappe import client as _client
from frappe.desk import notifications as _notifications
from frappe.desk import search as _search
from frappe.desk.doctype.dashboard_chart import dashboard_chart as _dashboard_chart
from frappe.desk.form import linked_with as _linked_with

from saarthierp_payment_management import deletion_guard
from saarthierp_payment_management.constants import GUEST, PAYMENT_ENTRY
from saarthierp_payment_management.permissions import PROTECTED_DOCTYPES

OVERRIDES = {
	"frappe.desk.form.linked_with.get": "saarthierp_payment_management.frappe_overrides.linked_with_get",
	"frappe.desk.notifications.get_open_count": "saarthierp_payment_management.frappe_overrides.get_open_count",
	"frappe.desk.doctype.dashboard_chart.dashboard_chart.get":
		"saarthierp_payment_management.frappe_overrides.dashboard_chart_get",
	"frappe.desk.search.search_link": "saarthierp_payment_management.frappe_overrides.search_link",
	"frappe.desk.search.search_widget": "saarthierp_payment_management.frappe_overrides.search_widget",
	"frappe.client.validate_link_and_fetch":
		"saarthierp_payment_management.frappe_overrides.validate_link_and_fetch",
	# Phase 1.4 (P13-OD-1 Option A): deletion dialog / delete-all-linked must not list or name SaarthiERP records.
	"frappe.desk.form.linked_with.get_linked_docs_to_delete":
		"saarthierp_payment_management.frappe_overrides.get_linked_docs_to_delete",
	"frappe.desk.form.linked_with.delete_all_linked_docs":
		"saarthierp_payment_management.frappe_overrides.delete_all_linked_docs",
}


def _protected(doctype) -> bool:
	return doctype in PROTECTED_DOCTYPES


def _restricted_search(doctype, query) -> bool:
	"""Search on a SaarthiERP DocType returns nothing for Guest or when a custom query is supplied;
	otherwise the standard search runs through frappe.get_list (scoped by permission_query_conditions)."""
	return _protected(doctype) and (frappe.session.user == GUEST or bool(query))


@frappe.whitelist()
def linked_with_get(doctype, docname):
	"""= frappe.desk.form.linked_with.get without the SaarthiERP DocTypes (no rows, no hidden counts)."""
	frappe.has_permission(doctype, doc=docname, throw=True)
	linked_doctypes = _linked_with.get_linked_doctypes(doctype=doctype)
	linked_doctypes = {dt: ctx for dt, ctx in (linked_doctypes or {}).items() if not _protected(dt)}
	return _linked_with.get_linked_docs(doctype=doctype, name=docname, linkinfo=linked_doctypes)


@frappe.whitelist()
@frappe.read_only()
def get_open_count(doctype, name, items=None):
	if items is None:
		dashboard = frappe.get_meta(doctype).get_dashboard_data()
		items = [item for group in dashboard.transactions for item in group.get("items")]
	elif isinstance(items, str):
		items = json.loads(items)
	items = [item for item in (items or []) if not _protected(item)]
	return _notifications.get_open_count(doctype, name, items)


@frappe.whitelist()
def dashboard_chart_get(chart_name=None, chart=None, *args, cmd=None, **kwargs):
	if chart_name:
		document_type = frappe.db.get_value("Dashboard Chart", chart_name, "document_type")
	else:
		parsed = frappe.parse_json(chart) if chart else None
		document_type = parsed.get("document_type") if isinstance(parsed, dict) else None
	if _protected(document_type):
		frappe.throw(frappe._("Charts are not available for SaarthiERP workflow records."), frappe.PermissionError)
	return _dashboard_chart.get(chart_name=chart_name, chart=chart, *args, **kwargs)


@frappe.whitelist()
def search_link(doctype, txt="", query=None, *args, cmd=None, **kwargs):
	if _restricted_search(doctype, query):
		return []
	if _protected(doctype):
		kwargs.pop("ignore_user_permissions", None)
		args = args[:4]  # positional ignore_user_permissions (5th after query) dropped as well
	return _search.search_link(doctype, txt, query, *args, **kwargs)


@frappe.whitelist()
def search_widget(doctype, txt="", query=None, *args, cmd=None, **kwargs):
	if _restricted_search(doctype, query):
		return []
	if _protected(doctype):
		kwargs.pop("ignore_user_permissions", None)
		args = args[:7]  # positional ignore_user_permissions (8th after query) dropped as well
	return _search.search_widget(doctype, txt, query, *args, **kwargs)


@frappe.whitelist(methods=["GET", "POST"])
def validate_link_and_fetch(doctype, docname, fields_to_fetch=None, query=None, *args, cmd=None, **kwargs):
	if _restricted_search(doctype, query):
		return {}
	return _client.validate_link_and_fetch(doctype, docname, fields_to_fetch, query, *args, **kwargs)


# ---------------------------------------------------------------- Phase 1.4: deletion flows

def _touches_protected(docs) -> bool:
	"""True if a document list names a SaarthiERP record or a protected Payment Entry."""
	for d in docs or []:
		doctype, name = (d.get("doctype"), d.get("name")) if isinstance(d, dict) else (None, None)
		if _protected(doctype):
			return True
		if doctype == PAYMENT_ENTRY and deletion_guard.is_protected_payment_entry(name):
			return True
	return False


def _guarded_blocker_walk(fn, *args, **kwargs):
	"""Run a Frappe blocker walk; a SaarthiERP record reached during the walk (the Phase 1.3 read guard raises its
	nameless not-found) becomes the generic deletion refusal instead of an error naming the DocType."""
	try:
		return fn(*args, **kwargs)
	except frappe.DoesNotExistError as exc:
		if getattr(exc, "doctype", None) in PROTECTED_DOCTYPES:
			frappe.clear_last_message()
			deletion_guard.refuse()
		raise


@frappe.whitelist()
def get_linked_docs_to_delete(doctype, name):
	"""= frappe.desk.form.linked_with.get_linked_docs_to_delete, except that a protected Payment Entry, or a
	blocker graph containing SaarthiERP records or a protected Payment Entry, gets the generic refusal instead of a
	list (which would name SaarthiERP records) or an error (which would reveal them)."""
	frappe.has_permission(doctype, doc=name, throw=True)  # original order: permission first
	if doctype == PAYMENT_ENTRY and deletion_guard.is_protected_payment_entry(name):
		deletion_guard.refuse()
	result = _guarded_blocker_walk(_linked_with.get_linked_docs_to_delete, doctype, name)
	if (result or {}).get("truncated"):
		# Phase 1.4.2 (owner-authorised): past the cap Frappe returns an EMPTY list marked truncated
		# (linked_with.py:478-484), i.e. the graph was not fully inspected and may contain protected records. Refuse
		# with the generic message (no names, DocTypes or counts); the listing is read-only, nothing was queued.
		deletion_guard.refuse()
	if _touches_protected((result or {}).get("docs")):
		deletion_guard.refuse()
	return result


@frappe.whitelist()
def delete_all_linked_docs(docs=None, root_doctype=None, root_name=None):
	"""= frappe.desk.form.linked_with.delete_all_linked_docs with the same refusal policy, applied before anything
	is deleted or queued."""
	if root_doctype and root_name:
		frappe.has_permission(root_doctype, doc=root_name, throw=True)
		if root_doctype == PAYMENT_ENTRY and deletion_guard.is_protected_payment_entry(root_name):
			deletion_guard.refuse()
	parsed = frappe.parse_json(docs) if docs is not None else None
	if parsed is not None and _touches_protected(parsed):
		deletion_guard.refuse()
	if root_doctype and root_name:
		# Phase 1.4.1: walk the root's blocker graph now, capped, whether or not `docs` was supplied. Frappe's own
		# processing would otherwise walk it later, possibly uncapped in a background job (discovery when docs is
		# None; keep_currently_linked overflow -> enqueue_discovery when docs is supplied, linked_with.py:532-536),
		# and could surface a SaarthiERP blocker in its notification.
		found, truncated = _guarded_blocker_walk(_linked_with.collect_deletion_blockers, root_doctype, root_name,
			limit=_linked_with.MAX_LINKED_DOCUMENTS_LISTED)
		if truncated:
			# Past the cap Frappe returns an EMPTY list (linked_with.py:487-519): the graph was not fully inspected,
			# so it cannot be assumed safe. Fail closed: nothing is deleted and no job is queued.
			deletion_guard.refuse()
		if _touches_protected(found):
			deletion_guard.refuse()
	return _guarded_blocker_walk(_linked_with.delete_all_linked_docs, docs, root_doctype, root_name)
