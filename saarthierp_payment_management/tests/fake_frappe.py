"""Minimal fake `frappe` for isolated Phase 1 tests (no site, no database, no Redis).

Installed into sys.modules before the code under test is imported. Refuses to install if a real frappe
module is already loaded, so these tests can never run inside the production Frappe environment.
"""

import datetime
import re
import sys
import types


class _dict(dict):
	def __getattr__(self, key):
		return self.get(key)

	def __setattr__(self, key, value):
		self[key] = value


class ValidationError(Exception):
	pass


class PermissionError(Exception):  # noqa: A001 - mirrors frappe.PermissionError
	pass


class DoesNotExistError(ValidationError):
	def __init__(self, *args, doctype=None, **kwargs):
		super().__init__(*args)
		self.doctype = doctype


class MandatoryError(ValidationError):
	pass


class UniqueValidationError(ValidationError):
	pass


class DuplicateEntryError(NameError):
	pass


class LinkExistsError(ValidationError):  # frappe/exceptions.py:176
	pass


class QueryDeadlockError(Exception):
	pass


class QueryTimeoutError(Exception):
	pass


class CallbackManager:
	def __init__(self):
		self._functions = []

	def add(self, fn):
		self._functions.append(fn)

	def run(self):
		# Like frappe.utils.CallbackManager.run in Frappe 16.56: in order, NO exception handling.
		while self._functions:
			self._functions.pop(0)()

	def reset(self):
		self._functions.clear()


class FakeDB:
	def __init__(self):
		self.calls = []
		self.before_commit = CallbackManager()
		self.after_commit = CallbackManager()
		self.after_rollback = CallbackManager()
		self.rows = {}  # (doctype) -> list of dict rows for get_values / count
		self.values = {}  # (doctype, name or frozen filters) -> dict

	def get_value(self, doctype, name, fields=None, as_dict=False, for_update=False):
		self.calls.append(("get_value", doctype, name, for_update))
		key = (doctype, name if isinstance(name, str) else tuple(sorted(name.items())))
		row = self.values.get(key)
		if not row:
			return None
		if isinstance(fields, str) and not as_dict:
			return row.get(fields)
		return _dict(row)

	def get_values(self, doctype, filters=None, fieldname="name", for_update=False, **kwargs):
		self.calls.append(("get_values", doctype, for_update))
		rows = [r for r in self.rows.get(doctype, []) if all(r.get(k) == v for k, v in (filters or {}).items())]
		return [(r.get(fieldname),) for r in rows]

	def count(self, doctype, filters=None):
		return len([r for r in self.rows.get(doctype, []) if all(r.get(k) == v for k, v in (filters or {}).items())])

	def escape(self, value):
		return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"

	def savepoint(self, name):
		self.calls.append(("savepoint", name))

	def rollback(self, save_point=None):
		self.calls.append(("rollback", save_point))
		if not save_point:  # Frappe 16.56 Database.rollback: a full rollback discards queued commit callbacks
			self.before_commit.reset()
			self.after_commit.reset()

	def commit(self):
		# Frappe 16.56 Database.commit: before_commit callbacks, SQL COMMIT, then after_commit callbacks, which run
		# AFTER the data is committed and are not exception-handled (an exception there escapes to the caller).
		self.before_commit.run()
		self.calls.append(("commit",))
		self.after_commit.run()

	def exists(self, doctype, name):
		return (doctype, name) in self.values


class Document:
	def __init__(self, *args, **kwargs):
		self._before = None
		self.flags = _dict()
		if len(args) >= 2 and isinstance(args[0], str):
			# frappe.get_doc(doctype, name) -> controller(doctype, name) -> load_from_db (like Frappe)
			self.doctype, self.name = args[0], args[1]
			self._new = False
			self.load_from_db()
			return
		data = args[0] if args and isinstance(args[0], dict) else kwargs
		self.__dict__.update(data)
		self._new = True

	def load_from_db(self):
		"""Simulates Frappe's load_from_db: row from frappe.db.values, or Frappe's NAMED not-found message."""
		fr = sys.modules["frappe"]
		row = fr.db.values.get((self.doctype, self.name))
		if not row:
			fr.throw(f"{self.doctype} {self.name} not found", fr.DoesNotExistError(doctype=self.doctype))
		self.__dict__.update(row)
		return self

	def is_new(self):
		return self._new

	def get(self, key, default=None):
		return self.__dict__.get(key, default)

	def get_doc_before_save(self):
		return self._before


def install():
	existing = sys.modules.get("frappe")
	if existing is not None:
		if getattr(existing, "_is_fake", False):
			return existing
		raise RuntimeError("A real frappe module is loaded: refusing to run isolated tests.")

	fr = types.ModuleType("frappe")
	fr._is_fake = True
	for exc in (ValidationError, PermissionError, DoesNotExistError, MandatoryError, UniqueValidationError,
		DuplicateEntryError, QueryDeadlockError, QueryTimeoutError, LinkExistsError):
		setattr(fr, exc.__name__, exc)
	fr._dict = _dict
	fr.flags = _dict()
	fr.conf = _dict()
	fr.session = _dict(user="Administrator")
	fr.local = types.SimpleNamespace(response=_dict(), message_log=[])
	fr._ = lambda text, *a, **k: text
	fr._roles = {}
	fr._headers = {}
	fr._whitelisted = {}
	fr._docs = {}
	fr._user_permissions = []
	fr._error_logs = []
	fr.db = FakeDB()

	def throw(msg, exc=ValidationError, *args, **kwargs):
		fr.local.message_log.append(msg)  # like frappe.msgprint: the message is returned to the client
		if isinstance(exc, BaseException):
			exc.args = (msg,)
			raise exc
		raise exc(msg)

	def clear_last_message():
		if fr.local.message_log:
			fr.local.message_log.pop()

	def whitelist(allow_guest=False, xss_safe=False, methods=None):
		def deco(fn):
			fr._whitelisted[fn.__name__] = {"allow_guest": allow_guest, "methods": methods}
			return fn
		return deco

	def get_all(doctype, filters=None, fields=None, **kwargs):
		if doctype == "User Permission":
			rows = [r for r in fr._user_permissions
				if all(r.get(k) == v for k, v in (filters or {}).items())]
			return [_dict(r) for r in rows]
		return []

	def get_doc(*args, **kwargs):
		if args and isinstance(args[0], dict):
			return fr._doc_factory(args[0])
		key = (args[0], args[1])
		if key not in fr._docs:
			raise DoesNotExistError(key)
		return fr._docs[key]

	def log_error(title=None, **kwargs):
		fr._error_logs.append(title)
		return _dict(name=f"ERR-{len(fr._error_logs)}")

	fr.throw = throw
	fr.whitelist = whitelist
	fr.get_all = get_all
	fr.get_doc = get_doc
	fr._doc_factory = lambda data: Document(data)
	fr.get_roles = lambda user=None: list(fr._roles.get(user or fr.session.user, []))
	fr.get_request_header = lambda name, default=None: fr._headers.get(name, default)
	fr._has_permission = lambda *a, **k: True
	fr.has_permission = lambda *a, **k: fr._has_permission(*a, **k)
	fr.clear_last_message = clear_last_message
	fr.parse_json = lambda v: __import__("json").loads(v) if isinstance(v, str) else v
	fr.read_only = lambda: (lambda fn: fn)
	fr._original_calls = []
	fr._enqueued = []
	fr.enqueue = lambda method, **kwargs: fr._enqueued.append((method, kwargs))

	def _recorder(name, result):
		def fn(*args, **kwargs):
			fr._original_calls.append((name, args, kwargs))
			return result
		return fn

	desk = types.ModuleType("frappe.desk")
	search = types.ModuleType("frappe.desk.search")
	search.search_link = _recorder("search_link", ["ORIGINAL"])
	search.search_widget = _recorder("search_widget", ["ORIGINAL"])
	notifications = types.ModuleType("frappe.desk.notifications")
	notifications.get_open_count = _recorder("get_open_count", {"count": "ORIGINAL"})
	form = types.ModuleType("frappe.desk.form")
	linked_with = types.ModuleType("frappe.desk.form.linked_with")
	linked_with.get_linked_docs = _recorder("get_linked_docs", {"ORIGINAL": True})
	linked_with.get_linked_doctypes = lambda doctype=None: dict(fr._linked_doctypes)
	linked_with.MAX_LINKED_DOCUMENTS_LISTED = 500
	fr._blockers = {"docs": [], "error": None}

	def _walk(name):
		def fn(*args, **kwargs):
			fr._original_calls.append((name, args, kwargs))
			if fr._blockers["error"]:
				raise fr._blockers["error"]
			docs = list(fr._blockers["docs"])
			if name == "collect_deletion_blockers":
				limit = kwargs.get("limit")
				if limit and len(docs) > limit:
					return [], True  # like Frappe (linked_with.py:487-519): past the cap, EMPTY list + truncated
				return docs, False
			if name == "get_linked_docs_to_delete":
				if len(docs) > linked_with.MAX_LINKED_DOCUMENTS_LISTED:
					return {"docs": [], "count": 0, "truncated": True}  # like Frappe (linked_with.py:478-484)
				return {"docs": docs, "count": len(docs), "truncated": False}
			return None
		return fn
	linked_with.get_linked_docs_to_delete = _walk("get_linked_docs_to_delete")
	linked_with.collect_deletion_blockers = _walk("collect_deletion_blockers")
	linked_with.delete_all_linked_docs = _walk("delete_all_linked_docs")
	fr._linked_doctypes = {}
	doctype_pkg = types.ModuleType("frappe.desk.doctype")
	dc_pkg = types.ModuleType("frappe.desk.doctype.dashboard_chart")
	dashboard_chart = types.ModuleType("frappe.desk.doctype.dashboard_chart.dashboard_chart")
	dashboard_chart.get = _recorder("dashboard_chart.get", {"ORIGINAL": True})
	client = types.ModuleType("frappe.client")
	client.validate_link_and_fetch = _recorder("validate_link_and_fetch", {"name": "ORIGINAL"})
	# Phase 2.0: frappe.desk.reportview.build_match_conditions (Frappe 16.56 desk/reportview.py:1008) — Payment Entry's own
	# row-level conditions as SQL text. Tests set fr._pe_match (a string, or an exception instance to raise).
	reportview = types.ModuleType("frappe.desk.reportview")
	fr._pe_match = ""
	fr._match_calls = []

	def build_match_conditions(doctype, user=None, as_condition=True):
		fr._match_calls.append((doctype, user, as_condition))
		if isinstance(fr._pe_match, BaseException):
			raise fr._pe_match
		return fr._pe_match

	reportview.build_match_conditions = build_match_conditions
	desk.reportview = reportview
	desk.search, desk.notifications, desk.form, desk.doctype = search, notifications, form, doctype_pkg
	form.linked_with, doctype_pkg.dashboard_chart, dc_pkg.dashboard_chart = linked_with, dc_pkg, dashboard_chart
	fr.desk, fr.client = desk, client
	fr.get_meta = lambda doctype: _dict(get_dashboard_data=lambda: _dict(transactions=fr._dashboard_transactions))
	fr._dashboard_transactions = []
	fr.log_error = log_error
	fr._log_records = []  # (logger module, level, message) written through frappe.logger

	class _Logger:
		def __init__(self, module):
			self.module = module

		def _rec(self, level, msg, *a, **k):
			fr._log_records.append((self.module, level, msg))

		def error(self, msg, *a, **k):
			self._rec("error", msg)

		def warning(self, msg, *a, **k):
			self._rec("warning", msg)

		def info(self, msg, *a, **k):
			self._rec("info", msg)

	fr.logger = lambda module=None, with_more_info=False, allow_site=True, **k: _Logger(module)

	utils = types.ModuleType("frappe.utils")
	utils.now_datetime = lambda: datetime.datetime(2026, 11, 18, 6, 0, 0)
	utils.strip_html = lambda text: re.sub(r"<[^>]+>", "", text or "")
	model = types.ModuleType("frappe.model")
	document = types.ModuleType("frappe.model.document")
	document.Document = Document
	model.document = document
	fr.utils, fr.model = utils, model
	sys.modules.update({"frappe": fr, "frappe.utils": utils, "frappe.model": model, "frappe.model.document": document,
		"frappe.desk": desk, "frappe.desk.search": search, "frappe.desk.notifications": notifications,
		"frappe.desk.form": form, "frappe.desk.form.linked_with": linked_with, "frappe.desk.doctype": doctype_pkg,
		"frappe.desk.doctype.dashboard_chart": dc_pkg, "frappe.desk.doctype.dashboard_chart.dashboard_chart": dashboard_chart,
		"frappe.client": client, "frappe.desk.reportview": reportview})
	return fr
