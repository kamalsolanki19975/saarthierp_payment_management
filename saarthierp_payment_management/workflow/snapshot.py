"""Change detection on a Payment Entry. Pure module: works on plain dicts (doc.as_dict()).

Any change to a non-system field counts as a change to payment information (conservative default until
the field list is decided, open decision OD-3). Phase 1.2 corrections (audit F-09 / F-17, M-05):
- both sides of every comparison are read from the database (doc_hooks passes the DB copy, the store re-reads
  the saved document), so in-memory float/type artefacts cannot cause false resets;
- floats are rounded to 9 decimals (the column precision) and booleans normalised to 0/1;
- the dead VOLATILE_PARENT_FIELDS (fields that do not exist on the v16 Payment Entry) were removed;
- `payment_term_discounts_calculated` (internal ERPNext flag) is excluded.
Owner decision D-04: the linked Supplier Bank Account master (account number, IFSC/branch code, IBAN, account
name, bank) is NOT part of the snapshot; only the Payment Entry's own `party_bank_account` link is.
Unresolved (not changed): invoice-refreshed reference fields and Company-fetched flags still restart (D-09);
attachments are not covered (D-08).
"""

import hashlib
import json

SYSTEM_FIELDS = frozenset({
	"name", "owner", "creation", "modified", "modified_by", "idx", "parent", "parentfield", "parenttype",
	"doctype", "docstatus", "__islocal", "__unsaved", "__onload", "_user_tags", "_comments", "_assign",
	"_liked_by", "_seen", "__last_sync_on",
})
# Internal ERPNext flags, never entered by users.
SYSTEM_GENERATED_FIELDS = frozenset({"payment_term_discounts_calculated"})
# Recomputed by ERPNext from the referenced invoice's current balance on every validate.
VOLATILE_CHILD_FIELDS = frozenset({"outstanding_amount"})
FLOAT_DECIMALS = 9


def _norm(value):
	if isinstance(value, bool):
		return int(value)
	if isinstance(value, float):
		value = round(value, FLOAT_DECIMALS)
		return int(value) if value.is_integer() else value
	if value in (None, ""):
		return None
	return value if isinstance(value, (int, float, str, bool)) else str(value)


def _row(row: dict) -> dict:
	return {k: _norm(v) for k, v in sorted(row.items()) if k not in SYSTEM_FIELDS and k not in VOLATILE_CHILD_FIELDS}


def normalise(doc: dict) -> dict:
	out = {}
	for key, value in sorted((doc or {}).items()):
		if key in SYSTEM_FIELDS or key in SYSTEM_GENERATED_FIELDS:
			continue
		if isinstance(value, list):
			rows = [_row(r) for r in value if isinstance(r, dict)]
			out[key] = sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, default=str))
		else:
			out[key] = _norm(value)
	return out


def snapshot_hash(doc: dict) -> str:
	return hashlib.sha256(json.dumps(normalise(doc), sort_keys=True, default=str).encode()).hexdigest()


def changed_fields(before: dict, after: dict) -> list[str]:
	"""Names of changed fields (child tables reported by table name). Values are not returned: the audit
	log records which fields changed, not financial amounts."""
	a, b = normalise(before), normalise(after)
	return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
