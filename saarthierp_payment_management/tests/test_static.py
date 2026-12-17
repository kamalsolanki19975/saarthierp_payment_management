"""Static source and DocType-definition validation (no execution of application code paths)."""

import ast
import json
import pathlib
import re
import unittest

from saarthierp_payment_management import tests  # noqa: F401
from saarthierp_payment_management.constants import AUDIT_DOCTYPE, STATE_DOCTYPE
from saarthierp_payment_management.workflow import engine, store
from saarthierp_payment_management.workflow import states as S

PKG = pathlib.Path(__file__).resolve().parents[1]  # .../saarthierp_payment_management (python package)
APP = PKG  # hooks.py and patches.txt live in the package itself (standalone app)
DOCTYPES = PKG / "saarthierp_payment_management" / "doctype"
PURE_MODULES = ["constants.py", "config.py", "role_guard.py", "workflow/states.py", "workflow/rules.py",
	"workflow/errors.py", "workflow/snapshot.py", "workflow/engine.py"]
ALLOWED_FIELDTYPES = {"Link", "Data", "Select", "Check", "Int", "Datetime", "Small Text", "Code", "Section Break", "Column Break"}
KNOWN_LINK_TARGETS = {"Payment Entry", "Company", "User", STATE_DOCTYPE}
FINANCIAL_NAME = re.compile(r"amount|balance|outstanding|total|party|supplier|currency|rate|gl_|ledger", re.I)


def own_files(include_tests=True):
	# The DocType controllers are inside PKG in the standalone layout, so rglob already includes them.
	return sorted(p for p in PKG.rglob("*.py") if include_tests or "tests" not in p.relative_to(PKG).parts)


def load_doctype(folder):
	return json.loads((DOCTYPES / folder / f"{folder}.json").read_text())


def imports_of(path):
	tree = ast.parse(path.read_text())
	names = set()
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			names |= {a.name.split(".")[0] for a in node.names}
		elif isinstance(node, ast.ImportFrom) and node.module:
			names.add(node.module.split(".")[0])
	return names


def function_exists(dotted):
	module, func = dotted.rsplit(".", 1)
	path = APP.parent / (module.replace(".", "/") + ".py")
	if not path.exists():
		return False
	return any(isinstance(n, ast.FunctionDef) and n.name == func for n in ast.parse(path.read_text()).body)


class TestSource(unittest.TestCase):
	def test_all_files_compile(self):
		for path in own_files():
			compile(path.read_text(), str(path), "exec")

	def test_pure_modules_do_not_import_frappe(self):
		for rel in PURE_MODULES:
			self.assertNotIn("frappe", imports_of(PKG / rel), rel)

	def test_no_raw_sql_and_no_secrets(self):
		for path in own_files(include_tests=False):
			text = path.read_text()
			for node in ast.walk(ast.parse(text)):  # code only: docstrings may name these as known limitations
				if isinstance(node, ast.Attribute) and node.attr in ("sql", "set_value", "multisql"):
					is_db = isinstance(node.value, ast.Attribute) and node.value.attr == "db"
					# Phase 1.6, single justified exception: adoption.py changes tabDocType.module (DocType metadata, not
					# workflow or audit data) with one db.set_value. Raw SQL stays forbidden everywhere.
					if is_db and node.attr == "set_value" and path.name == "adoption.py":
						continue
					self.assertFalse(is_db, f"db.{node.attr} used in {path.name}")
			self.assertIsNone(re.search(r"(password|api_key|secret_key|token)\s*=\s*['\"]", text, re.I), path.name)

	def test_db_set_value_exception_is_metadata_only(self):
		"""The adoption exception writes exactly one field of DocType records and nothing else."""
		tree = ast.parse((PKG / "adoption.py").read_text())
		calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
			and n.func.attr == "set_value"]
		self.assertEqual(len(calls), 1)
		self.assertEqual(ast.literal_eval(calls[0].args[0]), "DocType")
		self.assertEqual(ast.literal_eval(calls[0].args[2]), "module")

	def test_no_accounting_writes(self):
		"""Phase 1 never writes ledger tables; the only submit() call is behind the financial-write switch."""
		for path in own_files(include_tests=False):
			text = path.read_text()
			for forbidden in ("GL Entry", "Payment Ledger Entry", ".cancel(", "make_gl_entries"):
				self.assertFalse(forbidden in text, f"{forbidden} in {path.name}")
		submit_users = [p.name for p in own_files(include_tests=False) if ".submit()" in p.read_text()]
		self.assertEqual(submit_users, ["store.py"])

	def test_hooks_registered_functions_exist(self):
		hooks = ast.parse((APP / "hooks.py").read_text())
		doc_events = next(n for n in hooks.body if isinstance(n, ast.Assign) and n.targets[0].id == "doc_events")
		events = ast.literal_eval(doc_events.value)
		ours = {dt: ev for dt, ev in events.items() if any("saarthierp_payment_management" in v for v in ev.values())}
		self.assertEqual(set(ours), {"Payment Entry", "User", "Role", "Role Profile"})
		self.assertNotIn("Bank Account", events)  # owner decision D-04: bank master changes never touch the workflow
		self.assertEqual(set(ours["User"]), {"before_validate", "validate", "on_trash"})
		self.assertEqual(set(ours["Role Profile"]), {"before_validate", "validate"})
		self.assertEqual(set(ours["Role"]), {"before_validate", "on_trash", "before_rename"})
		for name in ("permission_query_conditions", "has_permission"):
			node = next(n for n in hooks.body if isinstance(n, ast.Assign) and n.targets[0].id == name)
			mapping = ast.literal_eval(node.value)
			self.assertEqual(set(mapping), {STATE_DOCTYPE, AUDIT_DOCTYPE}, name)
			for dotted in mapping.values():
				self.assertTrue(function_exists(dotted), dotted)
		self.assertEqual(set(ours["Payment Entry"]), {"on_update", "on_submit", "on_cancel", "on_trash", "before_submit"})  # on_trash: Phase 1.4; before_submit: rc.4 D-1
		for ev in ours.values():
			for dotted in ev.values():
				self.assertTrue(function_exists(dotted), dotted)
		# Standalone app (Phase 1.6): only SaarthiERP registrations, nothing from Amba Garments.
		self.assertEqual(set(events), set(ours))
		self.assertNotIn("amba", (APP / "hooks.py").read_text().lower())

	def test_bootstrap_is_cli_only(self):
		"""D-01: the bootstrap is not whitelisted and not wired to any hook or route."""
		tree = ast.parse((PKG / "role_authority.py").read_text())
		fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "bootstrap_platform_super_admin")
		self.assertEqual(fn.decorator_list, [])
		uses = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "whitelist"]
		self.assertEqual(uses, [], "frappe.whitelist used in role_authority.py")
		for path in [APP / "hooks.py", PKG / "api.py"]:
			self.assertNotIn("bootstrap_platform_super_admin", path.read_text(), path.name)

	def test_role_guard_denies_guest_and_allows_administrator(self):
		"""Guest is always refused; Administrator is explicitly permitted."""
		text = (PKG / "role_guard.py").read_text()
		self.assertIn("actor == GUEST", text)
		self.assertIn("if actor == ADMINISTRATOR:\n\t\treturn", text)

	def test_patch_registered(self):
		lines = [ln.strip() for ln in (APP / "patches.txt").read_text().splitlines()]
		entry = "saarthierp_payment_management.patches.create_saarthierp_payment_roles"
		backfill = "saarthierp_payment_management.patches.backfill_pending_checkpoints"
		self.assertIn(entry, lines)
		self.assertGreater(lines.index(entry), lines.index("[post_model_sync]"))
		self.assertGreater(lines.index(backfill), lines.index(entry))
		for patch in (entry, backfill):
			self.assertTrue(function_exists(patch + ".execute"))


class TestDocTypeDefinitions(unittest.TestCase):
	FOLDERS = {"saarthierp_payment_workflow_state": STATE_DOCTYPE, "saarthierp_payment_workflow_audit_log": AUDIT_DOCTYPE}

	def test_structure(self):
		for folder, name in self.FOLDERS.items():
			d = load_doctype(folder)
			self.assertEqual(d["name"], name)
			self.assertEqual(d["module"], "SaarthiERP Payment Management")
			self.assertEqual(d["doctype"], "DocType")
			names = [f["fieldname"] for f in d["fields"]]
			self.assertEqual(len(names), len(set(names)), folder)
			self.assertEqual(d["field_order"], names, folder)
			self.assertEqual((d["allow_import"], d["allow_rename"], d["in_create"]), (0, 0, 1), folder)
			self.assertTrue((DOCTYPES / folder / "__init__.py").exists())

	def test_controller_class_names(self):
		for folder, name in self.FOLDERS.items():
			tree = ast.parse((DOCTYPES / folder / f"{folder}.py").read_text())
			classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
			self.assertEqual(classes, [name.replace(" ", "").replace("-", "")])

	def test_field_types_links_selects(self):
		for folder in self.FOLDERS:
			for f in load_doctype(folder)["fields"]:
				self.assertIn(f["fieldtype"], ALLOWED_FIELDTYPES, f["fieldname"])
				if f["fieldtype"] == "Link":
					self.assertIn(f["options"], KNOWN_LINK_TARGETS, f["fieldname"])
				if f["fieldtype"] == "Select":
					opts = f["options"].split("\n")
					if "default" in f:
						self.assertIn(f["default"], opts, f["fieldname"])
				if f["fieldtype"] not in ("Section Break", "Column Break"):
					self.assertEqual(f.get("read_only"), 1, f["fieldname"])

	def test_no_financial_values_stored(self):
		for folder in self.FOLDERS:
			for f in load_doctype(folder)["fields"]:
				self.assertNotIn(f["fieldtype"], ("Currency", "Float", "Percent"), f["fieldname"])
				if f["fieldname"] not in ("payment_entry", *engine.REVIEW_CHECKPOINT_FIELDS):
					self.assertIsNone(FINANCIAL_NAME.search(f["fieldname"]), f["fieldname"])

	def test_no_role_can_write(self):
		for folder in self.FOLDERS:
			for perm in load_doctype(folder)["permissions"]:
				for right in ("create", "write", "delete", "submit", "cancel", "amend", "import", "set_user_permissions"):
					self.assertFalse(perm.get(right), f"{folder}: {perm['role']} has {right}")

	def test_uniqueness_and_naming(self):
		state = load_doctype("saarthierp_payment_workflow_state")
		pe = next(f for f in state["fields"] if f["fieldname"] == "payment_entry")
		self.assertEqual((state["autoname"], pe["reqd"], pe["unique"], pe["options"]), ("field:payment_entry", 1, 1, "Payment Entry"))
		audit = load_doctype("saarthierp_payment_workflow_audit_log")
		key = next(f for f in audit["fields"] if f["fieldname"] == "idempotency_key")
		self.assertEqual(key["unique"], 1)
		indexed = {f["fieldname"] for f in audit["fields"] if f.get("search_index")}
		self.assertTrue({"payment_entry", "workflow_state", "company", "actor", "event_time"} <= indexed)

	def test_definitions_match_engine(self):
		state = load_doctype("saarthierp_payment_workflow_state")
		data = [f["fieldname"] for f in state["fields"] if f["fieldtype"] not in ("Section Break", "Column Break")]
		self.assertEqual(set(data), set(engine.STATE_FIELDS))
		stage = next(f for f in state["fields"] if f["fieldname"] == "stage")
		self.assertEqual(tuple(stage["options"].split("\n")), S.ALL_STATES)
		audit = load_doctype("saarthierp_payment_workflow_audit_log")
		afields = {f["fieldname"] for f in audit["fields"]}
		self.assertEqual(set(store.AUDIT_FIELDS) - {"name"}, afields - {"column_break_actor", "section_details", "section_request"})
		etype = next(f for f in audit["fields"] if f["fieldname"] == "event_type")
		self.assertEqual(tuple(etype["options"].split("\n")), S.EVENT_TYPES)


if __name__ == "__main__":
	unittest.main()
