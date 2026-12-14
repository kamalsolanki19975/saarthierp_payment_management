"""Server-side, permission-scoped queries for the SaarthiERP application (0.2.0-rc.3).

Replaces the 0.2.0 "2,000 most recent records" window with SQL paging, counting and aggregation over the caller's
COMPLETE visible history.

Visibility is exactly the rule Frappe already applies to the workflow DocType (permissions.query_conditions, the
DocType's permission_query_conditions hook, Phase 2.0 P20-S3):
- Payment Entry read permission;
- the LIVE Payment Entry company in the caller's Company User Permissions;
- Payment Entry row-level match conditions (frappe.desk.reportview.build_match_conditions);
- Creator-only users see only payments they created.

That condition string is produced by Frappe's own permission engine and the module's reviewed builders (all values
escaped). Every other value (filters, sort, paging) goes through the query builder as a bound parameter or a
whitelisted column. Nothing here writes.

Indexes used: the workflow state table is indexed on company, stage, creator, last_submitted_on and payment_entry, and
it joins Payment Entry on its primary key.
"""

import datetime

import frappe

from saarthierp_payment_management import permissions
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, PAYMENT_ENTRY, STATE_DOCTYPE
from saarthierp_payment_management.workflow import engine
from saarthierp_payment_management.workflow import states as S

PE_FIELDS = ("name", "party", "party_name", "paid_amount", "paid_from_account_currency", "posting_date", "company",
	"docstatus", "mode_of_payment", "reference_no", "modified", "owner")
EXCLUDED_FROM_TOTALS = (S.REJECTED, S.CANCELLED, S.CLOSED_INELIGIBLE)
OPEN_STAGES = (S.PENDING_VERIFICATION, S.PENDING_APPROVAL, S.RETURNED, S.SUBMISSION_FAILED, S.APPROVED)
WAITING_STAGES = (S.PENDING_VERIFICATION, S.PENDING_APPROVAL)


def _tables():
	return frappe.qb.DocType(STATE_DOCTYPE), frappe.qb.DocType(PAYMENT_ENTRY)


def _payment_fields():
	fields = list(PE_FIELDS)
	meta = frappe.get_meta(PAYMENT_ENTRY)
	get_field = getattr(meta, "get_field", None)
	if callable(get_field) and get_field("favouring_name"):
		fields.append("favouring_name")
	return fields


def _qb():
	"""Query-builder helpers, imported at call time (the module stays importable without a Frappe site)."""
	from frappe.database.query import RawCriterion
	from frappe.query_builder import Order
	from frappe.query_builder.functions import Coalesce, Count, Max, Month, Sum, Year

	return frappe._dict(RawCriterion=RawCriterion, Order=Order, Coalesce=Coalesce, Count=Count, Max=Max, Month=Month,
		Sum=Sum, Year=Year)


def like_value(text):
	"""Escape LIKE wildcards in user text (MariaDB default escape character is the backslash)."""
	return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def scope(user, f=None, stage=None, stages=None, supplier_exact=None, exclude=None, creator=None):
	"""Base query: workflow states joined to their Payment Entry, restricted to what `user` may see, plus filters.
	Returns (query, ST, PE) or None when the caller can see nothing (fail closed)."""
	F = _qb()
	cond = permissions.query_conditions(user, STATE_DOCTYPE)
	if not cond or cond.strip() == "1=0":
		return None
	ST, PE = _tables()
	q = frappe.qb.from_(ST).inner_join(PE).on(PE.name == ST.payment_entry).where(F.RawCriterion(f"({cond})"))
	if stage:
		q = q.where(ST.stage == stage)
	if stages:
		q = q.where(ST.stage.isin(list(stages)))
	if supplier_exact:
		q = q.where(PE.party == supplier_exact)
	if exclude:
		q = q.where(ST.payment_entry != exclude)
	if creator:
		q = q.where(ST.creator == creator)
	f = f or {}
	if f.get("stage"):
		q = q.where(ST.stage == f["stage"])
	if f.get("company"):
		q = q.where(PE.company == f["company"])
	if f.get("supplier"):
		v = like_value(f["supplier"])
		q = q.where(PE.party.like(v) | PE.party_name.like(v))
	if f.get("from_date"):
		q = q.where(PE.posting_date >= f["from_date"])
	if f.get("to_date"):
		q = q.where(PE.posting_date <= f["to_date"])
	if f.get("min_amount") is not None:
		q = q.where(PE.paid_amount >= f["min_amount"])
	if f.get("max_amount") is not None:
		q = q.where(PE.paid_amount <= f["max_amount"])
	if f.get("search"):
		v = like_value(f["search"])
		q = q.where(PE.name.like(v) | PE.party.like(v) | PE.party_name.like(v) | PE.reference_no.like(v)
			| PE.company.like(v) | PE.mode_of_payment.like(v) | ST.stage.like(v))
	return q, ST, PE


SORTS = {"submitted": lambda ST, PE: ST.last_submitted_on, "updated": lambda ST, PE: ST.modified,
	"posting_date": lambda ST, PE: PE.posting_date, "amount": lambda ST, PE: PE.paid_amount,
	"supplier": lambda ST, PE: PE.party_name}


def page(user, f=None, stage=None, sort_key="submitted", order="desc", start=0, limit=20, supplier_exact=None,
		exclude=None, with_count=True):
	"""One page of visible payments plus the exact number of matches. Each row: the workflow summary (internal
	fields removed) with the Payment Entry fields under "payment"."""
	F = _qb()
	base = scope(user, f, stage=stage, supplier_exact=supplier_exact, exclude=exclude)
	if base is None:
		return [], 0
	q, ST, PE = base
	pe_fields = _payment_fields()
	direction = F.Order.asc if order == "asc" else F.Order.desc
	col = SORTS.get(sort_key, SORTS["submitted"])(ST, PE)
	fields = [getattr(ST, c).as_(c) for c in engine.STATE_FIELDS]
	fields += [getattr(PE, c).as_(f"pe__{c}") for c in pe_fields]
	rows = (q.select(*fields).orderby(col, order=direction).orderby(ST.name, order=direction)
		.limit(limit).offset(start).run(as_dict=True))
	total = None
	if with_count:
		total = q.select(F.Count(ST.name).as_("n")).run(as_dict=True)[0]["n"]
	return [_row(r) for r in rows], total


def _row(r):
	state = {c: r.get(c) for c in engine.STATE_FIELDS}
	pay = {c: r.get(f"pe__{c}") for c in PE_FIELDS}
	pay["favouring_name"] = r.get("pe__favouring_name")
	pay["currency"] = pay.get("paid_from_account_currency")
	return {**engine.summary(state), "payment": pay}


def stage_groups(user, f=None):
	"""[{stage, currency, n, total}] over the complete visible history (SQL aggregation)."""
	F = _qb()
	base = scope(user, f)
	if base is None:
		return []
	q, ST, PE = base
	return q.select(ST.stage.as_("stage"), PE.paid_from_account_currency.as_("currency"), F.Count(ST.name).as_("n"),
		F.Sum(PE.paid_amount).as_("total")).groupby(ST.stage, PE.paid_from_account_currency).run(as_dict=True)


def count(user, f=None, stage=None, creator=None):
	F = _qb()
	base = scope(user, f, stage=stage, creator=creator)
	if base is None:
		return 0
	q, ST, _PE = base
	return q.select(F.Count(ST.name).as_("n")).run(as_dict=True)[0]["n"]


def waiting_count(user, f, cutoff):
	F = _qb()
	base = scope(user, f, stages=WAITING_STAGES)
	if base is None:
		return 0
	q, ST, _PE = base
	return q.where(F.Coalesce(ST.stage_entered_on, ST.last_submitted_on) < cutoff).select(F.Count(ST.name).as_("n")) \
		.run(as_dict=True)[0]["n"]


def month_groups(user, f, since):
	"""Monthly totals per currency from `since` (payment date), excluding rejected, cancelled and closed."""
	F = _qb()
	base = scope(user, {**(f or {}), "from_date": max(filter(None, [(f or {}).get("from_date"), since]))})
	if base is None:
		return []
	q, ST, PE = base
	return q.where(ST.stage.notin(list(EXCLUDED_FROM_TOTALS))).select(F.Year(PE.posting_date).as_("y"),
		F.Month(PE.posting_date).as_("m"), PE.paid_from_account_currency.as_("currency"), F.Sum(PE.paid_amount).as_("total")) \
		.groupby(F.Year(PE.posting_date), F.Month(PE.posting_date), PE.paid_from_account_currency).run(as_dict=True)


def supplier_groups(user, f=None, supplier_exact=None):
	"""Per-supplier counts, open counts, last payment date and per-currency totals over the complete visible history."""
	F = _qb()
	base = scope(user, f, supplier_exact=supplier_exact)
	if base is None:
		return {}
	q, ST, PE = base
	allrows = q.select(PE.party.as_("party"), F.Max(PE.party_name).as_("party_name"), F.Count(ST.name).as_("n"),
		F.Max(PE.posting_date).as_("last")).groupby(PE.party).run(as_dict=True)
	q2, ST2, PE2 = scope(user, f, stages=OPEN_STAGES, supplier_exact=supplier_exact)
	open_rows = q2.select(PE2.party.as_("party"), F.Count(ST2.name).as_("n")).groupby(PE2.party).run(as_dict=True)
	q3, ST3, PE3 = scope(user, f, supplier_exact=supplier_exact)
	totals = q3.where(ST3.stage.notin(list(EXCLUDED_FROM_TOTALS))).select(PE3.party.as_("party"),
		PE3.paid_from_account_currency.as_("currency"), F.Sum(PE3.paid_amount).as_("total")) \
		.groupby(PE3.party, PE3.paid_from_account_currency).run(as_dict=True)
	out = {}
	for r in allrows:
		out[r["party"]] = {"supplier": r["party"], "supplier_name": r["party_name"] or r["party"], "payments": r["n"],
			"open": 0, "totals": {}, "last_payment_date": r["last"].isoformat() if r["last"] else None}
	for r in open_rows:
		if r["party"] in out:
			out[r["party"]]["open"] = r["n"]
	for r in totals:
		if r["party"] in out:
			out[r["party"]]["totals"][r["currency"] or ""] = float(r["total"] or 0)
	return out


def own_payment_subquery(user):
	"""Payment Entries whose workflow the user created (for Creator-only audit visibility), as a subquery."""
	ST, _PE = _tables()
	return frappe.qb.from_(ST).select(ST.payment_entry).where(ST.creator == user)


def audit_criterion_for_creator(user):
	AU = frappe.qb.DocType(AUDIT_DOCTYPE)
	return AU.payment_entry.isin(own_payment_subquery(user))


def today():
	return datetime.date.today()
