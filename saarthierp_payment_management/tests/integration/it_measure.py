"""Data measurements for IT-35 ... IT-40 (REAL database; ORM reads only, no raw SQL, no writes).

Implements the measurement block of PHASE1-4-1-IT-36-SPECIFICATION.md. Two entry points:
- snapshot(names): in-process (bench run-tests);
- snapshot_json(names): for the HTTP runner, via
  `bench --site <it-site> execute saarthierp_payment_management.tests.integration.it_measure.snapshot_json
   --kwargs "{'names': [...]}"`; prints one JSON line.
"""

import hashlib
import json

import frappe

from saarthierp_payment_management.constants import AUDIT_DOCTYPE, PAYMENT_ENTRY, STATE_DOCTYPE
from saarthierp_payment_management.tests.integration import it_guard


def _sha(rows) -> str:
	return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


def _per_voucher(doctype, names, fields, voucher_field="voucher_no", type_field="voucher_type"):
	rows = frappe.get_all(doctype, filters={type_field: PAYMENT_ENTRY, voucher_field: ["in", names]},
		fields=["name", voucher_field, *fields], order_by="name asc")
	out = {}
	for n in names:
		mine = [r for r in rows if r.get(voucher_field) == n]
		out[n] = {"count": len(mine), "hash": _sha(mine)}
	return out


def snapshot(names) -> dict:
	"""Everything the deletion guard must leave untouched, per Payment Entry name."""
	it_guard.assert_isolated_site()
	names = list(names)
	pe = {r.name: r.docstatus for r in frappe.get_all(PAYMENT_ENTRY, filters={"name": ["in", names]},
		fields=["name", "docstatus"])}
	state = frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": ["in", names]},
		fields=["name", "payment_entry", "stage", "version", "company", "modified"], order_by="name asc")
	audit = frappe.get_all(AUDIT_DOCTYPE, filters={"payment_entry": ["in", names]},
		fields=["name", "payment_entry", "company", "event_type", "modified"], order_by="name asc")
	snap = {
		"payment_entry_docstatus": {n: pe.get(n) for n in names},  # None = row absent
		"payment_ledger": _per_voucher("Payment Ledger Entry", names, ["amount", "delinked", "account"]),
		"gl": _per_voucher("GL Entry", names, ["debit", "credit", "account", "is_cancelled"]),
		"state": {n: [r for r in state if r.payment_entry == n] for n in names},
		"audit": {n: {"count": sum(1 for r in audit if r.payment_entry == n),
			"hash": _sha([r for r in audit if r.payment_entry == n])} for n in names},
		"exchange_gain_loss_je_count": frappe.db.count("Journal Entry", {"voucher_type": "Exchange Gain Or Loss"}),
		"repost_payment_ledger_items": frappe.db.count("Repost Payment Ledger Items",
			{"voucher_type": PAYMENT_ENTRY, "voucher_no": ["in", names]}),
		"repost_accounting_ledger_items": frappe.db.count("Repost Accounting Ledger Items",
			{"voucher_type": PAYMENT_ENTRY, "voucher_no": ["in", names]}),
		"unreconcile_payment_entries": frappe.db.count("Unreconcile Payment Entries",
			{"reference_doctype": PAYMENT_ENTRY, "reference_name": ["in", names]}),
	}
	snap["state"] = {n: {"count": len(v), "hash": _sha(v)} for n, v in snap["state"].items()}
	return json.loads(json.dumps(snap, default=str))


def snapshot_json(names):
	if isinstance(names, str):
		names = json.loads(names)
	print("IT_SNAPSHOT " + json.dumps(snapshot(names), sort_keys=True))


def queued_job_ids():
	"""Job ids currently waiting in this site's RQ queues (run with the isolated bench's workers STOPPED)."""
	it_guard.assert_isolated_site()
	from frappe.utils.background_jobs import get_queues

	ids = sorted(j for q in get_queues() for j in q.job_ids)
	print("IT_QUEUED " + json.dumps(ids))
	return ids


def recent_messages(since):
	"""Notification Log / Error Log text written since `since` (for name-leak checks on background paths)."""
	it_guard.assert_isolated_site()
	notes = frappe.get_all("Notification Log", filters={"creation": [">=", since]},
		fields=["subject", "email_content"])
	errors = frappe.get_all("Error Log", filters={"creation": [">=", since]}, fields=["method", "error"])
	print("IT_MESSAGES " + json.dumps({"notifications": notes, "errors": errors}, default=str))
