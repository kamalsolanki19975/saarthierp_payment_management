"""Frappe implementation of the workflow store (the only workflow module that imports frappe).

Every API used here was checked against the installed Frappe 16.56.0 source (see PHASE1-ARCHITECTURE.md):
frappe.db.get_value(..., for_update=True), frappe.db.savepoint / rollback(save_point=...),
frappe.UniqueValidationError / DuplicateEntryError, frappe.db.before_commit / after_commit
(CallbackManager._functions), frappe.has_permission(doctype, ptype, doc=, user=).

NOT yet executed against a real site: Phase 1 runs only mocked tests (no isolated database exists).
"""

import json
from contextlib import contextmanager
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import now_datetime, strip_html

from saarthierp_payment_management import config
from saarthierp_payment_management.constants import ADMINISTRATOR, AUDIT_DOCTYPE, GUEST, PAYMENT_ENTRY, STATE_DOCTYPE
from saarthierp_payment_management.workflow import engine, errors, rules
from saarthierp_payment_management.workflow import snapshot as snap

ENGINE_SUBMIT_FLAG = "saarthierp_engine_submit"
# Final review F-02: in-app notification texts (no amounts).
NOTIFY_SUBJECTS = {
	"verification_requested": "Payment {0} is waiting for verification",
	"review_restarted": "Payment {0} was changed and needs verification again",
	"approval_requested": "Payment {0} is waiting for approval",
	"returned": "Payment {0} was returned to you for correction",
	"approved": "Payment {0} was approved",
	"rejected": "Payment {0} was rejected by the approver",
	"submitted": "Payment {0} was posted to accounts",
	"submission_failed": "Payment {0} could not be posted to accounts",
	"corrected": "Payment {0} was corrected after a failed posting and can be retried",
	"closed": "The review of payment {0} was closed: it is no longer an outgoing supplier payment",
}
# Notification links open the payment in the independent SaarthiERP application (/saarthierp/payments/<name>).
WRITER_FLAG = "saarthierp_workflow_writer"
PE_FIELDS = ["name", "owner", "company", "docstatus", "payment_type", "party_type", "modified_by"]
AUDIT_FIELDS = [
	"name", "payment_entry", "workflow_state", "company", "event_type", "from_state", "to_state", "actor",
	"event_time", "cycle", "comment", "reason", "changed_fields", "metadata", "idempotency_key", "request_hash",
]
MAX_NAME = 140
NOTIFY_METHOD = "frappe.desk.doctype.notification_log.notification_log.make_notification_logs"
LOGGER_NAME = "saarthierp_payment_management"


def _log_notification_failure(stage, event, payment_entry, recipient_count, exc):
	"""Final closure F-04: structured application log entry (site log file, via frappe.logger) for a notification that
	could not be prepared or queued. Contains no amounts, no recipients' names and no message text. Never raises."""
	try:
		frappe.logger(LOGGER_NAME, allow_site=True).error(json.dumps({
			"event": "notification_enqueue_failed" if stage == "enqueue" else "notification_prepare_failed",
			"app": LOGGER_NAME, "workflow_event": event, "payment_entry": payment_entry,
			"recipient_count": recipient_count, "error_type": type(exc).__name__,
			"workflow_action_committed": stage == "enqueue",
		}, sort_keys=True, default=str))
	except Exception:  # nosec B110 - logging must never break the committed workflow action
		pass


def _deliver_notification(event, payment_entry, recipients, payload):
	"""Final closure F-04: after-commit callback that queues the in-app notification.

	Frappe 16.56 runs after-commit callbacks after the SQL COMMIT with no exception handling
	(frappe/database/database.py commit -> CallbackManager.run). If the queue (Redis) is unavailable,
	enqueue_create_notification's own callback raised there: the committed workflow action was then reported as
	failed, later callbacks were skipped and, on approval, the posting attempt never started. This callback queues
	the job directly (it is already after commit) and swallows and logs every failure, so a notification problem can
	never reverse or misrepresent a committed action. Delivery is best-effort: there is no durable outbox and no
	automatic retry (documented in docs/KNOWN-LIMITATIONS.md, F-02a)."""
	try:
		frappe.enqueue(NOTIFY_METHOD, doc=frappe._dict(payload), users=list(recipients),
			now=bool(getattr(frappe, "in_test", False)), enqueue_after_commit=False)
	except Exception as exc:
		_log_notification_failure("enqueue", event, payment_entry, len(recipients), exc)


def writer_active() -> bool:
	"""True only inside FrappeStore writes. frappe.flags is request-local; the Server Script sandbox gets its own
	empty flags dict (frappe.utils.safe_exec), so scripts cannot impersonate the engine through this flag.
	This does NOT make the records immutable: the same sandbox exposes frappe.db.set_value, doc.db_set and
	frappe.delete_doc, which bypass controllers entirely (audit F-02; PHASE1-2-SERVER-SCRIPT-IMPACT.md)."""
	return bool(frappe.flags.get(WRITER_FLAG))


@contextmanager
def _writer():
	previous = frappe.flags.get(WRITER_FLAG)
	frappe.flags[WRITER_FLAG] = True
	try:
		yield
	finally:
		frappe.flags[WRITER_FLAG] = previous


def _valid_name(name) -> bool:
	return isinstance(name, str) and 0 < len(name) <= MAX_NAME


class FrappeStore:
	"""One instance per API call / hook invocation. Phase 2.0 (P20-P2): roles, company permissions and document
	permission results are cached on the instance, so a list or dashboard reads each once per request; a new request
	(new instance) reads again. Cached values are returned as copies."""

	def __init__(self):
		self._roles = {}
		self._companies = {}
		self._doc_perms = {}

	def now(self):
		return now_datetime()

	def user_roles(self, user):
		if not user or user == GUEST:
			return set()
		if user not in self._roles:
			self._roles[user] = frozenset(frappe.get_roles(user))
		return set(self._roles[user])

	def user_companies(self, user, doctype=None):
		"""Companies granted by standard Company User Permissions that apply to Payment Entry (or to `doctype`, for
		the DocType permission hooks). Administrator sees all Companies unless explicitly scoped by Company User
		Permissions; other users with no Company User Permission fail closed."""
		if not user or user == GUEST:
			return set()
		key = (user, doctype)
		if key not in self._companies:
			self._companies[key] = frozenset(self._read_companies(user, doctype))
		return set(self._companies[key])

	def _read_companies(self, user, doctype):
		rows = frappe.get_all(
			"User Permission",
			filters={"user": user, "allow": "Company"},
			fields=["for_value", "applicable_for", "apply_to_all_doctypes"],
		)
		companies = {
			r.for_value for r in rows
			if r.apply_to_all_doctypes or not r.applicable_for or r.applicable_for in (PAYMENT_ENTRY, doctype)
		}
		if not companies and user == ADMINISTRATOR:
			return {c for c in (frappe.get_all("Company", pluck="name") or ()) if isinstance(c, str) and c}
		return companies

	def get_payment_entry(self, name, for_update=False):
		if not _valid_name(name):
			return None
		return frappe.db.get_value(PAYMENT_ENTRY, name, PE_FIELDS, as_dict=True, for_update=for_update) or None

	def get_payment_reference_doctypes(self, name):
		if not _valid_name(name):
			return set()
		return {r.get("reference_doctype") for r in frappe.get_all("Payment Entry Reference",
			filters={"parent": name, "parenttype": PAYMENT_ENTRY}, fields=["reference_doctype"],
			limit_page_length=1000) if r.get("reference_doctype")}

	def has_doc_permission(self, user, name, ptype):
		"""Authoritative per-document check (frappe.has_permission on the loaded document, so document-level
		has_permission hooks of other apps apply). Cached per (user, name, ptype) for this request only."""
		if not _valid_name(name):
			return False
		key = (user, name, ptype)
		if key not in self._doc_perms:
			try:
				doc = frappe.get_doc(PAYMENT_ENTRY, name)
			except frappe.DoesNotExistError:
				return False
			self._doc_perms[key] = bool(frappe.has_permission(PAYMENT_ENTRY, ptype, doc=doc, user=user))
		return self._doc_perms[key]

	def notify(self, event, state, actor, role=None, users=(), exclude=()):
		"""Final review F-02: in-app notification of a workflow event.

		- In-app only: type "Alert", which Frappe 16.56 never emails (frappe/hooks.py notification_skip_email_types).
		- After commit: a callback on frappe.db.after_commit queues Frappe's make_notification_logs job only after the
		  transaction commits, so a rolled-back action notifies nobody. The callback never raises (F-04): a queue
		  failure is written to the structured application log and the committed action stands.
		- Recipients: holders of `role` and/or the given `users`, minus `exclude`, the actor, Administrator and Guest,
		  limited to enabled System Users who currently have the payment's company (Company User Permission) and read
		  permission on the Payment Entry. No amounts in the text.
		- Never raises: a failure is logged and the workflow continues. Returns the recipients (best-effort delivery)."""
		flags = frappe.flags
		if flags.get("in_install") or flags.get("in_migrate") or flags.get("in_patch"):
			return []
		try:
			name, company = state["payment_entry"], state.get("company")
			candidates = {u for u in users if u}
			if role:
				candidates |= set(frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"))
			candidates -= set(exclude or ()) | {actor, GUEST, "Administrator"}
			if not candidates or not company:
				return []
			enabled = frappe.get_all("User", filters={"name": ["in", sorted(candidates)], "enabled": 1,
				"user_type": "System User"}, pluck="name")
			doc = frappe.get_doc(PAYMENT_ENTRY, name)
			recipients = sorted(u for u in enabled if company in self.user_companies(u)
				and frappe.has_permission(PAYMENT_ENTRY, "read", doc=doc, user=u))
			if not recipients:
				return []
			payload = {
				"type": "Alert",
				"document_type": PAYMENT_ENTRY,
				"document_name": name,
				"from_user": actor,
				"subject": _(NOTIFY_SUBJECTS.get(event, "Payment {0} was updated")).format(name),
				"link": f"/payment-management/payments/{quote(name, safe='')}",
			}
			# Queued only after the transaction commits; a rollback (or a rolled-back submission savepoint, see
			# submit_payment_entry) discards the callback, so a rolled-back action notifies nobody.
			frappe.db.after_commit.add(lambda: _deliver_notification(event, name, tuple(recipients), payload))
			return recipients
		except Exception as exc:
			_log_notification_failure("prepare", event, state.get("payment_entry") if isinstance(state, dict) else None, 0, exc)
			try:
				frappe.log_error(title="SaarthiERP Payment Management: notification failed")
			except Exception:  # nosec B110 - a notification problem must never break the workflow action
				pass
			return []

	def can_write_fields(self, user, name, fields):
		"""Explicit field-level write check, independent of Frappe's save-time enforcement. True only when `user` is
		the session user (the permission engine evaluates the session user's roles) and has write access at the
		permission level of EVERY field (Administrator has full access). Fails closed on any doubt."""
		if not fields or not _valid_name(name) or user != frappe.session.user or user == GUEST:
			return False
		try:
			doc = frappe.get_doc(PAYMENT_ENTRY, name)
			for fieldname in fields:
				df = doc.meta.get_field(fieldname)
				if df is None or not doc.has_permlevel_access_to(fieldname, df=df, permission_type="write"):
					return False
			return True
		except Exception:
			return False

	def get_state(self, name, for_update=False):
		if not _valid_name(name):
			return None
		row = frappe.db.get_value(STATE_DOCTYPE, name, list(engine.STATE_FIELDS), as_dict=True, for_update=for_update)
		return dict(row) if row else None

	def save_state(self, state, is_new):
		values = {k: state.get(k) for k in engine.STATE_FIELDS}
		with _writer():
			if is_new:
				doc = frappe.get_doc({"doctype": STATE_DOCTYPE, **values})
				doc.flags.notify_update = False  # no realtime list/doc broadcasts of SaarthiERP records (Phase 1.3)
				try:
					doc.insert(ignore_permissions=True)
				except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
					raise errors.DuplicateKey() from None
			else:
				doc = frappe.get_doc(STATE_DOCTYPE, state["payment_entry"])
				doc.flags.notify_update = False
				values.pop("payment_entry")
				doc.update(values)
				doc.save(ignore_permissions=True)

	def find_audit_by_key(self, key):
		# Plain read on purpose: a locking read of a possibly absent key takes gap locks (audit F-07). The most
		# recent key per payment is held on the locked state row; the unique index is the final barrier.
		row = frappe.db.get_value(AUDIT_DOCTYPE, {"idempotency_key": key}, AUDIT_FIELDS, as_dict=True)
		return dict(row) if row else None

	def insert_audit(self, event):
		with _writer():
			try:
				doc = frappe.get_doc({"doctype": AUDIT_DOCTYPE, **event})
				doc.flags.notify_update = False
				doc.insert(ignore_permissions=True)
			except (frappe.UniqueValidationError, frappe.DuplicateEntryError):
				raise errors.DuplicateKey() from None

	def list_audit(self, payment_entry, cycle=None, companies=None, start=0, limit=None):
		"""Oldest first. `companies` / `start` / `limit` (Phase 2.0, P20-P1) filter and page in SQL. Without `limit` the
		read is unbounded, which only the cycle-scoped separation-of-duties read uses."""
		filters = {"payment_entry": payment_entry}
		if cycle is not None:
			filters["cycle"] = cycle
		if companies is not None:
			filters["company"] = ["in", list(companies)]
		return [dict(r) for r in frappe.get_all(AUDIT_DOCTYPE, filters=filters, fields=AUDIT_FIELDS,
			order_by="event_time asc, creation asc", limit_start=start or 0, limit_page_length=limit or 0)]

	def list_states(self, companies, stage, creator, submission_status, limit, start):
		filters = [["company", "in", list(companies)]]
		if stage:
			filters.append(["stage", "=", stage])
		if submission_status:
			filters.append(["submission_status", "=", submission_status])
		if creator:
			filters.append(["creator", "=", creator])
		return [dict(r) for r in frappe.get_all(STATE_DOCTYPE, filters=filters, fields=list(engine.STATE_FIELDS),
			order_by="last_submitted_on desc, name desc", start=start, page_length=limit)]

	def payment_document(self, name):
		"""The Payment Entry as stored (parent row read with a lock), for snapshots and change detection."""
		return frappe.get_doc(PAYMENT_ENTRY, name, for_update=True).as_dict()

	def payment_snapshot_hash(self, name):
		# Reloaded from the database so that hashes taken at submission, at edits and at decision time are computed
		# from the same persisted representation.
		return snap.snapshot_hash(self.payment_document(name))

	def financial_writes_enabled(self):
		return config.financial_writes_enabled(frappe.conf)

	@contextmanager
	def transaction(self):
		try:
			yield
		except BaseException:
			frappe.db.rollback()
			raise

	def commit(self):
		frappe.db.commit()

	def rollback(self):
		frappe.db.rollback()

	def engine_submission_in_progress(self, name):
		return frappe.flags.get(ENGINE_SUBMIT_FLAG) == name

	def submit_payment_entry(self, name):
		"""Standard ERPNext submission inside a savepoint. Only reachable when financial writes are enabled."""
		if not self.financial_writes_enabled():  # defence in depth; the engine checks first
			raise errors.SubmissionFailed({"code": "FINANCIAL_WRITES_DISABLED", "what": _("Financial writes are disabled.")})
		doc = frappe.get_doc(PAYMENT_ENTRY, name)
		managers = (frappe.db.before_commit, frappe.db.after_commit, frappe.db.after_rollback)
		marks = {cm: len(cm._functions) for cm in managers}
		# Realtime messages are buffered in a shared per-request list, not as callbacks (realtime/__init__.py:80-90):
		# snapshot it so a failed attempt's messages are discarded too (audit F-15).
		had_log = hasattr(frappe.local, "_realtime_log")
		realtime_before = list(frappe.local._realtime_log) if had_log else None
		savepoint = "saarthierp_submit"
		frappe.db.savepoint(savepoint)
		frappe.flags[ENGINE_SUBMIT_FLAG] = name
		try:
			doc.submit()
		except Exception as exc:
			try:
				frappe.db.rollback(save_point=savepoint)
			except Exception:
				# Deadlock: MariaDB already rolled back the whole transaction, so the savepoint is gone (audit F-16).
				raise errors.TransactionAborted() from exc
			# rollback(save_point=...) does not clear queued callbacks: drop the failed attempt's ones.
			for cm, mark in marks.items():
				while len(cm._functions) > mark:
					cm._functions.pop()
			if had_log:
				frappe.local._realtime_log[:] = realtime_before
			elif hasattr(frappe.local, "_realtime_log"):
				del frappe.local._realtime_log
			frappe.local.message_log = []
			raise errors.SubmissionFailed(describe_submission_error(exc, doc)) from None
		finally:
			frappe.flags.pop(ENGINE_SUBMIT_FLAG, None)


def describe_submission_error(exc, doc) -> dict:
	"""Translate a submission exception into what failed, why, and what to do.

	Phase 2.2 (P20-W2): `blank_completion_fields` lists the allow-listed completion-only fields that were blank on the
	document when the submission failed. ERPNext reports some of them through a plain ValidationError without field
	names (e.g. bank reference no/date), so this records, precisely and without parsing translated messages, which
	blank fields a later completion may fill without revoking the approval."""
	base = {"title": _("Payment could not be posted to accounts"), "what": _("The Payment Entry was not submitted."),
		"blank_completion_fields": [f for f in rules.COMPLETION_ONLY_FIELDS if rules.is_blank(getattr(doc, f, None))]}
	if isinstance(exc, frappe.MandatoryError):
		missing = [f.strip() for f in str(exc).split(":")[-1].split(",") if f.strip()]
		fields = [{"fieldname": f, "label": doc.meta.get_label(f) or f} for f in missing]
		return {**base, "code": "MANDATORY_MISSING",
			"why": _("{0} mandatory field(s) are empty.").format(len(fields)),
			"action": _("Fill these fields on the Payment Entry. Changing the payment restarts verification."),
			"fields": fields}
	if isinstance(exc, frappe.PermissionError):
		return {**base, "code": "NOT_PERMITTED", "why": _("The approver lacks permission to submit this payment."),
			"action": _("Ask the platform administrator to check the approver's permissions."), "fields": []}
	if isinstance(exc, frappe.ValidationError):
		message = strip_html(str(exc))[:500]
		return {**base, "code": "VALIDATION_FAILED", "why": message,
			"action": _("Correct the Payment Entry as described. Changing it restarts verification."), "fields": []}
	log = frappe.log_error(title="SaarthiERP payment submission failed", reference_doctype=PAYMENT_ENTRY,
		reference_name=doc.name)
	return {**base, "code": "UNEXPECTED_ERROR", "why": _("An unexpected error occurred."),
		"action": _("Contact support with reference {0}.").format(getattr(log, "name", "")), "fields": []}
