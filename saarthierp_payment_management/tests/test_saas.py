"""SaarthiERP independent application (0.2.0): saas_logic (pure), saas_api guards and visibility (fake Frappe),
static checks of the www page, route rule, endpoints and frontend sources.

Kinds: pure unit, mocked (fake frappe), static. NOT real Frappe / database tests (those are in
tests/integration/it_saas_site.py and run on a site inside a rolled-back transaction).
"""

import ast
import datetime
import inspect
import json
import pathlib
import re
import unittest
from decimal import Decimal

from saarthierp_payment_management import tests  # noqa: F401

import frappe  # the fake module installed by tests/__init__.py

from saarthierp_payment_management import portal, saas_api, saas_logic, saas_query
from saarthierp_payment_management.constants import STATE_DOCTYPE
from saarthierp_payment_management.tests.test_phase16_portal import World
from saarthierp_payment_management.workflow import errors
from saarthierp_payment_management.workflow import states as S

PKG = pathlib.Path(__file__).resolve().parents[1]
APP_JS = [*sorted((PKG / "public" / "js" / "saarthierp_app").glob("*.js")), PKG / "public" / "js" / "saarthierp_app.bundle.js"]
APP_CSS = PKG / "public" / "css" / "saarthierp_app.bundle.css"
WWW_HTML = PKG / "www" / "saarthierp.html"
WWW_PY = PKG / "www" / "saarthierp.py"
NOW = datetime.datetime(2026, 11, 19, 12, 0, 0)


def row(stage, amount=100, currency="INR", posted="2026-11-10", company="A", party="SUP-1", name="PE-1", **kw):
	return {"payment_entry": name, "stage": stage, "creator": kw.pop("creator", "c@x"),
		"last_submitted_on": kw.pop("submitted", "2026-11-10 10:00:00"), "stage_entered_on": kw.pop("entered", None),
		"payment": {"name": name, "paid_amount": amount, "currency": currency, "posting_date": posted, "company": company,
			"party": party, "party_name": kw.pop("party_name", "Supplier One"), "reference_no": kw.pop("ref", None),
			"mode_of_payment": "Bank"}, **kw}


# ---------------------------------------------------------------- pure: input validation

class TestInputValidation(unittest.TestCase):
	def test_paging_is_bounded(self):
		self.assertEqual(saas_logic.paging(-5, 1000), (0, 50))
		self.assertEqual(saas_logic.paging(None, None), (0, 20))
		with self.assertRaises(errors.InvalidInput):
			saas_logic.paging("x", 10)

	def test_search_text_rejects_markup_and_long_input(self):
		self.assertEqual(saas_logic.clean_text("  Acme   Ltd  "), "Acme Ltd")
		self.assertIsNone(saas_logic.clean_text(""))
		for bad in ("<script>", "a" * 81, "x;y{}", 12):
			with self.assertRaises(errors.InvalidInput, msg=bad):
				saas_logic.clean_text(bad)

	def test_dates_and_amounts(self):
		self.assertEqual(saas_logic.clean_date("2026-11-19"), datetime.date(2026, 11, 19))
		with self.assertRaises(errors.InvalidInput):
			saas_logic.clean_date("19/11/2026")
		self.assertEqual(saas_logic.clean_amount("10.005"), Decimal("10.01"))
		for bad in ("-1", "NaN", "Infinity", "1e20", "abc"):
			with self.assertRaises(errors.InvalidInput, msg=bad):
				saas_logic.clean_amount(bad)
		with self.assertRaises(errors.InvalidInput):
			saas_logic.clean_amount("0", positive=True)

	def test_foreign_company_never_trusted(self):
		f = saas_logic.payment_filters({"company": "Other Co"}, ["A"])
		self.assertNotEqual(f["company"], "Other Co")
		self.assertEqual(saas_logic.apply_filters([row(S.PENDING_APPROVAL)], f), [])  # same as "no rows"
		self.assertEqual(saas_logic.payment_filters({"company": "A"}, ["A"])["company"], "A")

	def test_filter_consistency(self):
		with self.assertRaises(errors.InvalidInput):
			saas_logic.payment_filters({"stage": "Bogus"}, ["A"])
		with self.assertRaises(errors.InvalidInput):
			saas_logic.payment_filters({"from_date": "2026-12-01", "to_date": "2026-11-01"}, ["A"])
		with self.assertRaises(errors.InvalidInput):
			saas_logic.payment_filters({"min_amount": "10", "max_amount": "5"}, ["A"])

	def test_sort_spec_whitelisted(self):
		self.assertEqual(saas_logic.sort_spec("name; drop", "sideways"), ("submitted", "desc"))
		self.assertEqual(saas_logic.sort_spec("amount", "ASC"), ("amount", "asc"))

	def test_theme(self):
		self.assertEqual(saas_logic.clean_theme("dark"), "dark")
		with self.assertRaises(errors.InvalidInput):
			saas_logic.clean_theme("neon")


# ---------------------------------------------------------------- pure: metrics, filters, sorting

class TestMetrics(unittest.TestCase):
	def test_counts_and_amounts_per_currency_never_mixed(self):
		rows = [row(S.PENDING_VERIFICATION, 100), row(S.PENDING_APPROVAL, 50), row(S.SUBMITTED, 25, "USD"),
			row(S.REJECTED, 999), row(S.APPROVED, 10)]
		m = saas_logic.overview_metrics(rows, NOW)
		self.assertEqual(m["count"], 5)
		self.assertEqual(m["stage_counts"][S.PENDING_APPROVAL], 1)
		self.assertEqual({t["currency"]: t["amount"] for t in m["totals"]}, {"INR": 160.0, "USD": 25.0})  # rejected excluded
		self.assertEqual(m["primary_currency"], "INR")
		self.assertEqual(m["stage_amounts"][S.REJECTED], {"INR": 999.0})

	def test_waiting_threshold_uses_stage_entry_time(self):
		old = row(S.PENDING_APPROVAL, entered="2026-11-10 09:00:00")
		new = row(S.PENDING_VERIFICATION, entered="2026-11-18 09:00:00")
		done = row(S.APPROVED, entered="2026-10-01 09:00:00")
		self.assertEqual(saas_logic.overview_metrics([old, new, done], NOW)["waiting_over_threshold"], 1)

	def test_trend_is_last_six_months_by_payment_date(self):
		m = saas_logic.overview_metrics([row(S.SUBMITTED, 10, posted="2026-11-02"), row(S.SUBMITTED, 5, posted="2026-06-30"),
			row(S.SUBMITTED, 7, posted="2026-01-01")], NOW)
		months = [t["month"] for t in m["trend"]]
		self.assertEqual(months, ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])
		self.assertEqual(m["trend"][-1]["amounts"], {"INR": 10.0})
		self.assertEqual(m["trend"][0]["amounts"], {"INR": 5.0})

	def test_empty(self):
		m = saas_logic.overview_metrics([], NOW)
		self.assertEqual((m["count"], m["totals"], m["primary_currency"]), (0, [], None))

	def test_filters(self):
		rows = [row(S.PENDING_APPROVAL, 100, name="PE-1", party_name="Acme", posted="2026-11-01"),
			row(S.SUBMITTED, 500, name="PE-2", party="SUP-2", party_name="Zenith", posted="2026-10-01", ref="UTR77"),
			row(S.SUBMITTED, 50, name="PE-3", company="B", posted="2026-11-15")]
		f = lambda **kw: saas_logic.payment_filters(kw, ["A", "B"])
		names = lambda fl: [r["payment_entry"] for r in saas_logic.apply_filters(rows, fl)]
		self.assertEqual(names(f(stage=S.SUBMITTED)), ["PE-2", "PE-3"])
		self.assertEqual(names(f(company="B")), ["PE-3"])
		self.assertEqual(names(f(supplier="zen")), ["PE-2"])
		self.assertEqual(names(f(from_date="2026-11-01", to_date="2026-11-30")), ["PE-1", "PE-3"])
		self.assertEqual(names(f(min_amount="60", max_amount="499")), ["PE-1"])
		self.assertEqual(names(f(search="utr77")), ["PE-2"])

	def test_sorting(self):
		rows = [row(S.SUBMITTED, 5, name="A"), row(S.SUBMITTED, 50, name="B"), row(S.SUBMITTED, 20, name="C")]
		self.assertEqual([r["payment_entry"] for r in saas_logic.sort_rows(rows, "amount", "desc")], ["B", "C", "A"])
		self.assertEqual([r["payment_entry"] for r in saas_logic.sort_rows(rows, "amount", "asc")], ["A", "C", "B"])
		rows[1]["last_submitted_on"] = None
		self.assertEqual(saas_logic.sort_rows(rows, "submitted", "desc")[-1]["payment_entry"], "B")  # missing last

	def test_supplier_summary(self):
		rows = [row(S.PENDING_APPROVAL, 100, posted="2026-11-01"), row(S.SUBMITTED, 50, posted="2026-11-12"),
			row(S.REJECTED, 900), row(S.SUBMITTED, 10, party="SUP-2", party_name="Two")]
		out = {i["supplier"]: i for i in saas_logic.supplier_summary(rows)}
		self.assertEqual(out["SUP-1"]["payments"], 3)
		self.assertEqual(out["SUP-1"]["open"], 1)
		self.assertEqual(out["SUP-1"]["totals"], {"INR": 150.0})
		self.assertEqual(out["SUP-1"]["last_payment_date"], "2026-11-12")


# ---------------------------------------------------------------- pure: draft payment validation

class TestDraftValidation(unittest.TestCase):
	BASE = {"company": "A", "kind": "invoice", "supplier": "SUP-1", "mode_of_payment": "Bank", "posting_date": "2026-11-19",
		"paid_amount": "1000", "allocations": [{"invoice": "PI-1", "allocated_amount": "600"}, {"invoice": "PI-2", "allocated_amount": "300"}]}

	def req(self, **kw):
		return saas_logic.validate_new_payment({**self.BASE, **kw}, ["A"])

	def test_valid_partial_and_multi_invoice(self):
		r = self.req()
		self.assertEqual(r["unallocated"], Decimal("100.00"))
		self.assertEqual([a["invoice"] for a in r["allocations"]], ["PI-1", "PI-2"])

	def test_company_must_be_callers(self):
		with self.assertRaises(errors.InvalidInput):
			self.req(company="B")

	def test_shape_errors(self):
		for kw in ({"kind": "loan"}, {"allocations": []}, {"kind": "advance"}, {"paid_amount": "0"}, {"paid_amount": "-5"},
				{"posting_date": None}, {"supplier": ""}, {"allocations": [{"invoice": "PI-1", "allocated_amount": "1"}] * 2},
				{"allocations": [{"invoice": "PI-1", "allocated_amount": "2000"}]}, {"remarks": "x" * 1001}, {"allocations": "PI-1"}):
			with self.assertRaises(errors.InvalidInput, msg=kw):
				self.req(**kw)

	def test_advance_without_allocations(self):
		r = self.req(kind="advance", allocations=[])
		self.assertEqual(r["unallocated"], Decimal("1000.00"))

	def test_purchase_order_advance_allocations_are_validated_and_bounded(self):
		r = self.req(kind="advance", allocations=[], purchase_order_allocations=[
			{"purchase_order": "PO-1", "allocated_amount": "600"}])
		self.assertEqual(r["purchase_order_allocations"], [{"purchase_order": "PO-1", "allocated_amount": Decimal("600.00")}])
		self.assertEqual(r["unallocated"], Decimal("400.00"))
		orders = {"PO-1": {"supplier": "SUP-1", "company": "A", "docstatus": 1, "currency": "INR",
			"status": "To Receive and Bill", "per_billed": 0, "base_rounded_total": 1000, "advance_paid": 200}}
		saas_logic.check_purchase_order_allocations(r["purchase_order_allocations"], orders, "SUP-1", "A", "INR")
		for change in ({"supplier": "OTHER"}, {"company": "B"}, {"docstatus": 0}, {"currency": "USD"},
				{"status": "Closed"}, {"per_billed": 100}, {"advance_paid": 500}, {"advance_paid": 1000}):
			order = dict(orders["PO-1"])
			order.update(change)
			with self.assertRaises(errors.InvalidInput, msg=change):
				saas_logic.check_purchase_order_allocations(r["purchase_order_allocations"], {"PO-1": order},
					"SUP-1", "A", "INR")
		with self.assertRaises(errors.InvalidInput):
			self.req(kind="invoice", purchase_order_allocations=[{"purchase_order": "PO-1", "allocated_amount": "100"}])

	def test_allocations_checked_against_database_rows(self):
		r = self.req()
		good = {"PI-1": {"supplier": "SUP-1", "company": "A", "docstatus": 1, "outstanding_amount": 600},
			"PI-2": {"supplier": "SUP-1", "company": "A", "docstatus": 1, "outstanding_amount": 400}}
		saas_logic.check_allocations_against_invoices(r["allocations"], good, "SUP-1", "A")
		for name, change in (("PI-1", {"supplier": "OTHER"}), ("PI-1", {"company": "B"}), ("PI-2", {"docstatus": 0}),
				("PI-2", {"outstanding_amount": 100}), ("PI-2", {"outstanding_amount": 0})):
			bad = {k: dict(v) for k, v in good.items()}
			bad[name].update(change)
			with self.assertRaises(errors.InvalidInput, msg=(name, change)):
				saas_logic.check_allocations_against_invoices(r["allocations"], bad, "SUP-1", "A")
		with self.assertRaises(errors.InvalidInput):  # missing / inaccessible
			saas_logic.check_allocations_against_invoices(r["allocations"], {"PI-1": good["PI-1"]}, "SUP-1", "A")

	def test_invoice_payments_use_the_invoice_payable_account(self):
		r = self.req()
		invoices = {"PI-1": {"credit_to": "Creditor for Jobwork - AGPL"},
			"PI-2": {"credit_to": "Creditor for Jobwork - AGPL"}}
		self.assertEqual(saas_logic.invoice_party_account(r["allocations"], invoices), "Creditor for Jobwork - AGPL")
		self.assertIsNone(saas_logic.invoice_party_account([], invoices))

	def test_invoice_allocations_require_a_single_payable_account(self):
		r = self.req()
		with self.assertRaises(errors.InvalidInput):
			saas_logic.invoice_party_account(r["allocations"], {"PI-1": {"credit_to": "Creditors - AGPL"},
				"PI-2": {"credit_to": "Creditor for Jobwork - AGPL"}})
		with self.assertRaises(errors.InvalidInput):
			saas_logic.invoice_party_account(r["allocations"], {"PI-1": {"credit_to": "Creditors - AGPL"},
				"PI-2": {"credit_to": None}})


# ---------------------------------------------------------------- API guards and visibility (fake frappe)

ENDPOINTS = {  # name -> kwargs for a call
	"get_overview": {}, "get_payment_ledger_page": {"payment_entry": "PE-1", "report_type": "general",
		"from_date": "2026-11-01", "to_date": "2026-11-30"},
	"list_payments": {}, "list_drafts": {}, "get_payment_workspace": {"payment_entry": "PE-1"},
	"get_audit_feed": {}, "list_suppliers": {}, "get_supplier": {"supplier": "SUP-1"}, "get_creation_context": {},
	"search_suppliers": {}, "search_extra_link": {"fieldname": "brand"}, "get_supplier_open_items": {"supplier": "SUP-1", "company": "A"}, "create_payment": {"data": "{}"},
	"get_notifications": {}, "mark_notifications_read": {}, "get_roles_overview": {}, "get_settings": {},
}
POST_ONLY = {"create_payment", "mark_notifications_read", "set_theme"}


class SaasWorld(World):
	def setUp(self):
		super().setUp()
		self.p.set(frappe, "defaults", type("D", (), {"get_user_default": staticmethod(lambda k: None),
			"set_user_default": staticmethod(lambda k, v: None)}))


class TestPaymentLedgerReports(SaasWorld):
	def setUp(self):
		super().setUp()

		class Cache:
			def __init__(self):
				self.values = {}
				self.ttl = None

			def get_value(self, key, user=None):
				return self.values.get((key, user))

			def set_value(self, key, value, user=None, expires_in_sec=None):
				self.values[(key, user)] = value
				self.ttl = expires_in_sec

		self.cache = Cache()
		self.p.set(frappe, "cache", lambda: self.cache)

	def test_report_calculation_is_reused_for_pages_and_refreshed_on_request(self):
		self.as_user("creator@example.invalid")
		self.p.set(saas_api.portal, "get_payment", lambda name: {"ok": True, "payment": {"name": name,
			"party_type": "Supplier", "party": "SUP-1", "company": "A"}, "workflow": {"stage": S.APPROVED}})
		self.p.set(saas_api, "_ledger_report_access", lambda _name: True)
		calls = []
		columns = [{"label": "Account", "fieldname": "account", "fieldtype": "Link", "options": "Account"}]
		self.p.set(saas_api, "_general_ledger_report_rows", lambda filters: calls.append(filters) or
			(columns, [{"account": f"Account {i}"} for i in range(3)]))
		args = {"payment_entry": "PE-1", "report_type": "general",
			"from_date": "2026-11-01", "to_date": "2026-11-30"}

		first = saas_api.get_payment_ledger_page(**args, start=0, limit=1)
		second = saas_api.get_payment_ledger_page(**args, start=1, limit=1)
		self.assertEqual(first["items"], [{"account": "Account 0"}])
		self.assertEqual(first["columns"], columns)
		self.assertEqual(second["items"], [{"account": "Account 1"}])
		self.assertEqual(len(calls), 1)
		self.assertEqual(self.cache.ttl, saas_api.LEDGER_REPORT_CACHE_TTL)

		saas_api.get_payment_ledger_page(**args, start=0, limit=1, refresh=1)
		self.assertEqual(len(calls), 2)

	def test_ledger_reports_are_unavailable_before_approval(self):
		self.as_user("creator@example.invalid")
		self.p.set(saas_api.portal, "get_payment", lambda name: {"ok": True, "payment": {"name": name,
			"party_type": "Supplier", "party": "SUP-1", "company": "A"},
			"workflow": {"stage": S.PENDING_APPROVAL}})
		result = saas_api.get_payment_ledger_page(payment_entry="PE-1", report_type="general",
			from_date="2026-11-01", to_date="2026-11-30")
		self.assertFalse(result["ok"])
		self.assertEqual(result["error"]["code"], "NOT_PERMITTED")

	def test_report_access_requires_both_report_role_and_doctype_permission(self):
		report = frappe._dict(disabled=0, ref_doctype="GL Entry", is_permitted=lambda: True)
		self.p.set(frappe, "get_doc", lambda *args: report)
		self.p.set(frappe, "has_permission", lambda doctype, ptype: (doctype, ptype) == ("GL Entry", "report"))
		self.assertTrue(saas_api._ledger_report_access("General Ledger"))
		self.p.set(frappe, "has_permission", lambda *args: False)
		self.assertFalse(saas_api._ledger_report_access("General Ledger"))

	def test_general_ledger_endpoint_returns_a_page_scoped_to_the_open_payment(self):
		self.as_user("creator@example.invalid")
		self.p.set(saas_api.portal, "get_payment", lambda name: {"ok": True, "payment": {"name": name,
			"party_type": "Supplier", "party": "SUP-1", "company": "A"}, "workflow": {"stage": S.APPROVED}})
		self.p.set(saas_api, "_ledger_report_access", lambda _name: True)
		rows = [{"account": f"Account {i}"} for i in range(3)]
		columns = [{"label": "Account", "fieldname": "account", "fieldtype": "Link"}]
		seen = []
		self.p.set(saas_api, "_general_ledger_report_rows", lambda filters: seen.append(filters) or (columns, rows))
		result = saas_api.get_payment_ledger_page(payment_entry="PE-1", report_type="general",
			from_date="2026-11-01", to_date="2026-11-30", start=1, limit=1)
		self.assertTrue(result["ok"])
		self.assertEqual(result["items"], [{"account": "Account 1"}])
		self.assertEqual(result["matching"], 3)
		self.assertTrue(result["has_more"])
		self.assertEqual(result["start"], 1)
		self.assertEqual(result["columns"], columns)
		self.assertEqual(seen, [{"company": "A", "from_date": datetime.date(2026, 11, 1),
			"to_date": datetime.date(2026, 11, 30), "party_type": "Supplier", "party": ["SUP-1"]}])

	def test_supplier_ledger_uses_the_payment_supplier_filter(self):
		self.as_user("creator@example.invalid")
		self.p.set(saas_api.portal, "get_payment", lambda name: {"ok": True, "payment": {"name": name,
			"party_type": "Supplier", "party": "SUP-1", "company": "A"}, "workflow": {"stage": S.APPROVED}})
		self.p.set(saas_api, "_ledger_report_access", lambda _name: True)
		seen = []
		columns = [{"label": "Supplier", "fieldname": "party", "fieldtype": "Link"},
			{"label": "Supplier Group", "fieldname": "supplier_group", "fieldtype": "Link"}]
		self.p.set(saas_api, "_supplier_ledger_report_rows", lambda filters: seen.append(filters)
			or (columns, [{"party": "SUP-1", "supplier_group": "Local"}]))
		result = saas_api.get_payment_ledger_page(payment_entry="PE-1", report_type="supplier",
			from_date="2026-11-01", to_date="2026-11-30")
		self.assertTrue(result["ok"])
		self.assertEqual(result["items"], [{"party": "SUP-1", "supplier_group": "Local"}])
		self.assertEqual(result["columns"], columns)
		self.assertEqual(seen[0]["party"], "SUP-1")


class TestProcurementAssembly(SaasWorld):
	def test_purchase_order_and_receipt_references_are_grouped_by_invoice(self):
		self.p.set(frappe, "get_list", lambda _doctype, **_kwargs: [
			{"name": "PI-2", "bill_no": "B-2"}, {"name": "PI-1", "bill_no": "B-1"}])
		self.p.set(frappe, "get_all", lambda _doctype, **_kwargs: [
			{"parent": "PI-1", "purchase_order": "PO-1", "purchase_receipt": "PR-1"},
			{"parent": "PI-1", "purchase_order": "PO-2", "purchase_receipt": None},
			{"parent": "PI-2", "purchase_order": None, "purchase_receipt": "PR-2"},
		])

		result = saas_api._procurement([
			{"reference_doctype": "Purchase Invoice", "reference_name": "PI-1"},
			{"reference_doctype": "Purchase Invoice", "reference_name": "PI-2"},
		])

		self.assertEqual(result[0]["invoice"], "PI-1")
		self.assertEqual(result[0]["purchase_orders"], ["PO-1", "PO-2"])
		self.assertEqual(result[0]["purchase_receipts"], ["PR-1"])
		self.assertEqual(result[1]["invoice"], "PI-2")
		self.assertEqual(result[1]["purchase_orders"], [])
		self.assertEqual(result[1]["purchase_receipts"], ["PR-2"])


class TestSupplierOpenItems(SaasWorld):
	def test_debit_notes_are_separate_and_purchase_orders_are_paged_on_request(self):
		requests = []
		def get_list(doctype, **kwargs):
			requests.append((doctype, kwargs))
			if doctype == "Purchase Invoice":
				is_return = next((f[2] for f in kwargs["filters"] if f[0] == "is_return"), None)
				if is_return == 0:
					return [{"name": "PI-1"}]
				zero_filter = next((f for f in kwargs["filters"]
					if f[0] == "outstanding_amount" and f[1] == "!="), None)
				debit_notes = [{"name": "DN-1", "outstanding_amount": -25},
					{"name": "DN-ZERO", "outstanding_amount": 0}]
				return [r for r in debit_notes if zero_filter is None or r["outstanding_amount"] != zero_filter[2]]
			if doctype == "Purchase Order":
				return [{"name": "PO-1", "base_grand_total": 100, "base_rounded_total": 110, "advance_paid": 30},
					{"name": "PO-2"}, {"name": "PO-3"}]
			return []

		self.p.set(frappe, "get_list", get_list)
		self.p.set(saas_api, "_paid_invoices", lambda *args: [])
		result = saas_api._open_items("SUP-1", ["A"], purchase_order_start=0, purchase_order_limit=2,
			include_purchase_orders=True)
		self.assertEqual(result["invoices"], [{"name": "PI-1"}])
		self.assertEqual(result["debit_notes"], [{"name": "DN-1", "outstanding_amount": -25}])
		self.assertEqual([r["name"] for r in result["purchase_orders"]], ["PO-1", "PO-2"])
		self.assertEqual(result["purchase_orders"][0]["outstanding_amount"], 80)
		self.assertTrue(result["purchase_orders_has_more"])
		self.assertTrue(result["purchase_orders_available"])
		self.assertEqual(result["purchase_orders_limit"], 2)
		po_request = next(kwargs for doctype, kwargs in requests if doctype == "Purchase Order")
		self.assertEqual(po_request["start"], 0)
		self.assertEqual(po_request["limit_page_length"], 3)
		invoice_filters = [kwargs["filters"] for doctype, kwargs in requests if doctype == "Purchase Invoice"]
		self.assertTrue(any(any(f[0] == "is_return" and f[2] == 0 for f in filters) for filters in invoice_filters))
		self.assertTrue(any(any(f[0] == "is_return" and f[2] == 1 for f in filters) for filters in invoice_filters))
		debit_note_filters = next(filters for filters in invoice_filters
			if any(f[0] == "is_return" and f[2] == 1 for f in filters))
		self.assertIn(["outstanding_amount", "!=", 0], debit_note_filters)

	def test_purchase_orders_are_not_queried_when_not_requested(self):
		requested = []
		self.p.set(frappe, "get_list", lambda doctype, **kwargs: requested.append(doctype) or [])
		self.p.set(saas_api, "_paid_invoices", lambda *args: [])
		result = saas_api._open_items("SUP-1", ["A"])
		self.assertNotIn("Purchase Order", requested)
		self.assertFalse(result["purchase_orders_available"])


class TestGuards(SaasWorld):
	def test_every_endpoint_refuses_users_outside_the_application(self):
		for u in ("Guest", "sysman@example.invalid", "website@example.invalid", "disabled@example.invalid",
				"admin.like@example.invalid"):
			self.as_user(u)
			for name, kw in ENDPOINTS.items():
				frappe.local.response.pop("http_status_code", None)
				self.assert_denied(getattr(saas_api, name)(**kw))
			self.assert_denied(saas_api.get_app_session())
			self.assert_denied(saas_api.set_theme("dark"))

	def test_administrator_has_full_session_and_admin_endpoints(self):
		self.as_user("Administrator")
		sess = saas_api.get_app_session()
		self.assertTrue(sess["ok"])
		self.assertTrue({"overview", "new", "verification", "approval", "roles", "settings"} <= {n["id"] for n in sess["nav"]})
		self.assertTrue(saas_api.get_roles_overview()["ok"])
		self.assertTrue(saas_api.get_settings()["ok"])

	def test_role_specific_endpoints(self):
		self.as_user("verifier@example.invalid")
		for name in ("get_creation_context", "search_suppliers", "search_extra_link", "create_payment", "list_drafts", "get_roles_overview", "get_settings"):
			self.assert_denied(getattr(saas_api, name)(**ENDPOINTS[name]))
		self.as_user("super@example.invalid")  # role administration only, no payment data
		for name in ("get_overview", "list_payments", "get_payment_workspace", "get_audit_feed", "list_suppliers", "create_payment"):
			self.assert_denied(getattr(saas_api, name)(**ENDPOINTS[name]))
		self.assertTrue(saas_api.get_settings()["ok"])
		self.as_user("creator@example.invalid")  # a Creator-only user cannot open the verifier / approver queues
		self.assert_denied(saas_api.list_payments(view="verification"))
		self.assert_denied(saas_api.list_payments(view="approval"))

	def test_public_signatures_hide_injected_arguments(self):
		for name in [*ENDPOINTS, "get_app_session", "set_theme"]:
			params = inspect.signature(getattr(saas_api, name)).parameters
			self.assertNotIn("descriptor", params, name)
			self.assertNotIn("roles", params, name)
		self.assertEqual(list(inspect.signature(saas_api.get_payment_workspace).parameters), ["payment_entry"])

	def test_whitelisting_methods_and_no_guest(self):
		w = {k: v for k, v in frappe._whitelisted.items() if k in set(ENDPOINTS) | {"get_app_session", "set_theme"}}
		self.assertEqual(set(w), set(ENDPOINTS) | {"get_app_session", "set_theme"})
		for name, meta in w.items():
			self.assertFalse(meta["allow_guest"], name)
			self.assertEqual(meta["methods"], ["POST"] if name in POST_ONLY else ["GET"], name)

	def test_invalid_input_is_structured(self):
		self.as_user("approver@example.invalid")
		r = saas_api.list_payments(view="bogus")
		self.assertEqual((r["ok"], r["error"]["code"]), (False, "INVALID_INPUT"))
		self.assertEqual(frappe.local.response["http_status_code"], 400)
		self.as_user("creator@example.invalid")
		r = saas_api.create_payment(data="{not json")
		self.assertEqual(r["error"]["code"], "INVALID_INPUT")


class TestNotificationOwnership(SaasWorld):
	"""Notifications are read and marked only for the session user. (0.2.0-rc.3: the former _visible tests moved to
	TestServerSidePaging plus the real-SQL checks in tests/integration/it_saas_site.py.)"""

	def setUp(self):
		super().setUp()
		self.calls = []
		self.states = [
			{"payment_entry": "PE-1", "company": "A", "stage": S.PENDING_APPROVAL, "creator": "creator@example.invalid", "snapshot_hash": "h",
				"last_idempotency_key": "k" * 16, "submission_error": None, "cycle_editors": "[]", "last_request_hash": "r", "last_actor": "x"},
			{"payment_entry": "PE-2", "company": "A", "stage": S.SUBMITTED, "creator": "someone@example.invalid"},
		]
		real_get_all = frappe.get_all

		def get_all(doctype, filters=None, fields=None, **kw):
			self.calls.append((doctype, filters))
			if doctype == STATE_DOCTYPE:
				return [frappe._dict(s) for s in self.states]
			return real_get_all(doctype, filters=filters, fields=fields, **kw)

		self.p.set(frappe, "get_all", get_all)
		self.headers = {"PE-1": {"name": "PE-1", "company": "A", "paid_amount": 10, "paid_from_account_currency": "INR", "party": "S"}}

		def get_list(doctype, filters=None, fields=None, **kw):
			if doctype == "Payment Entry":
				names = filters[0][2]
				return [frappe._dict(self.headers[n]) for n in names if n in self.headers]
			return []

		self.p.set(frappe, "get_list", get_list)
		for u in ("creator@example.invalid", "approver@example.invalid"):
			frappe._user_permissions.append({"user": u, "allow": "Company", "for_value": "A", "applicable_for": None,
				"apply_to_all_doctypes": 1})

	def tearDown(self):
		frappe._user_permissions[:] = [p for p in frappe._user_permissions if p["user"] not in ("creator@example.invalid", "approver@example.invalid")]

	def test_notifications_only_own(self):
		self.as_user("approver@example.invalid")
		marked = []
		import sys
		import types

		mod = types.ModuleType("frappe.desk.doctype.notification_log.notification_log")
		mod.mark_as_read = marked.append
		saved = sys.modules.get(mod.__name__)
		sys.modules[mod.__name__] = mod
		try:
			r = saas_api.mark_notifications_read(names=json.dumps(["N-1", "N-2"]))
		finally:
			if saved is None:
				sys.modules.pop(mod.__name__, None)
			else:
				sys.modules[mod.__name__] = saved
		self.assertTrue(r["ok"])
		nl = next(f for d, f in self.calls if d == "Notification Log")
		self.assertEqual(nl["for_user"], "approver@example.invalid")  # names are re-read under the caller's ownership


# ---------------------------------------------------------------- static: page, route, frontend sources

class TestStaticFrontend(unittest.TestCase):
	def test_route_rule_and_apps_entry(self):
		tree = ast.parse((PKG / "hooks.py").read_text())
		rules = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "website_route_rules")
		self.assertEqual(ast.literal_eval(rules.value), [
			{"from_route": "/payment-management", "to_route": "saarthierp"},
			{"from_route": "/payment-management/<path:app_path>", "to_route": "saarthierp"},
			{"from_route": "/saarthierp/<path:app_path>", "to_route": "saarthierp"},
		])

	def test_www_page_is_standalone_and_uncached(self):
		html = WWW_HTML.read_text()
		self.assertIn("</body>", html)  # Frappe serves it as a full document: no website or Desk chrome
		self.assertNotIn("{% extends", html)
		self.assertIn('<meta name="csrf-token" id="sx-csrf" content="{{ csrf_token }}">', html)
		self.assertIn("include_script('saarthierp_app.bundle.js')", html)
		self.assertIn("include_style('saarthierp_app.bundle.css')", html)
		self.assertNotIn("/desk", html)
		py = ast.parse(WWW_PY.read_text())
		assigns = {n.targets[0].id: ast.literal_eval(n.value) for n in py.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
		self.assertEqual(assigns.get("no_cache"), 1)
		self.assertEqual(assigns.get("sitemap"), 0)

	def test_boot_payload_carries_no_data(self):
		src = WWW_PY.read_text()
		keys = set(re.findall(r'"(\w+)":', src))
		self.assertEqual(keys, {"is_guest", "has_access", "theme"})

	def test_frontend_never_builds_html_from_strings(self):
		for path in APP_JS:
			text = path.read_text()
			for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", ".html("):
				self.assertNotIn(sink, text, f"{sink} in {path.name}")

	def test_frontend_calls_only_existing_whitelisted_endpoints(self):
		names = set()
		for path in APP_JS:
			names |= set(re.findall(r'APP_API \+ "(\w+)"', path.read_text()))
			for m in re.findall(r'endpoint: "(\w+)"', path.read_text()):
				names.add("api." + m)
		from saarthierp_payment_management import api

		for n in names:
			if n.startswith("api."):
				self.assertTrue(hasattr(api, n[4:]), n)
			else:
				self.assertIn(n, frappe._whitelisted, n)
				self.assertTrue(hasattr(saas_api, n), n)
		self.assertGreaterEqual(len(names), 16)

	def test_design_tokens_only(self):
		css = APP_CSS.read_text()
		end = css.index("}", css.index('[data-theme="dark"] {'))
		self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", css[end:]), [], "colours outside the token blocks")
		for token in ("--sx-bg", "--sx-surface", "--sx-primary", "--sx-accent", "--sx-success", "--sx-warning", "--sx-danger"):
			self.assertEqual(css.count(token + ":"), 2, token)  # defined for light and dark

	def test_no_desk_or_erpnext_styling_dependency(self):
		html = WWW_HTML.read_text()
		self.assertNotIn("desk.bundle", html)
		self.assertNotIn("website.bundle", html)
		self.assertNotIn("frappe-web", html)

	def test_no_email_or_messaging_and_no_financial_switch(self):
		for path in [PKG / "saas_api.py", PKG / "saas_logic.py", WWW_PY, *APP_JS]:
			text = path.read_text()
			for call in ("sendmail(", "send_email(", "send_sms(", "make_email", "import whatsapp", "from whatsapp"):
				self.assertNotIn(call, text.lower(), f"{call} in {path.name}")
			self.assertNotIn("saarthierp_payments_financial_writes\"]", text)
		tree = ast.parse((PKG / "saas_api.py").read_text())
		for node in ast.walk(tree):  # code only (the docstring names these to say they are not used)
			if isinstance(node, ast.keyword):
				self.assertNotEqual(node.arg, "ignore_permissions")
			if isinstance(node, ast.Attribute):
				self.assertNotIn(node.attr, ("submit", "sql", "db_set", "delete_doc"), node.attr)
				if node.attr == "set_value":
					self.assertEqual(ast.unparse(node.value), "frappe.cache()", "only cache writes are allowed in saas_api")


class TestSiteMandatoryFields(unittest.TestCase):
	"""Found by the real-site integration run: a site may make custom Payment Entry fields mandatory. The form collects
	exactly those fields; the server accepts nothing else (no docstatus or other field injection)."""

	SPECS = [{"fieldname": "brand", "label": "Brand", "fieldtype": "Select", "options": ["A", "B"]},
		{"fieldname": "cheque_submission_date", "label": "Cheque Submission Date", "fieldtype": "Date"},
		{"fieldname": "units", "label": "Units", "fieldtype": "Int"}]

	def test_valid_values_are_typed(self):
		out = saas_logic.validate_extra({"brand": "B", "cheque_submission_date": "2026-11-19", "units": "3"}, self.SPECS)
		self.assertEqual(out, {"brand": "B", "cheque_submission_date": datetime.date(2026, 11, 19), "units": 3})

	def test_missing_fields_are_listed_by_label(self):
		with self.assertRaises(errors.InvalidInput) as ctx:
			saas_logic.validate_extra({"brand": "A"}, self.SPECS)
		self.assertIn("Cheque Submission Date", ctx.exception.what)
		self.assertIn("Units", ctx.exception.what)

	def test_only_declared_fields_are_accepted(self):
		for forged in ({"docstatus": 1}, {"owner": "x"}, {"paid_amount": 1}):
			with self.assertRaises(errors.InvalidInput):
				saas_logic.validate_extra({"brand": "A", "cheque_submission_date": "2026-11-19", "units": 1, **forged}, self.SPECS)

	def test_bad_values(self):
		for bad in ({"brand": "Z"}, {"cheque_submission_date": "19-11-2026"}, {"units": "many"}):
			with self.assertRaises(errors.InvalidInput, msg=bad):
				saas_logic.validate_extra({"brand": "A", "cheque_submission_date": "2026-11-19", "units": 1, **bad}, self.SPECS)
		with self.assertRaises(errors.InvalidInput):
			saas_logic.validate_extra("not a dict", self.SPECS)

	def test_no_specs_no_extras(self):
		self.assertEqual(saas_logic.validate_extra(None, []), {})
		with self.assertRaises(errors.InvalidInput):
			saas_logic.validate_extra({"anything": 1}, [])

	def test_favouring_name_field_is_detected_from_payment_entry_meta(self):
		original = frappe.get_meta

		class Meta:
			def get_field(self, fieldname):
				return {"fieldname": fieldname, "label": "Favouring Name", "reqd": 0} if fieldname == "favouring_name" else None

		frappe.get_meta = lambda _doctype: Meta()
		try:
			self.assertEqual(saas_api._favouring_name_field(),
				{"fieldname": "favouring_name", "label": "Favouring Name", "required": False})
			self.assertIn("favouring_name", portal._list_fields())
			self.assertIn("favouring_name", saas_query._payment_fields())
		finally:
			frappe.get_meta = original


class TestRc2Fixes(SaasWorld):
	"""0.2.0-rc.2 fixes found by the real-browser run: CSRF token generation for application-only sessions, and the
	post-login landing hook."""

	def test_page_generates_the_session_csrf_token(self):
		src = WWW_PY.read_text()
		self.assertIn("frappe.sessions.get_csrf_token()", src)
		self.assertIn("if not is_guest:", src)

	def test_landing_only_for_admitted_users(self):
		from saarthierp_payment_management import landing

		self.assertEqual(landing.home_page_for("creator@example.invalid"), "payment-management")
		self.assertEqual(landing.home_page_for("verifier@example.invalid"), "payment-management")
		self.assertEqual(landing.home_page_for("approver@example.invalid"), "payment-management")
		self.assertEqual(landing.home_page_for("super@example.invalid"), "payment-management")
		self.assertEqual(landing.home_page_for("Administrator"), "payment-management")
		for u in ("Guest", None, "admin.like@example.invalid", "sysman@example.invalid", "website@example.invalid",
			"disabled@example.invalid"):
			self.assertIsNone(landing.home_page_for(u), u)

	def test_landing_never_raises(self):
		from saarthierp_payment_management import access, landing

		self.p.set(access, "current_access", lambda u=None: 1 / 0)
		self.assertIsNone(landing.home_page_for("approver@example.invalid"))

	def test_landing_hook_registered(self):
		tree = ast.parse((PKG / "hooks.py").read_text())
		node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "get_website_user_home_page")
		self.assertEqual(ast.literal_eval(node.value), "saarthierp_payment_management.landing.home_page_for")


class TestLoginLanding(SaasWorld):
	def test_login_sets_absolute_home_for_admitted_users_only(self):
		from saarthierp_payment_management import landing

		self.p.set(frappe.local, "flags", frappe._dict())  # real Frappe: frappe.local.flags is per request

		for user, expected in (("approver@example.invalid", "/payment-management"),
			("Administrator", "/payment-management"), ("sysman@example.invalid", None)):
			frappe.local.flags.pop("home_page", None)
			landing.on_session_creation(type("LM", (), {"user": user})())
			self.assertEqual(frappe.local.flags.get("home_page"), expected, user)
		frappe.local.flags.pop("home_page", None)
		landing.on_session_creation(None)  # never raises
		self.assertIsNone(frappe.local.flags.get("home_page"))

	def test_hook_registered(self):
		tree = ast.parse((PKG / "hooks.py").read_text())
		node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "on_session_creation")
		self.assertEqual(ast.literal_eval(node.value), ["saarthierp_payment_management.landing.on_session_creation"])


class TestRemarksPreserved(unittest.TestCase):
	def test_user_remarks_are_marked_custom(self):
		"""ERPNext's Payment Entry.set_remarks() overwrites remarks unless custom_remarks is set (found on the real site:
		remarks entered in the application were silently replaced by a generated summary)."""
		src = (PKG / "saas_api.py").read_text()
		self.assertIn('if req["remarks"]:', src)
		self.assertIn("doc.custom_remarks = 1", src)
		self.assertLess(src.index("doc.custom_remarks = 1"), src.index("doc.insert()"))



class TestServerSidePaging(unittest.TestCase):
	"""0.2.0-rc.3: complete history via SQL paging and aggregation; no record window."""

	def test_no_record_window_remains(self):
		for path in (PKG / "saas_api.py", PKG / "saas_query.py"):
			src = path.read_text()
			self.assertNotIn("VISIBLE_CAP", src)
			self.assertNotIn("_visible(", src)
		for path in APP_JS:
			self.assertNotIn("2,000", path.read_text(), path.name)

	def test_every_query_is_permission_scoped(self):
		src = (PKG / "saas_query.py").read_text()
		tree = ast.parse(src)
		for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("page", "stage_groups", "waiting_count",
				"month_groups", "supplier_groups", "count")]:
			calls = [c.func.id for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)]
			self.assertIn("scope", calls, fn.name)
		scope = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "scope")
		text = ast.get_source_segment(src, scope)
		self.assertIn("permissions.query_conditions(user, STATE_DOCTYPE)", text)
		self.assertIn('cond.strip() == "1=0"', text)  # fail closed

	def test_like_escaping(self):
		from saarthierp_payment_management import saas_query

		self.assertEqual(saas_query.like_value("50%_off\\x"), "%50\\%\\_off\\\\x%")

	def test_metrics_from_groups(self):
		groups = [{"stage": S.PENDING_APPROVAL, "currency": "INR", "n": 2, "total": 300}, {"stage": S.SUBMITTED, "currency": "USD", "n": 1, "total": 50},
			{"stage": S.REJECTED, "currency": "INR", "n": 4, "total": 900}]
		months = [{"y": 2026, "m": 11, "currency": "INR", "total": 300}, {"y": 2025, "m": 1, "currency": "INR", "total": 7}]
		m = saas_logic.metrics_from_groups(groups, 3, months, NOW)
		self.assertEqual(m["count"], 7)
		self.assertEqual(m["stage_counts"][S.REJECTED], 4)
		self.assertEqual({t["currency"]: t["amount"] for t in m["totals"]}, {"INR": 300.0, "USD": 50.0})
		self.assertEqual(m["waiting_over_threshold"], 3)
		self.assertEqual(m["trend"][-1], {"month": "2026-11", "amounts": {"INR": 300.0}})
		self.assertEqual(len(m["trend"]), 6)  # months outside the window are ignored
		self.assertEqual(saas_logic.trend_start(datetime.date(2026, 11, 19)), datetime.date(2026, 6, 1))


class TestStrictCsp(unittest.TestCase):
	def test_policy_is_strict(self):
		src = WWW_PY.read_text()
		policy = src[src.index("CSP = ("):src.index(")", src.index("CSP = ("))]
		for bad in ("unsafe-inline", "unsafe-eval", "*", "http:", "https:"):
			self.assertNotIn(bad, policy)
		for directive in ("default-src 'self'", "script-src 'self'", "style-src 'self'", "object-src 'none'", "frame-ancestors 'self'", "base-uri 'self'"):
			self.assertIn(directive, policy)
		self.assertIn('frappe.local.response_headers.set("Content-Security-Policy", CSP)', src)

	def test_page_has_no_inline_script_or_style(self):
		html = WWW_HTML.read_text()
		self.assertNotIn("<style", html)
		self.assertNotIn("<!-- csrf_token -->", html)  # Frappe would inject an inline script there
		for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S):
			attrs, body = m.group(1), m.group(2).strip()
			self.assertTrue("src=" in attrs or 'type="application/json"' in attrs or body.startswith("{{ include_script"), m.group(0)[:80])
		self.assertNotRegex(html, r"\son[a-z]+=")

	def test_components_never_set_style_attributes(self):
		for path in APP_JS:
			self.assertNotIn('setAttribute("style"', path.read_text(), path.name)
		self.assertIn("el.style.cssText = v", (PKG / "public" / "js" / "saarthierp_app" / "core.js").read_text())


class TestProductionFixes(SaasWorld):
	def test_ensure_roles_fixes_desk_access_zero(self):
		from saarthierp_payment_management import setup as app_setup
		from saarthierp_payment_management.constants import ALL_ROLES

		saved = []

		class FakeRoleDoc:
			def __init__(self, name):
				self.name = name
				self.desk_access = 0

			def save(self, ignore_permissions=False):
				saved.append((self.name, self.desk_access, ignore_permissions))

		self.p.set(frappe.db, "exists", lambda dt, name=None: dt == "Role" and name in ALL_ROLES)
		self.p.set(frappe.db, "get_value", lambda dt, name, field, **kw: 0 if dt == "Role" and field == "desk_access" else None)
		self.p.set(frappe, "get_doc", lambda dt, name=None: FakeRoleDoc(name))
		self.assertEqual(app_setup.ensure_roles(), [])
		self.assertEqual(len(saved), len(ALL_ROLES))
		self.assertTrue(all(desk == 1 and ign for _n, desk, ign in saved))

	def test_search_extra_link_only_allows_declared_mandatory_link_fields(self):
		self.as_user("creator@example.invalid")
		self.p.set(saas_api, "_extra_fields", lambda: ([{"fieldname": "brand", "label": "Brand", "fieldtype": "Link", "link_doctype": "Brand"}], []))
		self.p.set(frappe, "get_list", lambda dt, filters=None, **kw: ["Brand Z"] if dt == "Brand" else [])
		res = saas_api.search_extra_link(fieldname="brand", query="Z")
		self.assertEqual(res, {"ok": True, "items": ["Brand Z"]})
		bad = saas_api.search_extra_link(fieldname="user", query="a")
		self.assertFalse(bad["ok"])
		self.assertEqual(bad["error"]["code"], "INVALID_INPUT")


class TestPrintFormatAndPaidInvoiceAging(SaasWorld):
	def test_paid_invoices_formatting_aging_and_limit(self):
		invoices = [
			{"name": "PI-RET", "is_return": 1, "bill_date": "2026-11-01", "posting_date": "2026-11-02", "grand_total": -100, "currency": "INR"},
			{"name": "PI-1", "is_return": 0, "bill_date": "2026-10-01", "posting_date": "2026-10-03", "grand_total": 1000, "currency": "INR"},
			{"name": "PI-2", "is_return": 0, "bill_date": None, "posting_date": "2026-10-10", "grand_total": 2000, "currency": "INR"},
			{"name": "PI-3", "is_return": 0, "bill_date": "2026-10-15", "posting_date": "2026-10-16", "grand_total": 3000, "currency": "INR"},
			{"name": "PI-4", "is_return": 0, "bill_date": "2026-10-20", "posting_date": "2026-10-21", "grand_total": 4000, "currency": "INR"},
			{"name": "PI-5", "is_return": 0, "bill_date": "2026-10-25", "posting_date": "2026-10-25", "grand_total": 5000, "currency": "INR"},
			{"name": "PI-6", "is_return": 0, "bill_date": "2026-11-01", "posting_date": "2026-11-02", "grand_total": 6000, "currency": "INR", "is_paid": 1},
		]
		refs = [
			{"parent": "PE-1", "reference_name": "PI-1"},
			{"parent": "PE-2", "reference_name": "PI-2"},
			{"parent": "PE-3", "reference_name": "PI-3"},
			{"parent": "PE-4", "reference_name": "PI-4"},
			{"parent": "PE-5", "reference_name": "PI-5"},
		]
		pes = {
			"PE-1": {"name": "PE-1", "posting_date": "2026-10-11"},
			"PE-2": {"name": "PE-2", "posting_date": "2026-10-25"},
			"PE-3": {"name": "PE-3", "posting_date": "2026-10-30"},
			"PE-4": {"name": "PE-4", "posting_date": "2026-11-05"},
			"PE-5": {"name": "PE-5", "posting_date": "2026-11-10"},
		}
		rows = saas_logic.format_paid_invoices(invoices, refs, pes, limit=5)
		self.assertEqual(len(rows), 5)
		self.assertNotIn("PI-RET", [r["name"] for r in rows])
		self.assertEqual(rows[0]["name"], "PI-5")
		self.assertEqual(rows[0]["aging_days"], 16)
		self.assertEqual(rows[1]["name"], "PI-4")
		self.assertEqual(rows[1]["aging_days"], 16)
		self.assertEqual(rows[2]["name"], "PI-6")  # fallback to is_paid posting_date 2026-11-02 -> aging 1 day
		self.assertEqual(rows[2]["aging_days"], 1)

	def test_default_print_format_admin_only(self):
		saved = {}
		self.p.set(frappe, "get_all", lambda dt, **kw: ["SARASWAT CO-OPERATIVE BANK"] if dt == "Print Format" else [])
		self.p.set(frappe, "defaults", type("D", (), {
			"get_user_default": staticmethod(lambda k: None),
			"set_user_default": staticmethod(lambda k, v: None),
			"get_global_default": staticmethod(lambda k: saved.get(k)),
			"set_global_default": staticmethod(lambda k, v: saved.__setitem__(k, v)),
		}))

		self.as_user("super@example.invalid")
		s = saas_api.get_settings()
		self.assertFalse(s["print_config"]["can_edit"])
		denied = saas_api.set_default_print_format(print_format="SARASWAT CO-OPERATIVE BANK")
		self.assertFalse(denied["ok"])
		self.assertEqual(denied["error"]["code"], "NOT_PERMITTED")

		self.as_user("Administrator")
		s2 = saas_api.get_settings()
		self.assertTrue(s2["print_config"]["can_edit"])
		self.assertIn("SARASWAT CO-OPERATIVE BANK", s2["print_config"]["print_formats"])
		res = saas_api.set_default_print_format(print_format="SARASWAT CO-OPERATIVE BANK")
		self.assertTrue(res["ok"])
		self.assertEqual(res["default_print_format"], "SARASWAT CO-OPERATIVE BANK")
		self.assertEqual(saas_api.get_settings()["print_config"]["default_print_format"], "SARASWAT CO-OPERATIVE BANK")

		bad = saas_api.set_default_print_format(print_format="No Such Format")
		self.assertFalse(bad["ok"])
		self.assertEqual(bad["error"]["code"], "INVALID_INPUT")

	def test_can_print_only_after_approval(self):
		from saarthierp_payment_management import portal

		self.as_user("verifier@example.invalid")
		self.p.set(saas_api.saas_query, "page", lambda *a, **k: ([], 0))
		self.p.set(saas_api, "_open_items", lambda *a: {"invoices": [], "advances": [], "paid_invoices": []})
		self.p.set(saas_api, "_procurement", lambda *a: [])
		self.p.set(frappe, "get_all", lambda dt, **kw: ["Payment entry"] if dt == "Print Format" else [])

		for stage, expected in (("Draft", False), ("Pending Verification", False), ("Returned by Verifier", False),
				("Pending Approval", False), ("Approved", True), ("Submitted", True),
				("Accounting Submission Failed", True), ("Rejected by Approver", False)):
			self.p.set(portal, "get_payment", lambda n, st=stage: {"ok": True, "payment": {"name": n, "party": "S",
				"company": "A", "owner": "c@x", "references": []}, "workflow": {"stage": st}, "events": []})
			res = saas_api.get_payment_workspace("PE-1")
			self.assertEqual(res["can_print"], expected, stage)
			self.assertEqual(res["default_print_format"], "Standard")

	def test_invoice_and_order_files_are_limited_to_readable_references(self):
		from saarthierp_payment_management import portal

		self.as_user("verifier@example.invalid")
		self.p.set(saas_api.saas_query, "page", lambda *a, **k: ([], 0))
		self.p.set(saas_api, "_open_items", lambda *a: {"invoices": [], "advances": []})
		self.p.set(saas_api, "_procurement", lambda *a: [])
		self.p.set(frappe, "has_permission", lambda doctype, ptype: doctype in ("Purchase Order", "Purchase Invoice")
			and ptype == "read")
		self.p.set(portal, "get_payment", lambda _name: {"ok": True,
			"payment": {"name": "PE-1", "party": "SUP-1", "company": "A", "owner": "c@x",
				"references": [{"reference_doctype": "Purchase Order", "reference_name": "PO-1"},
					{"reference_doctype": "Purchase Order", "reference_name": "PO-2"},
					{"reference_doctype": "Purchase Invoice", "reference_name": "PI-1"},
					{"reference_doctype": "Purchase Invoice", "reference_name": "PI-2"}]},
			"workflow": {"stage": "Pending Verification"}, "events": []})
		document_queries = []
		self.p.set(frappe, "get_list", lambda doctype, **kw: document_queries.append((doctype, kw)) or
			([{"name": "PO-1" if doctype == "Purchase Order" else "PI-1"}]
				if doctype in ("Purchase Order", "Purchase Invoice") else []))

		def get_all(doctype, **kw):
			if doctype == "Print Format":
				return []
			if doctype == "File" and kw["filters"]["attached_to_doctype"] in ("Purchase Order", "Purchase Invoice"):
				doc = kw["filters"]["attached_to_doctype"]
				doc_name = "PO-1" if doc == "Purchase Order" else "PI-1"
				self.assertEqual(kw["filters"]["attached_to_name"], ["in", [doc_name]])
				return [{"name": f"FILE-{doc}", "file_name": f"{doc}.pdf", "file_url": f"/private/files/{doc}.pdf",
					"attached_to_name": doc_name}]
			return []
		self.p.set(frappe, "get_all", get_all)

		result = saas_api.get_payment_workspace("PE-1")
		self.assertEqual(document_queries[0][1]["filters"]["name"], ["in", ["PO-1", "PO-2"]])
		self.assertEqual(document_queries[1][1]["filters"]["name"], ["in", ["PI-1", "PI-2"]])
		self.assertEqual(result["purchase_order_attachments"][0]["purchase_order"], "PO-1")
		self.assertEqual([f["name"] for f in result["purchase_order_attachments"]], ["FILE-Purchase Order"])
		self.assertEqual(result["purchase_invoice_attachments"][0]["purchase_invoice"], "PI-1")
		self.assertEqual([f["name"] for f in result["purchase_invoice_attachments"]], ["FILE-Purchase Invoice"])
		self.p.set(frappe, "has_permission", lambda *_a, **_kw: False)
		without_po_read = saas_api.get_payment_workspace("PE-1")
		self.assertEqual(without_po_read["purchase_order_attachments"], [])
		self.assertEqual(without_po_read["purchase_invoice_attachments"], [])
		self.assertEqual(len(document_queries), 2)
