"""Pure logic for the SaarthiERP SaaS application API (saas_api.py). No frappe import, so it is unit-tested directly.

Input validation, filter normalisation, metric aggregation and payment-allocation checks. Nothing here decides who
may see what: visibility is applied by saas_api through the workflow engine rules and permission-scoped Frappe reads
BEFORE any row reaches these functions.
"""

import datetime
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from saarthierp_payment_management.workflow import errors
from saarthierp_payment_management.workflow import states as S

PAGE_MAX = 50
SEARCH_MAX = 80
NAME_MAX = 140
WAITING_DAYS = 3  # "waiting longer than N days" metric (an explicit, labelled threshold, not an ERPNext due date)
TREND_MONTHS = 6
SORT_FIELDS = {"submitted": "last_submitted_on", "posting_date": "posting_date", "amount": "paid_amount",
	"updated": "modified", "supplier": "party_name"}
OPEN_STAGES = (S.PENDING_VERIFICATION, S.PENDING_APPROVAL, S.RETURNED, S.SUBMISSION_FAILED, S.APPROVED)
WAITING_STAGES = (S.PENDING_VERIFICATION, S.PENDING_APPROVAL)
THEMES = ("light", "dark", "system")
_SEARCH_OK = re.compile(r"^[\w\s\-./&,()@#:']*$", re.UNICODE)


# ---------------------------------------------------------------- input

def paging(start, limit, default=20):
	try:
		start, limit = int(start or 0), int(limit or default)
	except (TypeError, ValueError):
		raise errors.InvalidInput("Paging values must be numbers.") from None
	return max(0, start), max(1, min(limit, PAGE_MAX))


def clean_text(value, field="search", max_len=SEARCH_MAX):
	"""Optional free text used only as a LIKE filter value (always passed as a bound parameter by Frappe)."""
	if value in (None, ""):
		return None
	if not isinstance(value, str):
		raise errors.InvalidInput(f"Invalid {field}.")
	value = " ".join(value.split())
	if len(value) > max_len or not _SEARCH_OK.match(value):
		raise errors.InvalidInput(f"Invalid {field}.", action="Use letters, numbers and common punctuation only.")
	return value or None


def clean_name(value, field="document"):
	"""A document name supplied by the client: a non-empty string of bounded length. Existence and access are always
	checked separately by permission-scoped reads (missing and inaccessible look identical)."""
	if not isinstance(value, str) or not value.strip() or len(value) > NAME_MAX:
		raise errors.InvalidInput(f"Invalid {field}.")
	return value.strip()


def clean_date(value, field="date"):
	if value in (None, ""):
		return None
	if isinstance(value, datetime.date):
		return value if not isinstance(value, datetime.datetime) else value.date()
	try:
		return datetime.date.fromisoformat(str(value)[:10])
	except ValueError:
		raise errors.InvalidInput(f"Invalid {field}.", action="Use the format YYYY-MM-DD.") from None


def clean_amount(value, field="amount", allow_none=True, positive=False):
	if value in (None, ""):
		if allow_none:
			return None
		raise errors.InvalidInput(f"{field.capitalize()} is required.")
	try:
		amount = Decimal(str(value))
	except (InvalidOperation, ValueError):
		raise errors.InvalidInput(f"Invalid {field}.") from None
	if not amount.is_finite() or amount < 0 or (positive and amount <= 0) or amount > Decimal("1e15"):
		raise errors.InvalidInput(f"Invalid {field}.", action="Enter a positive amount.")
	return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def payment_filters(raw: dict, allowed_companies) -> dict:
	"""Normalise list filters. Company must be one of the caller's companies (never trusted from the client)."""
	raw = raw or {}
	out = {
		"company": None, "stage": None, "supplier": clean_text(raw.get("supplier"), "supplier", NAME_MAX),
		"from_date": clean_date(raw.get("from_date"), "from date"), "to_date": clean_date(raw.get("to_date"), "to date"),
		"min_amount": clean_amount(raw.get("min_amount"), "minimum amount"),
		"max_amount": clean_amount(raw.get("max_amount"), "maximum amount"),
		"search": clean_text(raw.get("search")),
	}
	company = raw.get("company")
	if company:
		if company not in set(allowed_companies):
			# Same answer as "no rows": an unknown or foreign company is never confirmed to exist.
			out["company"] = "\x00none"
		else:
			out["company"] = company
	stage = raw.get("stage")
	if stage:
		if stage not in S.ALL_STATES:
			raise errors.InvalidInput("Unknown workflow stage.", action="Choose a stage from the list.")
		out["stage"] = stage
	if out["from_date"] and out["to_date"] and out["from_date"] > out["to_date"]:
		raise errors.InvalidInput("The from date is after the to date.")
	if out["min_amount"] is not None and out["max_amount"] is not None and out["min_amount"] > out["max_amount"]:
		raise errors.InvalidInput("The minimum amount is above the maximum amount.")
	return out


def sort_spec(sort_by, sort_order):
	key = sort_by if sort_by in SORT_FIELDS else "submitted"
	order = "asc" if str(sort_order).lower() == "asc" else "desc"
	return key, order


# ---------------------------------------------------------------- aggregation (rows are already visible to the user)

def _money(value):
	try:
		return Decimal(str(value or 0))
	except (InvalidOperation, ValueError):
		return Decimal(0)


def _as_date(value):
	if isinstance(value, datetime.datetime):
		return value.date()
	if isinstance(value, datetime.date):
		return value
	if isinstance(value, str) and value:
		try:
			return datetime.date.fromisoformat(value[:10])
		except ValueError:
			return None
	return None


def _as_datetime(value):
	if isinstance(value, datetime.datetime):
		return value
	if isinstance(value, str) and value:
		try:
			return datetime.datetime.fromisoformat(value[:19])
		except ValueError:
			return None
	return None


def month_keys(today, months=TREND_MONTHS):
	keys = []
	y, m = today.year, today.month
	for _ in range(months):
		keys.append(f"{y:04d}-{m:02d}")
		m -= 1
		if m == 0:
			y, m = y - 1, 12
	return list(reversed(keys))


def overview_metrics(rows, now, waiting_days=WAITING_DAYS, months=TREND_MONTHS) -> dict:
	"""rows: [{stage, submission_status, last_submitted_on, payment: {paid_amount, currency, posting_date}}] for
	payments the user may see. Amounts are grouped per currency (never added across currencies)."""
	stage_counts = dict.fromkeys(S.ALL_STATES, 0)
	stage_amounts = {}
	totals = {}
	waiting = 0
	cutoff = now - datetime.timedelta(days=waiting_days)
	keys = month_keys(now.date() if isinstance(now, datetime.datetime) else now, months)
	trend = {k: {} for k in keys}
	for row in rows:
		stage = row.get("stage") or S.DRAFT
		pay = row.get("payment") or {}
		cur = pay.get("currency") or ""
		amount = _money(pay.get("paid_amount"))
		stage_counts[stage] = stage_counts.get(stage, 0) + 1
		by_cur = stage_amounts.setdefault(stage, {})
		by_cur[cur] = by_cur.get(cur, Decimal(0)) + amount
		if stage not in (S.REJECTED, S.CANCELLED, S.CLOSED_INELIGIBLE):
			totals[cur] = totals.get(cur, Decimal(0)) + amount
		if stage in WAITING_STAGES:
			since = _as_datetime(row.get("stage_entered_on")) or _as_datetime(row.get("last_submitted_on"))
			if since and since < cutoff:
				waiting += 1
		posted = _as_date(pay.get("posting_date"))
		if posted:
			key = f"{posted.year:04d}-{posted.month:02d}"
			if key in trend and stage not in (S.REJECTED, S.CANCELLED, S.CLOSED_INELIGIBLE):
				trend[key][cur] = trend[key].get(cur, Decimal(0)) + amount
	currencies = sorted(totals, key=lambda c: (-totals[c], c))
	return {
		"count": len(rows),
		"stage_counts": stage_counts,
		"stage_amounts": {st: {c: float(a) for c, a in v.items()} for st, v in stage_amounts.items()},
		"totals": [{"currency": c, "amount": float(totals[c])} for c in currencies],
		"waiting_over_threshold": waiting,
		"waiting_days": waiting_days,
		"trend": [{"month": k, "amounts": {c: float(a) for c, a in trend[k].items()}} for k in keys],
		"primary_currency": currencies[0] if currencies else None,
	}


def apply_filters(rows, f) -> list:
	"""Filters that depend on both the workflow record and the Payment Entry (rows already visible)."""
	out = []
	needle = (f.get("search") or "").lower()
	for row in rows:
		pay = row.get("payment") or {}
		if f.get("stage") and row.get("stage") != f["stage"]:
			continue
		if f.get("company") and pay.get("company") != f["company"]:
			continue
		if f.get("supplier") and f["supplier"].lower() not in (
				f"{pay.get('party') or ''} {pay.get('party_name') or ''}".lower()):
			continue
		posted = _as_date(pay.get("posting_date"))
		if f.get("from_date") and (not posted or posted < f["from_date"]):
			continue
		if f.get("to_date") and (not posted or posted > f["to_date"]):
			continue
		amount = _money(pay.get("paid_amount"))
		if f.get("min_amount") is not None and amount < f["min_amount"]:
			continue
		if f.get("max_amount") is not None and amount > f["max_amount"]:
			continue
		if needle:
			hay = " ".join(str(pay.get(k) or "") for k in ("name", "party", "party_name", "reference_no",
				"company", "mode_of_payment")).lower() + " " + str(row.get("stage") or "").lower()
			if needle not in hay:
				continue
		out.append(row)
	return out


def sort_rows(rows, key, order):
	field = SORT_FIELDS[key]

	def value(row):
		pay = row.get("payment") or {}
		v = row.get(field) if field == "last_submitted_on" else pay.get(field)
		if field == "paid_amount":
			return (0, float(_money(v)))
		if v is None:
			return (1, "")
		return (0, str(v))

	present = [r for r in rows if value(r)[0] == 0]
	missing = [r for r in rows if value(r)[0] == 1]
	present.sort(key=lambda r: (value(r), (r.get("payment") or {}).get("name") or ""), reverse=(order == "desc"))
	return present + missing


def supplier_summary(rows) -> list:
	"""Suppliers seen in the caller's visible payments, with per-currency totals and last payment date."""
	out = {}
	for row in rows:
		pay = row.get("payment") or {}
		sup = pay.get("party")
		if not sup:
			continue
		item = out.setdefault(sup, {"supplier": sup, "supplier_name": pay.get("party_name") or sup, "payments": 0,
			"open": 0, "totals": {}, "last_payment_date": None})
		item["payments"] += 1
		if row.get("stage") in OPEN_STAGES:
			item["open"] += 1
		if row.get("stage") not in (S.REJECTED, S.CANCELLED, S.CLOSED_INELIGIBLE):
			cur = pay.get("currency") or ""
			item["totals"][cur] = item["totals"].get(cur, 0.0) + float(_money(pay.get("paid_amount")))
		posted = _as_date(pay.get("posting_date"))
		if posted and (item["last_payment_date"] is None or posted > item["last_payment_date"]):
			item["last_payment_date"] = posted
	result = list(out.values())
	result.sort(key=lambda i: (i["last_payment_date"] or datetime.date.min, i["supplier"]), reverse=True)
	for item in result:
		item["last_payment_date"] = item["last_payment_date"].isoformat() if item["last_payment_date"] else None
	return result


# ---------------------------------------------------------------- payment creation (server-side validation)

PAYMENT_KINDS = ("invoice", "advance")


def validate_new_payment(raw: dict, allowed_companies) -> dict:
	"""Validate a draft payment request. Invoice existence, ownership, outstanding amounts and accounts are checked
	against the database by saas_api.create_payment; this checks shape, types and arithmetic."""
	raw = raw or {}
	company = raw.get("company")
	if not company or company not in set(allowed_companies):
		raise errors.InvalidInput("Choose a company you have access to.")
	kind = raw.get("kind") or "invoice"
	if kind not in PAYMENT_KINDS:
		raise errors.InvalidInput("Unknown payment type.", action="Choose invoice payment or advance.")
	supplier = clean_name(raw.get("supplier"), "supplier")
	mode = clean_name(raw.get("mode_of_payment"), "mode of payment")
	posting_date = clean_date(raw.get("posting_date"), "payment date") or None
	if posting_date is None:
		raise errors.InvalidInput("Payment date is required.")
	amount = clean_amount(raw.get("paid_amount"), "payment amount", allow_none=False, positive=True)
	reference_no = clean_text(raw.get("reference_no"), "reference number", NAME_MAX)
	reference_date = clean_date(raw.get("reference_date"), "reference date")
	remarks = raw.get("remarks")
	if remarks is not None and (not isinstance(remarks, str) or len(remarks) > 1000):
		raise errors.InvalidInput("Remarks must be text of at most 1000 characters.")
	allocations = []
	seen = set()
	items = raw.get("allocations") or []
	if not isinstance(items, list) or len(items) > 100:
		raise errors.InvalidInput("Invalid invoice allocations.")
	for item in items:
		if not isinstance(item, dict):
			raise errors.InvalidInput("Invalid invoice allocation.")
		inv = clean_name(item.get("invoice"), "invoice")
		if inv in seen:
			raise errors.InvalidInput("The same invoice is allocated twice.", details={"invoice": inv})
		seen.add(inv)
		alloc = clean_amount(item.get("allocated_amount"), "allocated amount", allow_none=False, positive=True)
		allocations.append({"invoice": inv, "allocated_amount": alloc})
	purchase_order_allocations = []
	seen_purchase_orders = set()
	order_items = raw.get("purchase_order_allocations") or []
	if not isinstance(order_items, list) or len(order_items) > 100:
		raise errors.InvalidInput("Invalid purchase order allocations.")
	for item in order_items:
		if not isinstance(item, dict):
			raise errors.InvalidInput("Invalid purchase order allocation.")
		order = clean_name(item.get("purchase_order"), "purchase order")
		if order in seen_purchase_orders:
			raise errors.InvalidInput("The same purchase order is allocated twice.", details={"purchase_order": order})
		seen_purchase_orders.add(order)
		alloc = clean_amount(item.get("allocated_amount"), "advance amount", allow_none=False, positive=True)
		purchase_order_allocations.append({"purchase_order": order, "allocated_amount": alloc})
	if kind == "invoice" and not allocations:
		raise errors.InvalidInput("Select at least one invoice to pay.", action="Or choose an advance payment.")
	if kind == "advance" and allocations:
		raise errors.InvalidInput("An advance payment has no invoice allocations.")
	if kind != "advance" and purchase_order_allocations:
		raise errors.InvalidInput("Purchase orders can only be selected for an advance payment.")
	allocated = sum((a["allocated_amount"] for a in (allocations or purchase_order_allocations)), Decimal(0))
	if allocated > amount:
		raise errors.InvalidInput("The allocated total exceeds the payment amount.",
			details={"allocated": float(allocated), "amount": float(amount)})
	return {"company": company, "kind": kind, "supplier": supplier, "mode_of_payment": mode,
		"posting_date": posting_date, "paid_amount": amount, "reference_no": reference_no,
		"reference_date": reference_date, "remarks": (remarks or "").strip() or None, "allocations": allocations,
		"purchase_order_allocations": purchase_order_allocations,
		"unallocated": amount - allocated}


def check_allocations_against_invoices(allocations, invoices: dict, supplier, company):
	"""invoices: name -> {supplier, company, docstatus, outstanding_amount, currency, credit_to} read under the
	caller's permissions. Unknown, foreign or inaccessible invoices are reported identically."""
	for a in allocations:
		inv = invoices.get(a["invoice"])
		if not inv or inv.get("supplier") != supplier or inv.get("company") != company or inv.get("docstatus") != 1:
			raise errors.InvalidInput("An invoice could not be used for this payment.",
				why="It does not exist, is not submitted, or belongs to another supplier or company.",
				details={"invoice": a["invoice"]})
		outstanding = _money(inv.get("outstanding_amount"))
		if outstanding <= 0:
			raise errors.InvalidInput("An invoice has nothing outstanding.", details={"invoice": a["invoice"]})
		if a["allocated_amount"] > outstanding:
			raise errors.InvalidInput("An allocation exceeds the invoice's outstanding amount.",
				details={"invoice": a["invoice"], "outstanding": float(outstanding)})


def check_purchase_order_allocations(allocations, purchase_orders: dict, supplier, company, company_currency):
	"""Ensure selected PO advances belong to this supplier/company and do not exceed the remaining PO balance."""
	for allocation in allocations:
		order = purchase_orders.get(allocation["purchase_order"])
		if (not order or order.get("supplier") != supplier or order.get("company") != company
				or order.get("docstatus") != 1 or order.get("status") == "Closed"
				or abs(Decimal("100") - _money(order.get("per_billed"))) <= Decimal("0.01")):
			raise errors.InvalidInput("A purchase order could not be used for this payment.",
				why="It is not open for advances, is not submitted, or belongs to another supplier or company.",
				details={"purchase_order": allocation["purchase_order"]})
		if order.get("currency") != company_currency:
			raise errors.InvalidInput("A purchase order uses a different currency.",
				why="This application does not support multi-currency payments.",
				details={"purchase_order": allocation["purchase_order"]})
		total = _money(order.get("base_rounded_total") or order.get("base_grand_total"))
		outstanding = total - _money(order.get("advance_paid"))
		if outstanding <= 0:
			raise errors.InvalidInput("A purchase order has no advance balance remaining.",
				details={"purchase_order": allocation["purchase_order"]})
		if allocation["allocated_amount"] > outstanding:
			raise errors.InvalidInput("An advance exceeds the purchase order's remaining balance.",
				details={"purchase_order": allocation["purchase_order"], "outstanding": float(outstanding)})


def invoice_party_account(allocations, invoices):
	"""Return the shared payable account of allocated invoices; reject missing or mixed accounts."""
	if not allocations:
		return None
	accounts = {invoices[a["invoice"]].get("credit_to") for a in allocations}
	if None in accounts or "" in accounts:
		raise errors.InvalidInput("A payable account could not be determined for an invoice.",
			action="Ask an accounts administrator to check the invoice's payable account.")
	if len(accounts) > 1:
		raise errors.InvalidInput("The selected invoices use different payable accounts.",
			action="Create separate payments for invoices that use the same payable account.")
	return next(iter(accounts))


def clean_theme(value):
	if value not in THEMES:
		raise errors.InvalidInput("Unknown theme.", action="Choose light, dark or system.")
	return value


# ---------------------------------------------------------------- site-specific mandatory fields on Payment Entry

EXTRA_TYPES = ("Data", "Select", "Link", "Date", "Int", "Float", "Currency", "Check", "Small Text", "Text")
EXTRA_MAX = 20


def validate_extra(raw, specs) -> dict:
	"""Values for site-specific mandatory custom fields. Only fields named in `specs` (computed by the server from the
	Payment Entry meta) are accepted; anything else is refused. Link existence and access are checked by the caller."""
	raw = raw or {}
	if not isinstance(raw, dict) or len(raw) > EXTRA_MAX:
		raise errors.InvalidInput("Invalid additional fields.")
	by_name = {s["fieldname"]: s for s in specs}
	unknown = sorted(set(raw) - set(by_name))
	if unknown:
		raise errors.InvalidInput("Unknown field in the request.", details={"fields": unknown[:5]})
	out = {}
	missing = []
	for name, spec in by_name.items():
		value = raw.get(name)
		label = spec.get("label") or name
		if value in (None, ""):
			missing.append(label)
			continue
		ftype = spec["fieldtype"]
		if ftype == "Select":
			if value not in (spec.get("options") or []):
				raise errors.InvalidInput(f"Choose a valid value for {label}.")
		elif ftype == "Date":
			value = clean_date(value, label)
		elif ftype in ("Int", "Check"):
			try:
				value = int(value)
			except (TypeError, ValueError):
				raise errors.InvalidInput(f"Invalid {label}.") from None
			if ftype == "Check" and value not in (0, 1):
				raise errors.InvalidInput(f"Invalid {label}.")
		elif ftype in ("Float", "Currency"):
			value = float(clean_amount(value, label))
		else:  # Data, Link, Small Text, Text
			if not isinstance(value, str) or len(value) > (1000 if ftype in ("Small Text", "Text") else NAME_MAX):
				raise errors.InvalidInput(f"Invalid {label}.")
			value = value.strip()
		out[name] = value
	if missing:
		raise errors.InvalidInput("Required fields are missing: " + ", ".join(missing) + ".",
			why="Your organisation requires these fields on every payment.")
	return out


# ---------------------------------------------------------------- 0.2.0-rc.3: metrics from SQL aggregates

def metrics_from_groups(groups, waiting, months, now, waiting_days=WAITING_DAYS, n_months=TREND_MONTHS) -> dict:
	"""Same shape as overview_metrics(), built from SQL GROUP BY results over the caller's COMPLETE visible history:
	groups = [{stage, currency, n, total}], months = [{y, m, currency, total}]. Amounts are never added across
	currencies; rejected, cancelled and closed payments are excluded from totals and the trend."""
	stage_counts = dict.fromkeys(S.ALL_STATES, 0)
	stage_amounts, totals = {}, {}
	count = 0
	for g in groups:
		stage, cur, n = g.get("stage") or S.DRAFT, g.get("currency") or "", int(g.get("n") or 0)
		amount = _money(g.get("total"))
		count += n
		stage_counts[stage] = stage_counts.get(stage, 0) + n
		by = stage_amounts.setdefault(stage, {})
		by[cur] = by.get(cur, Decimal(0)) + amount
		if stage not in (S.REJECTED, S.CANCELLED, S.CLOSED_INELIGIBLE):
			totals[cur] = totals.get(cur, Decimal(0)) + amount
	keys = month_keys(now.date() if isinstance(now, datetime.datetime) else now, n_months)
	trend = {k: {} for k in keys}
	for r in months:
		key = f"{int(r['y']):04d}-{int(r['m']):02d}"
		if key in trend:
			cur = r.get("currency") or ""
			trend[key][cur] = trend[key].get(cur, Decimal(0)) + _money(r.get("total"))
	currencies = sorted(totals, key=lambda c: (-totals[c], c))
	return {
		"count": count,
		"stage_counts": stage_counts,
		"stage_amounts": {st: {c: float(a) for c, a in v.items()} for st, v in stage_amounts.items()},
		"totals": [{"currency": c, "amount": float(totals[c])} for c in currencies],
		"waiting_over_threshold": int(waiting or 0),
		"waiting_days": waiting_days,
		"trend": [{"month": k, "amounts": {c: float(a) for c, a in trend[k].items()}} for k in keys],
		"primary_currency": currencies[0] if currencies else None,
	}


def trend_start(today, n_months=TREND_MONTHS):
	first = month_keys(today, n_months)[0]
	return datetime.date(int(first[:4]), int(first[5:7]), 1)


# ---------------------------------------------------------------- 0.2.0-rc.4 (D-2): reference requirement per mode

def reference_requirements(modes, mode_accounts, account_types):
	"""For each mode of payment and company: does a payment need a reference number and date?

	ERPNext requires both whenever the paying account's ACCOUNT TYPE is "Bank" (validate_transaction_reference),
	whatever the mode's own name or "type" says. On real sites a "Bank" or "RTGS" mode may be typed "Cash" yet post
	from a bank account.
	modes: [{name, type}]; mode_accounts: [{parent, company, default_account}]; account_types: {account: account_type}.
	Returns {mode: {"reference_required": {company: bool}, "account_configured": {company: bool}}}."""
	out = {m["name"]: {"reference_required": {}, "account_configured": {}} for m in modes}
	for row in mode_accounts:
		item = out.get(row.get("parent"))
		if item is None or not row.get("company"):
			continue
		account = row.get("default_account")
		item["account_configured"][row["company"]] = bool(account)
		item["reference_required"][row["company"]] = bool(account) and account_types.get(account) == "Bank"
	return out


def _as_date(value):
	if isinstance(value, datetime.datetime):
		return value.date()
	if isinstance(value, datetime.date):
		return value
	if isinstance(value, str) and value.strip():
		try:
			return datetime.date.fromisoformat(value.strip()[:10])
		except ValueError:
			return None
	return None


def invoice_aging_days(invoice_date, paid_date):
	"""Days between invoice date and payment date, or None if either date is unavailable."""
	inv_d = _as_date(invoice_date)
	pay_d = _as_date(paid_date)
	if inv_d is None or pay_d is None:
		return None
	return (pay_d - inv_d).days


def format_paid_invoices(invoices, pe_refs, payments_by_name, limit=5):
	"""Format up to `limit` previously paid Purchase Invoices with their payment date and aging in days."""
	refs_by_inv = {}
	for ref in pe_refs or ():
		inv_name = ref.get("reference_name")
		pe_name = ref.get("parent")
		pe = payments_by_name.get(pe_name) if pe_name else None
		if not inv_name or not pe:
			continue
		refs_by_inv.setdefault(inv_name, []).append(pe)

	out = []
	for inv in invoices or ():
		if inv.get("is_return"):
			continue
		inv_name = inv.get("name")
		if not inv_name:
			continue
		linked = sorted(
			refs_by_inv.get(inv_name, ()),
			key=lambda p: (str(p.get("posting_date") or ""), p.get("name") or ""),
			reverse=True,
		)
		latest_pe = linked[0] if linked else None
		paid_date = latest_pe.get("posting_date") if latest_pe else (inv.get("posting_date") if inv.get("is_paid") else None)
		invoice_date = inv.get("bill_date") or inv.get("posting_date")
		out.append({
			"name": inv_name,
			"bill_no": inv.get("bill_no"),
			"invoice_date": invoice_date,
			"posting_date": inv.get("posting_date"),
			"bill_date": inv.get("bill_date"),
			"paid_date": paid_date,
			"payment_entry": latest_pe.get("name") if latest_pe else None,
			"grand_total": inv.get("grand_total"),
			"currency": inv.get("currency"),
			"company": inv.get("company"),
			"aging_days": invoice_aging_days(invoice_date, paid_date),
		})
	out.sort(key=lambda r: (str(r.get("paid_date") or r.get("posting_date") or ""), r.get("name") or ""), reverse=True)
	return out[:limit]
