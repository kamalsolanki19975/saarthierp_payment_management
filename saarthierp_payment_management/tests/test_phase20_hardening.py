"""Phase 2.0 regression tests for the source-level hardening findings (P20-*).

Kinds: pure unit, mocked Frappe (fake frappe module) and simulated microbenchmarks. NOT real Frappe / database tests.
"""

import unittest

from saarthierp_payment_management import tests  # noqa: F401

import frappe  # the fake module installed by tests/__init__.py

from saarthierp_payment_management import permissions
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, ROLE_VERIFIER, STATE_DOCTYPE
from saarthierp_payment_management.tests.test_frappe_layer import Reset


def grant(user, *companies, roles=(ROLE_VERIFIER,)):
	for c in companies:
		frappe._user_permissions.append({"user": user, "allow": "Company", "for_value": c, "applicable_for": None,
			"apply_to_all_doctypes": 1})
	frappe._roles[user] = list(roles)


class PermissionWorld(Reset):
	def setUp(self):
		super().setUp()
		frappe._pe_match = ""
		frappe._match_calls[:] = []


# ---------------------------------------------------------------- P20-S3: row-level Payment Entry permission in lists

class TestStateListRowLevelPermission(PermissionWorld):
	"""P20-S3 (Medium). The State list condition must restrict rows to Payment Entries the user can READ AT ROW LEVEL
	(user permissions, owner-only rules, other apps' Payment Entry conditions), not merely to the DocType-level read
	permission plus company."""

	def test_payment_entry_match_conditions_are_applied_inside_the_subquery(self):
		grant("sm@x", "Company A")
		frappe._pe_match = "`tabPayment Entry`.`party` in ('SUP-1')"
		cond = permissions.state_query_conditions("sm@x")
		self.assertIn("`tabPayment Entry`.`party` in ('SUP-1')", cond)
		sub = cond[cond.index("(select"):]
		self.assertIn("where `company` in ('Company A') and (`tabPayment Entry`.`party` in ('SUP-1'))", sub)
		self.assertEqual(frappe._match_calls, [("Payment Entry", "sm@x", True)])

	def test_no_match_conditions_keeps_company_only_subquery(self):
		grant("sm@x", "Company A")
		cond = permissions.state_query_conditions("sm@x")
		self.assertNotIn("and ()", cond)
		self.assertTrue(cond.endswith("where `company` in ('Company A'))"), cond)

	def test_match_condition_failure_fails_closed(self):
		grant("sm@x", "Company A")
		frappe._pe_match = frappe.PermissionError("no permission")
		self.assertEqual(permissions.state_query_conditions("sm@x"), "1=0")
		frappe._pe_match = RuntimeError("unexpected")
		self.assertEqual(permissions.state_query_conditions("sm@x"), "1=0")

	def test_audit_list_unchanged_event_time_company_only(self):
		"""OWN-D-06: audit visibility is by event-time company and does not require current Payment Entry access."""
		grant("sm@x", "Company A")
		frappe._pe_match = "`tabPayment Entry`.`party` in ('SUP-1')"
		cond = permissions.audit_query_conditions("sm@x")
		self.assertNotIn("Payment Entry", cond)
		self.assertEqual(frappe._match_calls, [])


# ---------------------------------------------------------------- P20-S1 / S2: string SQL condition builders

class SentinelEscape:
	"""Replaces frappe.db.escape: every value must reach the SQL only as an escaped literal."""

	def __init__(self):
		self.seen = []

	def __call__(self, value, percent=True):
		self.seen.append(value)
		return f"<<{len(self.seen) - 1}>>"


HOSTILE = ["A' or '1'='1", "B\\' or 1=1 -- ", "C`; drop table x; --", "D%s%(x)s", "E\x00F", "G\nH", "I */ union select",
	"J\\"]


class TestConditionBuildersOnlyEmitEscapedValues(unittest.TestCase):
	"""P20-S1 / P20-S2 (Bandit B608). Every value must pass through the escape function and nothing else of it may appear
	in the SQL text; identifiers are module constants."""

	def test_company_values(self):
		for builder in (lambda c, e: permissions.company_condition(AUDIT_DOCTYPE, c, e), permissions.live_company_condition):
			esc = SentinelEscape()
			cond = builder(set(HOSTILE), esc)
			self.assertEqual(sorted(esc.seen), sorted(HOSTILE))
			for value in HOSTILE:
				self.assertNotIn(value, cond)
			stripped = cond
			for i in range(len(HOSTILE)):
				stripped = stripped.replace(f"<<{i}>>", "")
			for ch in ("'", "\\", ";", "--", "%", "\x00", "\n"):
				self.assertNotIn(ch, stripped)

	def test_creator_values(self):
		for doctype in (STATE_DOCTYPE, AUDIT_DOCTYPE):
			for value in HOSTILE:
				esc = SentinelEscape()
				cond = permissions.creator_condition(doctype, value, esc)
				self.assertEqual(esc.seen, [value])
				self.assertNotIn(value, cond)

	def test_non_string_company_values_are_never_emitted(self):
		"""Hardening: only string company names reach the SQL; anything else is dropped (fail-closed if none remain)."""
		esc = SentinelEscape()
		self.assertEqual(permissions.live_company_condition({None, 5, ("x",)}, esc), "1=0")
		self.assertEqual(permissions.company_condition(AUDIT_DOCTYPE, {None, b"A"}, esc), "1=0")
		self.assertEqual(esc.seen, [])
		cond = permissions.live_company_condition({"Company A", None}, esc)
		self.assertEqual(esc.seen, ["Company A"])
		self.assertIn("<<0>>", cond)

	def test_identifiers_are_constants(self):
		import ast
		import inspect

		for fn in (permissions.company_condition, permissions.live_company_condition, permissions.creator_condition):
			for node in ast.walk(ast.parse(inspect.getsource(fn))):
				if isinstance(node, ast.FormattedValue):
					src = ast.unparse(node.value)
					self.assertIn(src, ("doctype", "STATE_DOCTYPE", "PAYMENT_ENTRY", "AUDIT_DOCTYPE", "values",
						"escape(user)", "match", "extra"), f"{fn.__name__}: {src}")



# ---------------------------------------------------------------- P20-P1: bounded audit history

class RecordingStore:
	"""Wraps InMemoryStore and records list_audit arguments."""

	def __init__(self, inner):
		self.inner = inner
		self.list_audit_calls = []

	def __getattr__(self, name):
		return getattr(self.inner, name)

	def list_audit(self, payment_entry, cycle=None, **kwargs):
		self.list_audit_calls.append((payment_entry, cycle, kwargs))
		return self.inner.list_audit(payment_entry, cycle=cycle, **kwargs)


def audit_world(n_a=130, n_b=130):
	from saarthierp_payment_management.tests.memory_store import InMemoryStore

	store = InMemoryStore()
	store.add_pe("PE-1", owner="c@x")
	store.add_user("v@x", [ROLE_VERIFIER], companies=("Company A",))
	events = []
	for i in range(n_a + n_b):
		company = "Company A" if i % 2 == 0 and i // 2 < n_a else "Company B"
		events.append({"payment_entry": "PE-1", "workflow_state": "PE-1", "company": company, "event_type": "verify",
			"from_state": "x", "to_state": "y", "actor": f"u{i}@x", "event_time": i, "cycle": 1, "comment": None,
			"reason": None, "changed_fields": None, "metadata": None, "idempotency_key": None, "request_hash": None})
	store.audit.extend(events)
	return store, events


class TestAuditHistoryIsBounded(unittest.TestCase):
	"""P20-P1 (Medium, performance). audit_history must push the company filter and paging to the store (SQL), never
	load a payment's whole audit trail, and return exactly what the old filter-then-slice did."""

	def reference(self, events, companies, start, limit):
		visible = [e for e in events if e["company"] in companies]
		return [e["actor"] for e in visible[start:start + limit]]

	def test_store_receives_company_filter_and_limit(self):
		from saarthierp_payment_management.workflow import engine

		store, _ = audit_world()
		rec = RecordingStore(store)
		engine.audit_history(rec, "v@x", "PE-1", limit=50, start=10)
		(pe, cycle, kwargs), = rec.list_audit_calls
		self.assertEqual((pe, cycle), ("PE-1", None))
		self.assertEqual(kwargs, {"companies": ["Company A"], "start": 10, "limit": 50})

	def test_results_identical_to_filter_then_slice(self):
		from saarthierp_payment_management.workflow import engine

		store, events = audit_world()
		for start, limit in ((0, 50), (40, 50), (120, 200), (500, 10), (0, 1)):
			got = [e["actor"] for e in engine.audit_history(store, "v@x", "PE-1", limit=limit, start=start)]
			self.assertEqual(got, self.reference(events, {"Company A"}, start, min(limit, engine.AUDIT_PAGE_MAX)),
				(start, limit))

	def test_frappe_store_pushes_filter_and_paging_into_the_query(self):
		from saarthierp_payment_management.workflow.store import FrappeStore

		calls = []
		original = frappe.get_all
		frappe.get_all = lambda doctype, **kw: calls.append((doctype, kw)) or []
		try:
			FrappeStore().list_audit("PE-1", companies=["Company A"], start=5, limit=10)
			FrappeStore().list_audit("PE-1", cycle=3)  # cycle-scoped participants read: unchanged
		finally:
			frappe.get_all = original
		(_dt, kw), (_dt2, kw2) = calls
		self.assertEqual(kw["filters"], {"payment_entry": "PE-1", "company": ["in", ["Company A"]]})
		self.assertEqual((kw["limit_start"], kw["limit_page_length"]), (5, 10))
		self.assertEqual(kw2["filters"], {"payment_entry": "PE-1", "cycle": 3})
		self.assertEqual(kw2["limit_page_length"], 0)
		self.assertEqual(kw["order_by"], kw2["order_by"])



# ---------------------------------------------------------------- P20-P2 / P20-P3: repeated reads, stable ordering

class TestPerRequestCaching(PermissionWorld):
	"""P20-P2 (Medium, performance). Within one store instance (one API call) roles, company permissions and document
	permission results are read once. Results are copies, so callers cannot corrupt the cache. A new store (next request)
	reads again, so permission changes take effect on the next call."""

	def test_user_companies_and_roles_read_once_per_store(self):
		from saarthierp_payment_management.workflow.store import FrappeStore

		grant("v@x", "Company A")
		up_calls, role_calls = [], []
		orig_all, orig_roles = frappe.get_all, frappe.get_roles

		def get_all(doctype, **kw):
			if doctype == "User Permission":
				up_calls.append(kw)
			return orig_all(doctype, **kw)

		frappe.get_all = get_all
		frappe.get_roles = lambda user=None: role_calls.append(user) or orig_roles(user)
		try:
			store = FrappeStore()
			for _ in range(5):
				self.assertEqual(store.user_companies("v@x"), {"Company A"})
				self.assertEqual(store.user_roles("v@x"), {ROLE_VERIFIER})
			store.user_companies("v@x").add("Injected Co")  # mutate the returned copy
			self.assertEqual(store.user_companies("v@x"), {"Company A"})
			self.assertEqual((len(up_calls), len(role_calls)), (1, 1))
			FrappeStore().user_companies("v@x")  # next request: fresh read
			self.assertEqual(len(up_calls), 2)
		finally:
			frappe.get_all, frappe.get_roles = orig_all, orig_roles

	def test_company_permission_cache_is_per_doctype_scope(self):
		"""applicable_for differs per DocType: the cache key must include the doctype argument."""
		from saarthierp_payment_management.workflow.store import FrappeStore

		frappe._user_permissions.append({"user": "v@x", "allow": "Company", "for_value": "Only Audit Co",
			"applicable_for": AUDIT_DOCTYPE, "apply_to_all_doctypes": 0})
		store = FrappeStore()
		self.assertEqual(store.user_companies("v@x"), set())
		self.assertEqual(store.user_companies("v@x", doctype=AUDIT_DOCTYPE), {"Only Audit Co"})

	def test_document_permission_cached_per_user_name_ptype(self):
		from saarthierp_payment_management.workflow.store import FrappeStore

		checks = []
		frappe._docs[("Payment Entry", "PE-1")] = frappe._dict(name="PE-1")
		orig = frappe._has_permission
		frappe._has_permission = lambda doctype, ptype=None, doc=None, user=None, **k: checks.append((user, ptype)) or True
		try:
			store = FrappeStore()
			for _ in range(4):
				self.assertTrue(store.has_doc_permission("v@x", "PE-1", "read"))
			self.assertTrue(store.has_doc_permission("v@x", "PE-1", "write"))
			self.assertTrue(store.has_doc_permission("w@x", "PE-1", "read"))
			self.assertEqual(checks, [("v@x", "read"), ("v@x", "write"), ("w@x", "read")])
		finally:
			frappe._has_permission = orig
			frappe._docs.pop(("Payment Entry", "PE-1"), None)


class TestStableOrdering(unittest.TestCase):
	"""P20-P3 (Low). Equal submission timestamps must page deterministically (name as tie-breaker)."""

	def test_frappe_store_order_has_tie_breaker(self):
		from saarthierp_payment_management.workflow.store import FrappeStore

		calls = []
		original = frappe.get_all
		frappe.get_all = lambda doctype, **kw: calls.append(kw) or []
		try:
			FrappeStore().list_states(["A"], None, None, None, 20, 0)
		finally:
			frappe.get_all = original
		self.assertEqual(calls[0]["order_by"], "last_submitted_on desc, name desc")

	def test_memory_store_matches(self):
		from saarthierp_payment_management.tests.memory_store import InMemoryStore

		store = InMemoryStore()
		for name in ("PE-2", "PE-10", "PE-1"):
			store.states[name] = {"payment_entry": name, "company": "A", "stage": "Pending Verification", "creator": "c",
				"submission_status": "Not Started", "last_submitted_on": 5}
		rows = store.list_states({"A"}, None, None, None, 10, 0)
		self.assertEqual([r["payment_entry"] for r in rows], ["PE-2", "PE-10", "PE-1"])  # name desc on equal time

	def test_portal_my_payments_order_has_tie_breaker(self):
		import ast
		import pathlib

		src = (pathlib.Path(__file__).resolve().parents[1] / "portal.py").read_text()
		self.assertIn('order_by="modified desc, name desc"', src)
		ast.parse(src)



# ---------------------------------------------------------------- P20-W4: precise missing-field reporting

class TestMissingFieldParsing(unittest.TestCase):
	"""P20-W4 (Low). Frappe 16.56 raises MandatoryError("[{doctype}, {name}]: {fields}") (model/document.py
	_validate_mandatory). Fields must be read after the "]: " separator, so a Payment Entry name containing ':' cannot
	change the reported fields."""

	def describe(self, message):
		from saarthierp_payment_management.workflow.store import describe_submission_error

		doc = frappe._dict(name="X", meta=frappe._dict(get_label=lambda f: f"Label of {f}"))
		return describe_submission_error(frappe.MandatoryError(message), doc)

	def test_plain_name(self):
		out = self.describe("[Payment Entry, ACC-PAY-2026-00001]: reference_no, reference_date")
		self.assertEqual(out["code"], "MANDATORY_MISSING")
		self.assertEqual([f["fieldname"] for f in out["fields"]], ["reference_no", "reference_date"])
		self.assertEqual(out["fields"][0]["label"], "Label of reference_no")

	def test_name_containing_colons(self):
		out = self.describe("[Payment Entry, PAY:2026:7]: reference_no, cheque_submission_date")
		self.assertEqual([f["fieldname"] for f in out["fields"]], ["reference_no", "cheque_submission_date"])

	def test_single_field_and_unexpected_format(self):
		self.assertEqual([f["fieldname"] for f in self.describe("[Payment Entry, P1]: brand")["fields"]], ["brand"])
		out = self.describe("mandatory fields missing: brand")  # not Frappe's format: best effort, never raises
		self.assertEqual(out["code"], "MANDATORY_MISSING")


if __name__ == "__main__":
	unittest.main()
