"""Final development cycle: regression tests for the defects and gaps found in the independent review (F-*).

Kinds: mocked (fake Frappe / in-memory store), pure unit, static, deterministic simulated concurrency.
NOT real Frappe / database tests.
"""

import json
import pathlib
import threading
import unittest

from saarthierp_payment_management import tests  # noqa: F401

import frappe  # the fake module installed by tests/__init__.py

from saarthierp_payment_management import permissions, portal
from saarthierp_payment_management.constants import ROLE_APPROVER, ROLE_CREATOR, ROLE_VERIFIER
from saarthierp_payment_management.tests.test_engine import Base, key
from saarthierp_payment_management.tests.test_phase16_portal import World
from saarthierp_payment_management.workflow import engine, errors
from saarthierp_payment_management.workflow import states as S

PKG = pathlib.Path(__file__).resolve().parents[1]
PORTAL_JS = PKG / "saarthierp_payment_management" / "page" / "payment_management" / "payment_management.js"


# ---------------------------------------------------------------- F-03: complete audit timeline

class TestAuditTimelinePaging(World):
	"""F-03 (Low). get_payment showed only the first 200 (oldest) events: on long histories the newest were silently
	missing. It must report whether more visible events exist, and the page must be able to load them."""

	def setUp(self):
		super().setUp()
		self.calls = []
		self.available = 0

		def audit_history(store, actor, pe, limit=50, start=0):
			self.calls.append((start, limit))
			return [{"event_type": "verify", "actor": f"u{i}"} for i in range(start, min(self.available, start + limit))]

		self.p.set(engine, "get_workflow", lambda *a, **k: {"stage": S.PENDING_VERIFICATION, "version": 1,
			"allowed_actions": []})
		self.p.set(engine, "audit_history", audit_history)
		doc = frappe._dict(name="PE-1", party_type="Supplier", party=None, owner="v@x", docstatus=0,
			payment_type="Pay", references=[], deductions=[])
		doc.check_permission = lambda *a, **k: None
		doc.apply_fieldlevel_read_permissions = lambda: None
		doc.get = lambda f, d=None: doc[f] if f in doc else d
		self.p.set(frappe, "get_doc", lambda *a, **k: doc)

	def payment(self):
		self.as_user("verifier@example.invalid")
		return portal.get_payment("PE-1")

	def test_short_history_has_no_more(self):
		self.available = 12
		r = self.payment()
		self.assertEqual(len(r["events"]), 12)
		self.assertFalse(r["events_has_more"])

	def test_long_history_reports_more_and_next_start(self):
		self.available = engine.AUDIT_PAGE_MAX + 1
		r = self.payment()
		self.assertEqual(len(r["events"]), engine.AUDIT_PAGE_MAX)
		self.assertTrue(r["events_has_more"])
		self.assertEqual(r["events_next_start"], engine.AUDIT_PAGE_MAX)

	def test_exactly_one_page_has_no_more(self):
		self.available = engine.AUDIT_PAGE_MAX
		self.assertFalse(self.payment()["events_has_more"])

	def test_page_loads_more_through_the_existing_get_endpoint(self):
		js = PORTAL_JS.read_text()
		self.assertIn('SEPM_ACTIONS + "get_audit_history"', js)
		from saarthierp_payment_management.tests.test_phase16_standalone import whitelist_methods

		self.assertEqual(whitelist_methods(PKG / "api.py", "get_audit_history"), ["GET"])


# ---------------------------------------------------------------- percent-sign company names (P20-S1 residual)

def frappe_escape(value, percent=True):
	"""Frappe 16.56 MariaDB escape (database/mariadb/database.py:243-259) without pymysql: escape_string semantics for
	quotes / backslash, backticks escaped, % doubled, quoted."""
	s = str(value).replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"').replace("`", "\\`")
	if percent:
		s = s.replace("%", "%%")
	return "'" + s + "'"


class TestPercentCompanyNames(unittest.TestCase):
	"""Final review of the P20-S1 residual. Frappe 16.56's query-builder engine always executes with a parameter dict
	(query_builder/utils.py execute_query → prepare_query → db.sql(query, params) where params is a dict, possibly
	empty), and pymysql applies `query % args` whenever args is not None (pymysql/cursors.py mogrify). So `%%` produced
	by frappe.db.escape is turned back into `%`, and a company name containing `%` matches exactly."""

	def test_percent_name_matches_after_driver_formatting(self):
		cond = permissions.live_company_condition({"A%B Traders", "50% Co"}, frappe_escape)
		self.assertIn("'A%%B Traders'", cond)
		executed = cond % {}  # what pymysql does with an empty parameter dict
		self.assertIn("'A%B Traders'", executed)
		self.assertIn("'50% Co'", executed)

	def test_percent_does_not_create_placeholders(self):
		cond = permissions.company_condition("tabX", {"%(user)s", "%s"}, frappe_escape)
		executed = cond % {}  # would raise KeyError / TypeError if a placeholder survived
		self.assertIn("'%(user)s'", executed)
		self.assertIn("'%s'", executed)


# ---------------------------------------------------------------- deterministic concurrency (simulated locks)

class TestConcurrentEditAndReview(Base):
	"""Edits take the Payment Entry row lock first (Frappe save) and then the workflow-state row, the same order as
	actions. Whatever the interleaving, a changed payment is never left approved or verified on the old snapshot.
	SIMULATED with the in-memory store's per-row locks; real InnoDB locking is an integration dependency (IT-39)."""

	def edit(self, before, after):
		with self.store.transaction():
			self.store.get_payment_entry("PE-1", for_update=True)
			self.store.pe_docs["PE-1"].update(after)
			return engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", before, after)

	def race(self, fn_a, fn_b):
		barrier, out = threading.Barrier(2), {}

		def run(name, fn):
			barrier.wait()
			try:
				out[name] = fn()
			except errors.WorkflowError as exc:
				out[name] = exc.code

		ts = [threading.Thread(target=run, args=("a", fn_a)), threading.Thread(target=run, args=("b", fn_b))]
		for t in ts:
			t.start()
		for t in ts:
			t.join(10)
		return out

	def test_creator_edit_concurrent_with_approval(self):
		for i in range(20):
			with self.subTest(i=i):
				self.setUp()
				self.to_pending_approval()
				v = self.store.get_state("PE-1")["version"]
				out = self.race(lambda v=v: engine.act(self.store, "a1@x", S.APPROVE, "PE-1", v, key()),
					lambda: self.edit({"paid_amount": 1000}, {"paid_amount": 1}))
				st = self.store.get_state("PE-1")
				self.assertEqual(st["stage"], S.PENDING_VERIFICATION, out)  # edit always wins in the end
				self.assertNotEqual(st["approval_status"], "Approved")
				self.assertEqual(st["snapshot_hash"], self.store.payment_snapshot_hash("PE-1"))

	def test_concurrent_verifiers_and_edit(self):
		for i in range(10):
			with self.subTest(i=i):
				self.setUp()
				self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
				v = self.store.get_state("PE-1")["version"]
				out = self.race(lambda v=v: engine.act(self.store, "v1@x", S.VERIFY, "PE-1", v, key()),
					lambda v=v: engine.act(self.store, "v2@x", S.VERIFY, "PE-1", v, key()))
				self.assertEqual([o for o in out.values() if isinstance(o, dict)].__len__(), 1, out)
				self.assertEqual(self.events().count(S.VERIFY), 1)


class TestRetryConcurrentWithCorrection(Base):
	"""A retry racing a permitted bank-reference correction: never two submissions, and a successful submission
	only happens on a snapshot that the workflow has accepted (the correction re-baselines it)."""

	def test_retry_vs_correction(self):
		for i in range(20):
			with self.subTest(i=i):
				self.setUp()
				self.store.writes = True
				self.store.submit_failures.append({"code": "VALIDATION_FAILED", "fields": [],
					"blank_completion_fields": ["reference_no", "reference_date"]})
				self.to_pending_approval()
				self.act("a1@x", S.APPROVE)
				v = self.store.get_state("PE-1")["version"]

				def correct():
					with self.store.transaction():
						self.store.get_payment_entry("PE-1", for_update=True)
						self.store.pe_docs["PE-1"]["reference_no"] = "UTR-1"
						return engine.on_payment_entry_changed(self.store, "creator@x", "PE-1",
							{"reference_no": None}, {"reference_no": "UTR-1"})

				barrier, out = threading.Barrier(2), {}

				def run(name, fn, barrier=barrier, out=out):
					barrier.wait()
					try:
						out[name] = fn()
					except errors.WorkflowError as exc:
						out[name] = exc.code

				ts = [threading.Thread(target=run, args=("retry", lambda v=v: engine.act(self.store, "a1@x",
					S.RETRY_SUBMISSION, "PE-1", v, key()))), threading.Thread(target=run, args=("fix", correct))]
				for t in ts:
					t.start()
				for t in ts:
					t.join(10)
				self.assertLessEqual(self.store.submit_calls.count("PE-1"), 2, out)  # failed attempt + at most one retry
				st = self.store.get_state("PE-1")
				self.assertIn(st["stage"], (S.SUBMITTED, S.SUBMISSION_FAILED), out)
				self.assertEqual(st["approval_status"], "Approved")  # a permitted correction never revokes


# ---------------------------------------------------------------- audit controls checklist (P22-S2, nine items)

class TestCorrectionAuditChecklist(Base):
	def test_all_nine_mandatory_items_recorded(self):
		self.store.writes = True
		self.store.submit_failures.append({"code": "VALIDATION_FAILED", "fields": [],
			"blank_completion_fields": ["reference_no", "reference_date"]})
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		st = self.store.get_state("PE-1")
		self.store.pe_docs["PE-1"]["reference_no"] = "UTR-5"
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"reference_no": None}, {"reference_no": "UTR-5"})
		ev = self.store.list_audit("PE-1")[-1]
		meta = json.loads(ev["metadata"])
		self.assertEqual(meta["values"]["reference_no"]["before"], None)            # 1 before value
		self.assertEqual(meta["values"]["reference_no"]["after"], "UTR-5")          # 2 after value
		self.assertEqual((ev["actor"], meta["corrected_by"]), ("creator@x",) * 2)  # 3 correcting user
		self.assertEqual(meta["corrected_at"], str(ev["event_time"]))             # 4 timestamp
		self.assertEqual(meta["correction_type"], "post_approval_after_failed_submission")  # 5 indicator
		self.assertEqual(meta["approved_by"], st["approver"])                     # 6 original approver
		self.assertEqual(meta["approved_on"], str(st["approved_on"]))             # 7 original approval time
		self.assertEqual(meta["failure_code"], "VALIDATION_FAILED")               # 8 failure code
		self.assertEqual(meta["submission_attempts"], st["submission_attempts"])  # 9 attempt count
		self.assertGreaterEqual(meta["submission_attempts"], 1)


# ---------------------------------------------------------------- F-02: in-app notifications (confirmed requirement)

class Notif(Base):
	def setUp(self):
		super().setUp()
		self.store.add_user("vb_other@x", {ROLE_VERIFIER}, companies=("Company B",))
		self.store.add_user("v_noread@x", {ROLE_VERIFIER})
		self.store.denied.add(("v_noread@x", "PE-1", "read"))
		self.store.add_user("Administrator", {ROLE_VERIFIER, ROLE_APPROVER, ROLE_CREATOR})

	def last(self, event=None):
		ns = [n for n in self.store.notifications if event is None or n["event"] == event]
		return ns[-1] if ns else None


class TestNotificationRecipients(Notif):
	"""F-02. In-app notifications for workflow events, to the users the confirmed rules make responsible. Recipients
	always need company access and read permission; the actor, Administrator and Guest are never notified."""

	VERIFIERS = {"v1@x", "v2@x", "cv@x", "va@x"}  # Company A verifiers with read access (cv@x is a Creator+Verifier)

	def test_submission_notifies_eligible_verifiers_only(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		n = self.last("verification_requested")
		self.assertEqual(set(n["recipients"]), self.VERIFIERS)  # not Company B, not without read, not Administrator

	def test_verification_notifies_approvers_without_separation_conflicts(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("va@x", S.VERIFY)
		n = self.last("approval_requested")
		self.assertEqual(set(n["recipients"]), {"a1@x", "a2@x"})  # va@x verified it, so may not approve

	def test_creator_is_told_about_return_approval_rejection(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.RETURN, reason="fix")
		self.assertEqual(self.last("returned")["recipients"], ["creator@x"])
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		self.act("v1@x", S.VERIFY)
		self.act("a1@x", S.APPROVE)
		self.assertEqual(self.last("approved")["recipients"], ["creator@x"])
		self.setUp()
		self.to_pending_approval()
		self.act("a1@x", S.REJECT, reason="no")
		self.assertEqual(self.last("rejected")["recipients"], ["creator@x"])

	def test_failed_posting_notifies_creator_and_approver_and_correction_notifies_approver(self):
		self.store.writes = True
		self.store.submit_failures.append({"code": "VALIDATION_FAILED", "fields": [],
			"blank_completion_fields": ["reference_no", "reference_date"]})
		self.to_pending_approval()
		self.act("a1@x", S.APPROVE)
		self.assertEqual(set(self.last("submission_failed")["recipients"]), {"creator@x"})  # a1 is the actor
		self.store.pe_docs["PE-1"]["reference_no"] = "UTR"
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"reference_no": None}, {"reference_no": "UTR"})
		self.assertEqual(self.last("corrected")["recipients"], ["a1@x"])
		self.act("a1@x", S.RETRY_SUBMISSION)
		self.assertEqual(self.last("submitted")["recipients"], ["creator@x"])

	def test_review_restart_and_closure(self):
		self.to_pending_approval()
		engine.on_payment_entry_changed(self.store, "creator@x", "PE-1", {"paid_amount": 1}, {"paid_amount": 2})
		self.assertEqual(set(self.last("review_restarted")["recipients"]), self.VERIFIERS)
		self.store.pes["PE-1"].update(payment_type="Receive")
		engine.on_payment_entry_changed(self.store, "a1@x", "PE-1", {"payment_type": "Pay"}, {"payment_type": "Receive"})
		self.assertEqual(self.last("closed")["recipients"], ["creator@x"])

	def test_actor_never_notified(self):
		self.act("cv@x", S.SUBMIT_FOR_VERIFICATION, pe="PE-CV")
		self.assertNotIn("cv@x", self.last("verification_requested")["recipients"])

	def test_rolled_back_action_notifies_nobody(self):
		self.act("creator@x", S.SUBMIT_FOR_VERIFICATION)
		before = len(self.store.notifications)
		with self.assertRaises(errors.VersionConflict):
			engine.act(self.store, "v1@x", S.VERIFY, "PE-1", 99, key())
		self.assertEqual(len(self.store.notifications), before)


class NotifyFixture(unittest.TestCase):
	"""Fake-Frappe fixture for FrappeStore.notify: role holders, companies, read permission, queue and logger."""

	def setUp(self):
		from saarthierp_payment_management.workflow import store as store_module

		self.mod = store_module
		frappe.db.before_commit._functions[:] = []
		frappe.db.after_commit._functions[:] = []
		frappe._enqueued[:] = []
		frappe._log_records[:] = []
		self.saved = (frappe.get_all, frappe._has_permission, dict(frappe._roles), list(frappe._user_permissions),
			frappe.enqueue, frappe.logger)
		holders = {ROLE_VERIFIER: ["v1@x", "v2@x", "vb@x", "noread@x", "disabled@x", "Administrator"]}

		def get_all(doctype, filters=None, fields=None, pluck=None, **kw):
			if doctype == "Has Role":
				return list(holders.get(filters["role"], []))
			if doctype == "User":
				return [u for u in filters["name"][1] if u not in ("disabled@x",)]
			if doctype == "User Permission":
				return self.saved[0](doctype, filters=filters, fields=fields, **kw)
			return []

		frappe.get_all = get_all
		frappe._has_permission = lambda doctype, ptype=None, doc=None, user=None, **k: user != "noread@x"
		frappe._docs[("Payment Entry", "PE-1")] = frappe._dict(name="PE-1")
		for u, c in (("v1@x", "Company A"), ("v2@x", "Company A"), ("vb@x", "Company B"), ("noread@x", "Company A"),
			("disabled@x", "Company A"), ("creator@x", "Company A")):
			frappe._user_permissions.append({"user": u, "allow": "Company", "for_value": c, "applicable_for": None,
				"apply_to_all_doctypes": 1})
			frappe._roles[u] = [ROLE_VERIFIER] if u != "creator@x" else [ROLE_CREATOR]
		self.store = store_module.FrappeStore()
		self.state = {"payment_entry": "PE-1", "company": "Company A", "creator": "creator@x", "approver": None}

	def tearDown(self):
		frappe.get_all, frappe._has_permission = self.saved[0], self.saved[1]
		frappe._roles.clear()
		frappe._roles.update(self.saved[2])
		frappe._user_permissions[:] = self.saved[3]
		frappe.enqueue, frappe.logger = self.saved[4], self.saved[5]
		frappe._docs.pop(("Payment Entry", "PE-1"), None)
		frappe.db.before_commit._functions[:] = []
		frappe.db.after_commit._functions[:] = []
		frappe.flags.pop("in_test", None)

	def structured(self):
		return [json.loads(m) for mod, level, m in frappe._log_records
			if mod == "saarthierp_payment_management" and level == "error"]

class TestFrappeStoreNotify(NotifyFixture):
	"""FrappeStore.notify against the fake Frappe: in-app only (type Alert, which Frappe 16.56 never emails:
	frappe/hooks.py notification_skip_email_types), queued only after commit (frappe.db.after_commit), recipients
	filtered by role, company and read permission, no amounts in the text, safe link, failures logged and never raised."""

	def test_in_app_only_filtered_recipients_safe_content(self):
		got = self.store.notify("verification_requested", self.state, "v2@x", role=ROLE_VERIFIER)
		self.assertEqual(got, ["v1@x"])  # v2 actor; vb other company; noread no permission; disabled; Administrator
		self.assertEqual(frappe._enqueued, [])  # nothing is queued before the transaction commits
		frappe.db.commit()
		(method, kw), = frappe._enqueued
		self.assertEqual(method, "frappe.desk.doctype.notification_log.notification_log.make_notification_logs")
		self.assertFalse(kw["enqueue_after_commit"])  # already after commit: no second, unguarded callback
		users, doc = kw["users"], kw["doc"]
		self.assertEqual(users, ["v1@x"])
		self.assertEqual(doc["type"], "Alert")  # never emailed by Frappe 16.56
		self.assertEqual((doc["document_type"], doc["document_name"], doc["from_user"]), ("Payment Entry", "PE-1", "v2@x"))
		self.assertEqual(doc["link"], "/payment-management/payments/PE-1")  # opens the independent SaarthiERP application
		self.assertNotRegex(doc["subject"], r"\d{3,}|amount|INR|₹")
		self.assertIn("PE-1", doc["subject"])

	def test_direct_users_are_permission_checked_too(self):
		frappe._has_permission = lambda *a, **k: False
		self.assertEqual(self.store.notify("returned", self.state, "v1@x", users=["creator@x"]), [])
		self.assertEqual(list(frappe.db.after_commit._functions), [])
		frappe.db.commit()
		self.assertEqual(frappe._enqueued, [])

	def test_failures_are_logged_never_raised(self):
		def boom(*a, **k):
			raise RuntimeError("database hiccup")

		frappe.get_all = boom
		self.assertEqual(self.store.notify("returned", self.state, "v1@x", users=["creator@x"]), [])
		self.assertIn("SaarthiERP Payment Management: notification failed", frappe._error_logs)
		(rec,) = self.structured()
		self.assertEqual((rec["event"], rec["workflow_event"], rec["payment_entry"], rec["error_type"]),
			("notification_prepare_failed", "returned", "PE-1", "RuntimeError"))

	def test_skipped_during_install_and_migrate(self):
		for flag in ("in_install", "in_migrate", "in_patch"):
			frappe.flags[flag] = True
			try:
				self.assertEqual(self.store.notify("returned", self.state, "v1@x", users=["creator@x"]), [])
			finally:
				frappe.flags.pop(flag, None)
		frappe.db.commit()
		self.assertEqual(frappe._enqueued, [])


class TestNotificationReliability(NotifyFixture):
	"""Final closure F-04 (master prompt §6). Frappe 16.56 runs after-commit callbacks AFTER the SQL COMMIT and
	without exception handling. Fault injection with safe mocks only (no Redis, no database): the queue being
	unavailable must not raise out of commit, must not skip later callbacks, must not reverse or misrepresent the
	committed action, and must be recorded in the structured application log."""

	def queue_down(self, exc=ConnectionError):
		def enqueue(*a, **k):
			raise exc("Error 111 connecting to redis-queue: Connection refused")

		frappe.enqueue = enqueue

	def test_the_fake_reproduces_the_frappe_hazard(self):
		# Control: an unguarded after-commit callback (what enqueue_create_notification registered in rc.4) escapes
		# from commit after the data is committed. This is the defect being fixed.
		def unguarded():
			raise ConnectionError("redis down")

		frappe.db.after_commit.add(unguarded)
		with self.assertRaises(ConnectionError):
			frappe.db.commit()
		self.assertIn(("commit",), frappe.db.calls)

	def test_queue_unavailable_does_not_raise_from_commit(self):
		self.queue_down()
		self.assertEqual(self.store.notify("verification_requested", self.state, "v2@x", role=ROLE_VERIFIER), ["v1@x"])
		frappe.db.commit()  # must not raise
		self.assertEqual(frappe.db.calls[-1], ("commit",))
		(rec,) = self.structured()
		self.assertEqual(rec["event"], "notification_enqueue_failed")
		self.assertEqual((rec["workflow_event"], rec["payment_entry"], rec["recipient_count"]),
			("verification_requested", "PE-1", 1))
		self.assertEqual(rec["error_type"], "ConnectionError")
		self.assertTrue(rec["workflow_action_committed"])
		raw = frappe._log_records[-1][2]
		self.assertNotIn("v1@x", raw)  # no recipient identities and no message text in the log
		self.assertNotIn("waiting", raw)

	def test_later_callbacks_still_run(self):
		self.queue_down(TimeoutError)
		ran = []
		self.store.notify("returned", self.state, "v1@x", users=["creator@x"])
		frappe.db.after_commit.add(lambda: ran.append("next"))
		frappe.db.commit()
		self.assertEqual(ran, ["next"])

	def test_logging_failure_is_also_contained(self):
		self.queue_down()

		def broken_logger(*a, **k):
			raise OSError("log volume full")

		frappe.logger = broken_logger
		self.store.notify("returned", self.state, "v1@x", users=["creator@x"])
		frappe.db.commit()  # still must not raise

	def test_rolled_back_transaction_notifies_nobody(self):
		self.store.notify("returned", self.state, "v1@x", users=["creator@x"])
		frappe.db.rollback()
		frappe.db.commit()
		self.assertEqual(frappe._enqueued, [])

	def test_successful_delivery_after_a_failure(self):
		self.queue_down()
		self.store.notify("returned", self.state, "v1@x", users=["creator@x"])
		frappe.db.commit()
		frappe.enqueue = self.saved[4]
		self.store.notify("approved", self.state, "a1@x", users=["creator@x"])
		frappe.db.commit()
		self.assertEqual([k["users"] for _m, k in frappe._enqueued], [["creator@x"]])


	def test_no_unguarded_after_commit_enqueue_in_runtime_code(self):
		# Nothing in the app may register a raising after-commit callback: no enqueue_after_commit=True and no
		# enqueue_create_notification (which registers one) anywhere outside tests.
		import ast

		for path in PKG.rglob("*.py"):
			if "tests" in path.relative_to(PKG).parts:
				continue
			for node in ast.walk(ast.parse(path.read_text())):
				if isinstance(node, ast.keyword) and node.arg == "enqueue_after_commit":
					self.assertIs(getattr(node.value, "value", None), False, path.name)
				if isinstance(node, ast.Name | ast.Attribute):
					self.assertNotEqual(getattr(node, "id", getattr(node, "attr", None)), "enqueue_create_notification",
						path.name)


class TestApprovalPathSurvivesQueueFailure(Base):
	"""F-04 in the approval path: the approval is committed, then notifications are queued, then the posting attempt
	starts. A queue failure at that commit must not abort the posting attempt or turn the response into an error, and
	a retry by the user cannot duplicate the action."""

	def setUp(self):
		super().setUp()
		from saarthierp_payment_management.workflow import store as store_module

		self.saved = (frappe.enqueue, frappe.logger)
		frappe._log_records[:] = []

		def down(*a, **k):
			raise ConnectionError("redis down")

		frappe.enqueue = down
		pending = []
		original_notify, original_commit = self.store.notify, self.store.commit

		def notify(event, state, actor, **kw):
			rec = original_notify(event, state, actor, **kw)
			pending.append((event, state["payment_entry"], tuple(rec)))
			return rec

		def commit():
			original_commit()
			while pending:  # like frappe.db.after_commit.run(): after the commit, no exception handling here
				event, pe, rec = pending.pop(0)
				store_module._deliver_notification(event, pe, rec, {"type": "Alert"})

		self.store.notify, self.store.commit = notify, commit

	def tearDown(self):
		frappe.enqueue, frappe.logger = self.saved

	def test_approval_commits_and_posting_still_runs(self):
		self.store.writes = True
		self.to_pending_approval()
		result = self.act("a1@x", S.APPROVE)
		self.assertTrue(result["ok"])  # the user is told the approval succeeded
		self.assertEqual(self.store.submit_calls, ["PE-1"])  # the posting attempt was not aborted
		self.assertEqual(self.stage(), S.SUBMITTED)
		failures = [json.loads(m) for mod, lvl, m in frappe._log_records if mod == "saarthierp_payment_management"]
		self.assertTrue(failures)
		self.assertTrue(all(f["event"] == "notification_enqueue_failed" for f in failures))

	def test_retry_after_notification_failure_cannot_duplicate(self):
		self.to_pending_approval()
		version = self.store.get_state("PE-1")["version"]
		k = key()
		first = engine.act(self.store, "a1@x", S.APPROVE, "PE-1", version, k)
		self.assertTrue(first["ok"])
		audit_after_first = len(self.store.audit)
		# Same click retried (same idempotency key): replayed, nothing new recorded.
		again = engine.act(self.store, "a1@x", S.APPROVE, "PE-1", version, k)
		self.assertTrue(again["replayed"])
		# A fresh click with the stale version (the portal makes a new key per click): refused.
		with self.assertRaises((errors.VersionConflict, errors.InvalidTransition, errors.AlreadyActed)):
			engine.act(self.store, "a1@x", S.APPROVE, "PE-1", version, key())
		# Another approver racing the retry: refused as well.
		with self.assertRaises((errors.VersionConflict, errors.InvalidTransition, errors.AlreadyActed)):
			engine.act(self.store, "a2@x", S.APPROVE, "PE-1", version, key())
		self.assertEqual(len(self.store.audit), audit_after_first)
		self.assertEqual(self.events().count(S.APPROVE), 1)


class TestNoEmail(unittest.TestCase):
	def test_no_email_sending_anywhere_in_the_app(self):
		import ast

		for path in PKG.rglob("*.py"):
			if "tests" in path.relative_to(PKG).parts:
				continue
			for node in ast.walk(ast.parse(path.read_text())):
				if isinstance(node, ast.Attribute):
					self.assertNotIn(node.attr, ("sendmail", "send_email", "sms", "send_sms"), path.name)
