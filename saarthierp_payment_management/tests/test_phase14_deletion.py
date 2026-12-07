"""Phase 1.4: Payment Entry deletion protection (P13-OD-1 Option A). Classification: MOCKED Frappe.

`model_delete_doc` reproduces the ORDER of frappe.model.delete_doc.delete_doc (Frappe 16.56.0), main branch:
	l.160 lock -> l.169 get_doc -> l.173 check_permission_and_not_submitted (Administrator bypasses role checks,
	l.290-296) -> l.176 run_method("on_trash"): controller first (AccountsController.on_trash writes ledger rows,
	erpnext/controllers/accounts_controller.py:600-625), then doc_events in app order (ERPNext's
	erpnext.regional.check_deletion_permission, then ours) (model/document.py:1905-1934) -> l.178 on_change ->
	l.182-183 check_if_doc_is_linked (LinkExistsError NAMING the linked record) unless force -> l.194-195 delete.
Route wrappers reproduce each route's transaction behaviour: HTTP rollback on exception (app.py:156-159);
bulk per-item commit/rollback and failure message (desk/reportview.py:804-834).
These tests prove the guard's logic and that it pre-empts the disclosing error GIVEN that ordering; they do not
prove Frappe's real routing (IT-35..IT-40, NOT RUN).

EVIDENCE CATEGORIES (Phase 1.4.1, reviewer item 2) -- kept strictly separate:
  * SOURCE-TRACED: that Desk (frappe.client.delete), REST v1 and REST v2 DELETE, Document.delete and bulk delete all
    reach frappe.delete_doc WITHOUT ignore_on_trash is established by reading the installed Frappe source, recorded in
    phase1-4-1-evidence/source-trace-delete-routes.txt. It is NOT established by any test in this module.
  * SIMULATED LIFECYCLE: tests that call `model_delete_doc` exercise ONE model of delete_doc. Calling it once proves
    the guard's behaviour for every route that reaches delete_doc, *given* the source trace; it is not a test of any
    individual route.
  * MOCKED OVERRIDES: tests of frappe_overrides.* call our wrappers against stubbed Frappe functions.
  * STATIC: AST/source checks of our own code.
  * REAL ROUTE-LEVEL INTEGRATION: none. Desk, REST v1 and REST v2 have NOT been individually tested (IT-35..IT-40).
"""

import copy
import json
import sys
import unittest

from saarthierp_payment_management import tests  # noqa: F401

frappe = sys.modules["frappe"]

from saarthierp_payment_management import deletion_guard, frappe_overrides  # noqa: E402
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, PAYMENT_ENTRY, STATE_DOCTYPE  # noqa: E402
from saarthierp_payment_management.tests.test_frappe_layer import Reset  # noqa: E402

DISCLOSING_TERMS = ("SaarthiERP", "Workflow", "Audit", "workflow_state", "audit", "AUD-", "linked with", "events")


class DeletionWorld(Reset):
	def setUp(self):
		super().setUp()
		frappe.db.values.clear()
		frappe.local.message_log = []
		frappe._original_calls[:] = []
		frappe._blockers.update(docs=[], error=None)
		frappe._has_permission = lambda *a, **k: True
		self.ledger = {}  # Payment Ledger rows per PE (deleted by ERPNext's controller on_trash)
		self.deleted = []
		self.can_delete = {"Administrator": True, "creator@x": True, "verifier@x": True, "approver@x": True,
			"accounts@x": True, "viewer@x": False}
		for pe in ("PE-STATE", "PE-AUDIT", "PE-BOTH", "PE-FREE", "PE-OTHERLINK"):
			self.add_pe(pe)
		self.add_state("PE-STATE")
		self.add_audit("PE-AUDIT", "AUD-1")
		self.add_state("PE-BOTH")
		self.add_audit("PE-BOTH", "AUD-2")
		frappe.db.values[("Journal Entry", "JV-9")] = {"pe_ref": "PE-OTHERLINK"}

	# ---- fixtures
	def add_pe(self, name, docstatus=0):
		frappe.db.values[(PAYMENT_ENTRY, name)] = {"name": name, "docstatus": docstatus}
		self.ledger[name] = [f"PLE-{name}"]

	def add_state(self, pe):
		frappe.db.values[(STATE_DOCTYPE, pe)] = {"name": pe, "payment_entry": pe}
		frappe.db.values[(STATE_DOCTYPE, (("payment_entry", pe),))] = {"name": pe}

	def add_audit(self, pe, name):
		frappe.db.values[(AUDIT_DOCTYPE, name)] = {"name": name, "payment_entry": pe}
		frappe.db.values[(AUDIT_DOCTYPE, (("payment_entry", pe),))] = {"name": name}

	def snapshot(self):
		return copy.deepcopy((frappe.db.values, self.ledger, self.deleted))

	def restore(self, snap):
		values, ledger, deleted = copy.deepcopy(snap)
		frappe.db.values.clear()
		frappe.db.values.update(values)
		self.ledger, self.deleted = ledger, deleted

	# ---- model of frappe.model.delete_doc.delete_doc (see module docstring)
	def model_delete_doc(self, name, user, force=False, ignore_on_trash=False):
		frappe.session.user = user
		row = frappe.db.values.get((PAYMENT_ENTRY, name))  # l.160 lock, l.169 get_doc
		if not row:
			raise frappe.DoesNotExistError(f"Payment Entry {name} not found")
		if user != "Administrator" and not self.can_delete.get(user):  # l.173 / l.290-296
			raise frappe.PermissionError("No permission for Payment Entry")
		if row["docstatus"] == 1:
			raise frappe.ValidationError("Submitted Record cannot be deleted")
		doc = frappe._dict(doctype=PAYMENT_ENTRY, name=name)
		if not ignore_on_trash:  # l.176: controller, then doc_events (ERPNext regional hook, then ours)
			self.ledger[name] = []  # AccountsController.on_trash: delete_linked_ledger_entries
			for hook in (lambda d, m: None, deletion_guard.payment_entry_on_trash):
				hook(doc, "on_trash")
		if not force:  # l.182-183 check_if_doc_is_linked: Frappe's message names the linked record
			for (doctype, key), linked in list(frappe.db.values.items()):
				if isinstance(key, str) and linked.get("payment_entry") == name or linked.get("pe_ref") == name:
					raise frappe.LinkExistsError(
						f"Cannot delete or cancel because Payment Entry {name} is linked with {doctype} {key}")
		del frappe.db.values[(PAYMENT_ENTRY, name)]  # l.194-195
		self.deleted.append(name)

	def http(self, fn, *args, **kwargs):
		"""HTTP request semantics: exception -> rollback (app.py:156-159); response carries the exception type,
		message, title and _server_messages."""
		snap = self.snapshot()
		frappe.local.message_log = []
		try:
			fn(*args, **kwargs)
			return {"status": 200}
		except Exception as exc:
			self.restore(snap)
			return {"status": "error", "exc_type": type(exc).__name__, "message": str(exc),
				"_server_messages": json.dumps(list(frappe.local.message_log)), "doctype": getattr(exc, "doctype", None)}

	def bulk(self, names, user):
		"""desk.reportview.delete_bulk: per-item commit, rollback on failure, failure message lists names."""
		undeleted = []
		for name in names:
			snap = self.snapshot()
			try:
				self.model_delete_doc(name, user)
			except Exception:
				self.restore(snap)
				undeleted.append(name)
		return f"Failed to delete {len(undeleted)} documents: {', '.join(undeleted)}" if undeleted else "Deleted"

	def assert_generic(self, response, pe):
		self.assertEqual(response["exc_type"], "ProtectedDeletionError")
		text = json.dumps(response)
		for term in DISCLOSING_TERMS:
			self.assertNotIn(term, text, f"disclosed {term!r}")
		self.assertNotIn("Cannot delete or cancel", text)  # Frappe's LinkExistsError never built
		self.assertIn(pe, self.ledger_snapshot_keys())  # PE still present (rolled back)

	def ledger_snapshot_keys(self):
		return {k[1] for k in frappe.db.values if k[0] == PAYMENT_ENTRY}

	def protected_rows(self):
		return {k: v for k, v in frappe.db.values.items() if k[0] in (STATE_DOCTYPE, AUDIT_DOCTYPE)}


class TestProtectedPaymentEntries(DeletionWorld):
	def test_1_2_3_state_audit_both_refused_identically(self):
		responses = {pe: self.http(self.model_delete_doc, pe, "Administrator") for pe in ("PE-STATE", "PE-AUDIT", "PE-BOTH")}
		for pe, r in responses.items():
			self.assert_generic(r, pe)
		normalised = {json.dumps(r).replace(pe, "<PE>") for pe, r in responses.items()}
		self.assertEqual(len(normalised), 1, "response differs by relationship type")

	def test_4_to_7_every_role_gets_the_same_refusal(self):
		bodies = set()
		for user in ("Administrator", "creator@x", "verifier@x", "approver@x"):
			r = self.http(self.model_delete_doc, "PE-BOTH", user)
			self.assert_generic(r, "PE-BOTH")
			bodies.add(json.dumps(r))
		self.assertEqual(len(bodies), 1)

	def test_8_user_without_delete_permission_gets_standard_error_first(self):
		r = self.http(self.model_delete_doc, "PE-BOTH", "viewer@x")
		self.assertEqual(r["exc_type"], "PermissionError")
		self.assertNotIn("controlled payment process", json.dumps(r))

	def test_9_unprotected_payment_entry_deletes_normally(self):
		self.assertEqual(self.http(self.model_delete_doc, "PE-FREE", "accounts@x"), {"status": 200})
		self.assertIn("PE-FREE", self.deleted)

	def test_9b_other_links_keep_frappe_behaviour(self):
		r = self.http(self.model_delete_doc, "PE-OTHERLINK", "accounts@x")
		self.assertEqual(r["exc_type"], "LinkExistsError")  # unrelated links: unchanged Frappe behaviour
		self.assertIn("Journal Entry JV-9", r["message"])

	def test_10_11_simulated_lifecycle_with_http_rollback(self):
		"""SIMULATED LIFECYCLE, single run (not a route test). Desk / REST v1 / REST v2 are NOT individually tested here.
		That those routes reach frappe.delete_doc without ignore_on_trash is SOURCE-TRACED only
		(client.py:297-302, api/v1.py:68-70, api/v2.py:213-214; phase1-4-1-evidence/source-trace-delete-routes.txt).
		Route-level verification: IT-35 (NOT RUN)."""
		self.assert_generic(self.http(self.model_delete_doc, "PE-STATE", "Administrator"), "PE-STATE")

	def test_12_13_delete_doc_and_document_delete_with_force(self):
		"""SIMULATED LIFECYCLE: the model with force False/True (Document.delete passes force, document.py:1650-1659,
		SOURCE-TRACED); force skips only the link check, so the on_trash refusal still applies."""
		for force in (False, True):
			with self.assertRaises(deletion_guard.ProtectedDeletionError):
				self.model_delete_doc("PE-AUDIT", "Administrator", force=force)
		self.assertNotIn("PE-AUDIT", self.deleted)

	def test_14_bulk_delete(self):
		message = self.bulk(["PE-FREE", "PE-STATE", "PE-BOTH"], "accounts@x")
		self.assertEqual(self.deleted, ["PE-FREE"])
		self.assertEqual(message, "Failed to delete 2 documents: PE-STATE, PE-BOTH")  # caller-supplied names only
		for term in DISCLOSING_TERMS:
			self.assertNotIn(term, message)
		self.assertEqual(self.ledger["PE-STATE"], ["PLE-PE-STATE"])  # controller writes rolled back per item

	def test_15_fail_closed(self):
		original = frappe.db.get_value
		frappe.db.get_value = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db unavailable"))
		try:
			self.assertTrue(deletion_guard.is_protected_payment_entry("PE-FREE"))
		finally:
			frappe.db.get_value = original
		for bad in (None, "", 7):
			self.assertTrue(deletion_guard.is_protected_payment_entry(bad))
		# inconsistent data: audit events without a workflow record still protect
		self.assertTrue(deletion_guard.is_protected_payment_entry("PE-AUDIT"))

	def test_16_17_failed_and_repeated_attempts_change_nothing(self):
		before = (copy.deepcopy(self.protected_rows()), copy.deepcopy(self.ledger))
		for _ in range(5):
			self.http(self.model_delete_doc, "PE-BOTH", "Administrator")
		self.assertEqual((self.protected_rows(), self.ledger), before)

	def test_18_full_response_inspection(self):
		r = self.http(self.model_delete_doc, "PE-BOTH", "Administrator")
		self.assertEqual(json.loads(r["_server_messages"]), [deletion_guard.GENERIC_MESSAGE])
		self.assertIsNone(r["doctype"])
		self.assert_generic(r, "PE-BOTH")

	def test_guard_uses_locking_reads(self):
		frappe.db.calls[:] = []
		deletion_guard.is_protected_payment_entry("PE-FREE")
		reads = [c for c in frappe.db.calls if c[0] == "get_value"]
		self.assertEqual([c[1] for c in reads], [STATE_DOCTYPE, AUDIT_DOCTYPE])
		self.assertTrue(all(c[3] for c in reads))

	def test_ignore_on_trash_is_outside_the_boundary(self):
		"""Documented limitation: server-side callers passing ignore_on_trash=True skip on_trash; Frappe's link check
		then still blocks deletion (records intact), but its message names the linked record."""
		with self.assertRaises(frappe.LinkExistsError):
			self.model_delete_doc("PE-STATE", "Administrator", ignore_on_trash=True)
		self.assertIn((STATE_DOCTYPE, "PE-STATE"), frappe.db.values)


class TestDeletionDialogOverrides(DeletionWorld):
	def test_dialog_for_protected_payment_entry_refused_before_walking(self):
		r = self.http(frappe_overrides.get_linked_docs_to_delete, PAYMENT_ENTRY, "PE-STATE")
		self.assert_generic(r, "PE-STATE")
		self.assertEqual(frappe._original_calls, [])

	def test_dialog_permission_checked_first(self):
		def deny(*a, **k):
			raise frappe.PermissionError("No permission")
		frappe._has_permission = deny
		r = self.http(frappe_overrides.get_linked_docs_to_delete, PAYMENT_ENTRY, "PE-STATE")
		self.assertEqual(r["exc_type"], "PermissionError")

	def test_dialog_graph_reaching_saarthierp_records_refused(self):
		for docs in ([{"doctype": STATE_DOCTYPE, "name": "PE-STATE"}], [{"doctype": PAYMENT_ENTRY, "name": "PE-AUDIT"}]):
			frappe._blockers["docs"] = docs
			self.assert_generic(self.http(frappe_overrides.get_linked_docs_to_delete, "Purchase Invoice", "PI-1"), "PE-AUDIT")

	def test_dialog_guard_error_inside_walk_becomes_generic(self):
		frappe._blockers["error"] = frappe.DoesNotExistError("SaarthiERP Payment Workflow State not found",
			doctype=STATE_DOCTYPE)
		frappe.local.message_log = ["SaarthiERP Payment Workflow State not found"]
		self.assert_generic(self.http(frappe_overrides.get_linked_docs_to_delete, "Purchase Invoice", "PI-1"), "PE-STATE")

	def test_dialog_for_unprotected_graph_unchanged(self):
		frappe._blockers["docs"] = [{"doctype": "Journal Entry", "name": "JV-9"}]
		result = frappe_overrides.get_linked_docs_to_delete(PAYMENT_ENTRY, "PE-FREE")
		self.assertEqual(result["docs"], [{"doctype": "Journal Entry", "name": "JV-9"}])

	def test_delete_all_linked_refusals(self):
		cases = (
			{"docs": None, "root_doctype": PAYMENT_ENTRY, "root_name": "PE-BOTH"},
			{"docs": json.dumps([{"doctype": AUDIT_DOCTYPE, "name": "AUD-1"}])},
			{"docs": [{"doctype": PAYMENT_ENTRY, "name": "PE-STATE"}], "root_doctype": "Purchase Invoice", "root_name": "PI-1"},
		)
		for kwargs in cases:
			frappe._original_calls[:] = []
			self.assert_generic(self.http(frappe_overrides.delete_all_linked_docs, **kwargs), "PE-BOTH")
			self.assertNotIn("delete_all_linked_docs", [c[0] for c in frappe._original_calls])

	def test_background_discovery_prechecked(self):
		frappe._blockers["docs"] = [{"doctype": PAYMENT_ENTRY, "name": "PE-STATE"}]
		r = self.http(frappe_overrides.delete_all_linked_docs, root_doctype="Purchase Invoice", root_name="PI-1")
		self.assert_generic(r, "PE-STATE")
		self.assertEqual([c[0] for c in frappe._original_calls], ["collect_deletion_blockers"])

	def test_delete_all_linked_unprotected_delegates(self):
		frappe_overrides.delete_all_linked_docs(docs=[{"doctype": "Journal Entry", "name": "JV-9"}],
			root_doctype=PAYMENT_ENTRY, root_name="PE-FREE")
		self.assertEqual(frappe._original_calls[-1][0], "delete_all_linked_docs")


class TestTruncatedDiscovery(DeletionWorld):
	"""Reviewer item 1 (MOCKED OVERRIDES): an incompletely inspected blocker graph is never assumed safe.
	The stubbed collect_deletion_blockers behaves like Frappe's: past the limit it returns an EMPTY list with
	truncated=True (linked_with.py:487-519)."""

	LIMIT = 500

	def graph(self, n_plain, tail=()):
		frappe._blockers["docs"] = [{"doctype": "Journal Entry", "name": f"JV-{i:04d}"} for i in range(n_plain)] + list(tail)

	def assert_refused_nothing_ran(self, response):
		self.assertEqual(response["exc_type"], "ProtectedDeletionError")
		self.assertNotIn("delete_all_linked_docs", [c[0] for c in frappe._original_calls])  # original never invoked
		self.assertEqual(frappe._enqueued, [])  # no background job queued
		text = json.dumps(response)
		for term in DISCLOSING_TERMS + ("PE-STATE", "JV-0", "truncated", "500"):
			self.assertNotIn(term, text, f"disclosed {term!r}")

	def setUp(self):
		super().setUp()
		frappe._enqueued[:] = []

	def test_more_than_500_linked_documents_refused(self):
		self.graph(self.LIMIT + 1)
		self.assert_refused_nothing_ran(self.http(frappe_overrides.delete_all_linked_docs,
			root_doctype="Purchase Invoice", root_name="PI-1"))

	def test_protected_record_beyond_first_500(self):
		self.graph(self.LIMIT, tail=[{"doctype": STATE_DOCTYPE, "name": "PE-STATE"}])
		self.assert_refused_nothing_ran(self.http(frappe_overrides.delete_all_linked_docs,
			root_doctype="Purchase Invoice", root_name="PI-1"))

	def test_docs_supplied_with_root_is_also_prechecked(self):
		"""Frappe's keep_currently_linked overflow would fall back to an uncapped background discovery
		(linked_with.py:532-536); the pre-check now runs whenever a root is given."""
		self.graph(self.LIMIT, tail=[{"doctype": PAYMENT_ENTRY, "name": "PE-STATE"}])
		self.assert_refused_nothing_ran(self.http(frappe_overrides.delete_all_linked_docs,
			docs=[{"doctype": "Journal Entry", "name": "JV-0001"}], root_doctype="Purchase Invoice", root_name="PI-1"))

	def test_exactly_500_unprotected_still_delegates(self):
		"""Boundary: a complete (non-truncated) inspection with nothing protected keeps Frappe's behaviour."""
		self.graph(self.LIMIT)
		frappe_overrides.delete_all_linked_docs(root_doctype="Purchase Invoice", root_name="PI-1")
		self.assertEqual([c[0] for c in frappe._original_calls], ["collect_deletion_blockers", "delete_all_linked_docs"])
		self.assertEqual(frappe._original_calls[0][2]["limit"], self.LIMIT)


class TestDialogTruncation(DeletionWorld):
	"""Phase 1.4.2 (owner-authorised; MOCKED OVERRIDES): the delete dialog listing refuses a truncated (incompletely
	inspected) blocker graph. The stubbed get_linked_docs_to_delete behaves like Frappe's: past the cap it returns
	{"docs": [], "count": 0, "truncated": True} (linked_with.py:478-484)."""

	LIMIT = 500

	def setUp(self):
		super().setUp()
		frappe._enqueued[:] = []

	def graph(self, n_plain, tail=()):
		frappe._blockers["docs"] = [{"doctype": "Journal Entry", "name": f"JV-{i:04d}"} for i in range(n_plain)] + list(tail)

	def dialog(self):
		return self.http(frappe_overrides.get_linked_docs_to_delete, "Purchase Invoice", "PI-1")

	def assert_dialog_refused(self, response):
		self.assertEqual(response["exc_type"], "ProtectedDeletionError")
		self.assertEqual(frappe._enqueued, [])
		text = json.dumps(response)
		for term in DISCLOSING_TERMS + ("PE-STATE", "JV-0", "truncated", "500", "501", "count"):
			self.assertNotIn(term, text, f"disclosed {term!r}")

	def test_truncated_listing_refused(self):
		self.graph(self.LIMIT + 1)
		self.assert_dialog_refused(self.dialog())

	def test_truncated_listing_with_protected_record_beyond_cap_refused(self):
		self.graph(self.LIMIT, tail=[{"doctype": AUDIT_DOCTYPE, "name": "AUD-1"}])
		self.assert_dialog_refused(self.dialog())

	def test_complete_listing_of_500_unprotected_unchanged(self):
		self.graph(self.LIMIT)
		result = frappe_overrides.get_linked_docs_to_delete("Purchase Invoice", "PI-1")
		self.assertEqual((result["count"], result["truncated"], len(result["docs"])), (self.LIMIT, False, self.LIMIT))
		self.assertEqual(frappe._enqueued, [])

	def test_complete_listing_with_protected_record_still_refused(self):
		self.graph(self.LIMIT - 1, tail=[{"doctype": PAYMENT_ENTRY, "name": "PE-STATE"}])
		self.assert_dialog_refused(self.dialog())


class TestGenericMessage(unittest.TestCase):
	def test_message_discloses_nothing(self):
		text = deletion_guard.GENERIC_MESSAGE + deletion_guard.GENERIC_TITLE
		for term in DISCLOSING_TERMS + ("record", "history"):
			self.assertNotIn(term, text)
		self.assertFalse(any(ch.isdigit() for ch in text))

	def test_refusal_is_a_deferrable_validation_error(self):
		"""linked_with.DEFERRABLE_ERRORS includes ValidationError: linked-docs processing rolls back to its savepoint
		and surfaces this generic message."""
		self.assertTrue(issubclass(deletion_guard.ProtectedDeletionError, frappe.ValidationError))



class TestPhase14Static(unittest.TestCase):
	"""STATIC checks (AST / source)."""

	def setUp(self):
		import ast
		import pathlib
		self.ast = ast
		self.pkg = pathlib.Path(__file__).resolve().parents[1]
		self.app = self.pkg  # standalone app: hooks.py is in the package

	def test_on_trash_registered_for_payment_entry_only(self):
		hooks = self.ast.parse((self.app / "hooks.py").read_text())
		node = next(n for n in hooks.body if isinstance(n, self.ast.Assign) and n.targets[0].id == "doc_events")
		events = self.ast.literal_eval(node.value)
		self.assertEqual(events["Payment Entry"]["on_trash"],
			"saarthierp_payment_management.deletion_guard.payment_entry_on_trash")
		guard_refs = [dt for dt, ev in events.items() if any("deletion_guard" in v for v in ev.values())]
		self.assertEqual(guard_refs, ["Payment Entry"])

	def test_guard_never_writes_or_deletes(self):
		src = (self.pkg / "deletion_guard.py").read_text()
		called = set()
		for node in self.ast.walk(self.ast.parse(src)):  # actual calls only (docstrings may mention these names)
			if isinstance(node, self.ast.Call) and isinstance(node.func, self.ast.Attribute):
				called.add(node.func.attr)
		for forbidden in ("delete_doc", "delete", "set_value", "db_set", "insert", "save", "sql", "rename_doc"):
			self.assertNotIn(forbidden, called, forbidden)
		self.assertEqual(called & {"get_value", "throw"}, {"get_value", "throw"})
		self.assertEqual(src.count("for_update=True"), 2)

	def test_new_overrides_delegate_and_are_whitelisted(self):
		tree = self.ast.parse((self.pkg / "frappe_overrides.py").read_text())
		fns = {n.name: n for n in self.ast.walk(tree) if isinstance(n, self.ast.FunctionDef)}
		for name, original in (("get_linked_docs_to_delete", "_linked_with.get_linked_docs_to_delete"),
			("delete_all_linked_docs", "_linked_with.delete_all_linked_docs")):
			fn = fns[name]
			self.assertTrue(any(self.ast.unparse(d).startswith("frappe.whitelist") for d in fn.decorator_list))
			self.assertIn(original, self.ast.unparse(fn))
		self.assertIn("frappe.desk.form.linked_with.get_linked_docs_to_delete", frappe_overrides.OVERRIDES)
		self.assertIn("frappe.desk.form.linked_with.delete_all_linked_docs", frappe_overrides.OVERRIDES)


if __name__ == "__main__":
	unittest.main()
