"""In-memory test double of the workflow store contract (see workflow/engine.py).

Row locks are real threading.Locks held until the end of the transaction, so lock ordering and
first-action-wins logic can be exercised with threads. This simulates, but does not prove, MariaDB
SELECT ... FOR UPDATE behaviour: the real database tests are listed in PHASE1-TEST-REPORT.md.
"""

import copy
import datetime
import itertools
import threading
from collections import defaultdict
from contextlib import contextmanager

from saarthierp_payment_management.workflow import errors
from saarthierp_payment_management.workflow import snapshot as snap


class InMemoryStore:
	def __init__(self):
		self.pes = {}
		self.pe_docs = {}  # name -> full dict used for snapshot hashing
		self.states = {}
		self.audit = []
		self.roles = {}
		self.companies = {}
		self.denied = set()  # (user, payment_entry, ptype)
		self.writes = False
		self.submit_calls = []
		self.submit_failures = []  # error dicts consumed by successive submit calls
		self.commits = 0
		self.rollbacks = 0
		self.key_lookups = 0
		self.locked_absent = []  # locking reads of rows that did not exist (must stay empty: no gap locks)
		self.field_denied = set()  # (user, fieldname): no write access at that field's permission level
		self.notifications = []  # delivered after commit; rolled back with the transaction
		self.field_checks = []
		self._locks = defaultdict(threading.Lock)
		self._guard = threading.Lock()
		self._tx = threading.local()
		self._clock = itertools.count(1)
		self._clock_lock = threading.Lock()

	# ---- fixtures
	def add_pe(self, name, owner, company="Company A", payment_type="Pay", party_type="Supplier", docstatus=0,
		modified_by=None, **doc):
		self.pes[name] = {"name": name, "owner": owner, "company": company, "docstatus": docstatus,
			"payment_type": payment_type, "party_type": party_type, "modified_by": modified_by or owner}
		self.pe_docs[name] = {"name": name, "paid_amount": 1000, "party": "SUP-1", "references": [], **doc}

	def add_user(self, user, roles, companies=("Company A",)):
		self.roles[user] = set(roles)
		self.companies[user] = set(companies)

	# ---- contract
	def now(self):
		with self._clock_lock:
			return datetime.datetime(2026, 11, 18, 6, 0, 0) + datetime.timedelta(seconds=next(self._clock))

	def user_roles(self, user):
		return set(self.roles.get(user, set()))

	def user_companies(self, user, doctype=None):
		return set(self.companies.get(user, set()))

	def _lock(self, key):
		tx = getattr(self._tx, "ctx", None)
		if tx is None or key in tx["locks"]:
			return
		self._locks[key].acquire()
		tx["locks"].append(key)

	def get_payment_entry(self, name, for_update=False):
		if for_update:
			self._lock(("pe", name))
		pe = self.pes.get(name)
		return dict(pe) if pe else None

	def get_payment_reference_doctypes(self, name):
		return {row.get("reference_doctype") for row in self.pe_docs.get(name, {}).get("references", [])
			if row.get("reference_doctype")}

	def has_doc_permission(self, user, name, ptype):
		pe = self.pes.get(name)
		if not pe or (user, name, ptype) in self.denied:
			return False
		return pe["company"] in self.companies.get(user, set())

	def notify(self, event, state, actor, role=None, users=(), exclude=()):
		cands = {u for u in users if u}
		if role:
			cands |= {u for u, r in self.roles.items() if role in r}
		cands -= set(exclude) | {actor, "Administrator", "Guest"}
		pe = state["payment_entry"]
		rec = sorted(u for u in cands if state["company"] in self.companies.get(u, set())
			and self.has_doc_permission(u, pe, "read"))
		record = {"event": event, "payment_entry": pe, "actor": actor, "recipients": rec}
		with self._guard:
			self.notifications.append(record)
		self._undo(("notify", record))
		return rec

	def can_write_fields(self, user, name, fields):
		self.field_checks.append((user, name, tuple(fields)))
		return bool(fields) and self.has_doc_permission(user, name, "write") and not any(
			(user, f) in self.field_denied for f in fields)

	def get_state(self, name, for_update=False):
		if for_update:
			if name not in self.states:
				self.locked_absent.append(name)
			self._lock(("state", name))
		state = self.states.get(name)
		return copy.deepcopy(state) if state else None

	def save_state(self, state, is_new):
		if is_new and state["payment_entry"] in self.states:
			raise errors.DuplicateKey()  # primary key / unique payment_entry
		self._undo(("state", state["payment_entry"], copy.deepcopy(self.states.get(state["payment_entry"]))))
		self.states[state["payment_entry"]] = copy.deepcopy(state)

	def find_audit_by_key(self, key):
		self.key_lookups += 1
		for ev in self.audit:
			if ev.get("idempotency_key") == key:
				return dict(ev)
		return None

	def insert_audit(self, event):
		with self._guard:
			key = event.get("idempotency_key")
			if key and any(e.get("idempotency_key") == key for e in self.audit):
				raise errors.DuplicateKey()
			row = dict(event)
			self.audit.append(row)
			self._undo(("audit", row))

	def list_audit(self, payment_entry, cycle=None, companies=None, start=0, limit=None):
		rows = [dict(e) for e in self.audit
			if e["payment_entry"] == payment_entry and (cycle is None or e["cycle"] == cycle)
			and (companies is None or e["company"] in companies)]
		return rows[start or 0:(start or 0) + limit] if limit else rows[start or 0:]

	def list_states(self, companies, stage, creator, submission_status, limit, start):
		rows = [s for s in self.states.values() if s["company"] in companies
			and (stage is None or s["stage"] == stage) and (creator is None or s["creator"] == creator)
			and (submission_status is None or s.get("submission_status") == submission_status)]
		rows.sort(key=lambda s: (s.get("last_submitted_on") or datetime.datetime.min, s["payment_entry"]), reverse=True)
		return [copy.deepcopy(r) for r in rows[start:start + limit]]

	def payment_document(self, name):
		return copy.deepcopy(self.pe_docs[name])

	def payment_snapshot_hash(self, name):
		return snap.snapshot_hash(self.pe_docs[name])

	def financial_writes_enabled(self):
		return self.writes

	def engine_submission_in_progress(self, name):
		return getattr(self._tx, "submitting", None) == name

	def submit_payment_entry(self, name):
		self.submit_calls.append(name)
		if self.submit_failures:
			failure = self.submit_failures.pop(0)
			if failure == "DEADLOCK":
				raise errors.TransactionAborted()
			raise errors.SubmissionFailed(failure)
		self._tx.submitting = name
		try:
			self.pes[name]["docstatus"] = 1
		finally:
			self._tx.submitting = None

	@contextmanager
	def transaction(self):
		outer = getattr(self._tx, "ctx", None)
		if outer is not None:
			yield
			return
		self._tx.ctx = {"locks": [], "undo": []}
		try:
			yield
		except BaseException:
			for item in reversed(self._tx.ctx["undo"]):
				self._apply_undo(item)
			raise
		finally:
			self._release()

	def commit(self):
		self.commits += 1
		self._release()

	def rollback(self):
		self.rollbacks += 1

	# ---- internals
	def _undo(self, item):
		tx = getattr(self._tx, "ctx", None)
		if tx is not None:
			tx["undo"].append(item)

	def _apply_undo(self, item):
		if item[0] == "state":
			if item[2] is None:
				self.states.pop(item[1], None)
			else:
				self.states[item[1]] = item[2]
		elif item[0] == "audit":
			with self._guard:
				self.audit[:] = [e for e in self.audit if e is not item[1]]
		elif item[0] == "notify":
			with self._guard:
				self.notifications[:] = [n for n in self.notifications if n is not item[1]]

	def _release(self):
		tx = getattr(self._tx, "ctx", None)
		if tx is None:
			return
		for key in reversed(tx["locks"]):
			self._locks[key].release()
		self._tx.ctx = None
