"""Phase 1.3 static checks (AST/source inspection; no application code executed beyond imports)."""

import ast
import pathlib
import unittest

from saarthierp_payment_management import tests  # noqa: F401
from saarthierp_payment_management import config, frappe_overrides

PKG = pathlib.Path(__file__).resolve().parents[1]
APP = PKG  # standalone app: hooks.py is in the package
DOCTYPES = PKG / "saarthierp_payment_management" / "doctype"
# The DocType controllers are inside PKG in the standalone layout, so rglob already includes them.
APP_CODE = [p for p in PKG.rglob("*.py") if "tests" not in p.relative_to(PKG).parts]
CONTROLLERS = [
	DOCTYPES / "saarthierp_payment_workflow_state" / "saarthierp_payment_workflow_state.py",
	DOCTYPES / "saarthierp_payment_workflow_audit_log" / "saarthierp_payment_workflow_audit_log.py",
]


def attr_chain(node):
	parts = []
	while isinstance(node, ast.Attribute):
		parts.append(node.attr)
		node = node.value
	if isinstance(node, ast.Name):
		parts.append(node.id)
	return list(reversed(parts))


def function(path, name):
	return next(n for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.FunctionDef) and n.name == name)


class TestNoGlobalMonkeypatch(unittest.TestCase):
	def test_no_assignment_to_frappe_module_attributes(self):
		"""Only request-local state (frappe.local.*, frappe.flags[...]) may be written; never frappe.<fn> = ..."""
		for path in APP_CODE:
			for node in ast.walk(ast.parse(path.read_text())):
				targets = node.targets if isinstance(node, ast.Assign) else (
					[node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else [])
				for target in targets:
					chain = attr_chain(target) if isinstance(target, ast.Attribute) else []
					if chain[:1] == ["frappe"]:
						self.assertIn(chain[1], ("local", "flags"), f"{path.name}: assigns {'.'.join(chain)}")

	def test_no_setattr_on_frappe(self):
		for path in APP_CODE:
			for node in ast.walk(ast.parse(path.read_text())):
				if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "setattr" and node.args:
					self.assertNotEqual(attr_chain(node.args[0])[:1], ["frappe"], path.name)


class TestReadGuard(unittest.TestCase):
	def test_both_controllers_guard_load_from_db(self):
		for path in CONTROLLERS:
			fn = function(path, "load_from_db")
			calls = {".".join(attr_chain(n.func)) for n in ast.walk(fn) if isinstance(n, ast.Call)}
			self.assertIn("saarthierp_access.enforce_read", calls, path.name)
			self.assertIn("frappe.clear_last_message", calls, path.name)

	def test_policy_denies_guest_first(self):
		fn = function(PKG / "permissions.py", "can_read")
		first = fn.body[1]  # after `user = user or frappe.session.user`
		self.assertIn("GUEST", ast.unparse(first.test))

	def test_state_policy_uses_live_payment_entry_company(self):
		src = ast.unparse(function(PKG / "permissions.py", "can_read"))
		self.assertIn("frappe.db.get_value(PAYMENT_ENTRY", src)
		self.assertIn("pe.company not in _companies", src)

	def test_historical_filter_uses_event_company(self):
		src = ast.unparse(function(PKG / "workflow" / "engine.py", "audit_history"))
		self.assertIn("ev.get('company') in companies", src)
		self.assertNotIn("_authorize_view", src)  # no current-PE authorisation, no current-PE data

	def test_audit_rows_never_updated(self):
		"""The store only inserts audit events; it never loads one by name to change it."""
		src = (PKG / "workflow" / "store.py").read_text()
		self.assertNotIn("get_doc(AUDIT_DOCTYPE,", src)
		self.assertEqual(src.count('"doctype": AUDIT_DOCTYPE'), 1)

	def test_realtime_suppressed_for_all_saarthierp_writes(self):
		src = (PKG / "workflow" / "store.py").read_text()
		self.assertEqual(src.count("flags.notify_update = False"), 3)


class TestOverridesRegistration(unittest.TestCase):
	def test_hooks_register_exactly_the_scoped_overrides(self):
		hooks = ast.parse((APP / "hooks.py").read_text())
		node = next(n for n in hooks.body if isinstance(n, ast.Assign) and n.targets[0].id == "override_whitelisted_methods")
		self.assertEqual(ast.literal_eval(node.value), frappe_overrides.OVERRIDES)

	def test_every_override_delegates_to_frappe_original(self):
		path = PKG / "frappe_overrides.py"
		originals = {"linked_with_get": "_linked_with.get_linked_docs", "get_open_count": "_notifications.get_open_count",
			"dashboard_chart_get": "_dashboard_chart.get", "search_link": "_search.search_link",
			"search_widget": "_search.search_widget", "validate_link_and_fetch": "_client.validate_link_and_fetch"}
		for name, original in originals.items():
			fn = function(path, name)
			calls = {".".join(attr_chain(n.func)) for n in ast.walk(fn) if isinstance(n, ast.Call)}
			self.assertIn(original, calls, name)
			decorators = {ast.unparse(d) for d in fn.decorator_list}
			self.assertTrue(any(d.startswith("frappe.whitelist") for d in decorators), name)

	def test_overrides_only_touch_protected_doctypes(self):
		src = (PKG / "frappe_overrides.py").read_text()
		self.assertIn("PROTECTED_DOCTYPES", src)
		self.assertNotIn("ignore_permissions=True", src)


class TestFinancialWritesStillOff(unittest.TestCase):
	def test_default_off(self):
		self.assertFalse(config.financial_writes_enabled({}))


if __name__ == "__main__":
	unittest.main()
