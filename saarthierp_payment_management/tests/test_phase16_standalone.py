"""Phase 1.6 static checks: standalone app metadata, no amba_garments dependency, hook/asset/API wiring.

Static: AST / file inspection only (no Frappe, no site).
"""

import ast
import json
import pathlib
import re
import tomllib
import unittest

from saarthierp_payment_management import tests  # noqa: F401
from saarthierp_payment_management import access, adoption, frappe_overrides
from saarthierp_payment_management.constants import GOVERNED_ROLES

PKG = pathlib.Path(__file__).resolve().parents[1]
REPO = PKG.parent
MODULE_DIR = PKG / "saarthierp_payment_management"
DOCTYPES = MODULE_DIR / "doctype"
PAGE_DIR = MODULE_DIR / "page" / "payment_management"
PORTAL_JS = PAGE_DIR / "payment_management.js"
HOME_JS = PKG / "public" / "js" / "saarthierp_payment_management_home.bundle.js"
TEXT_SUFFIXES = {".py", ".json", ".js", ".css", ".txt", ".toml", ".svg", ".md"}


def hooks_tree():
	return ast.parse((PKG / "hooks.py").read_text())


def hook(name):
	node = next(n for n in hooks_tree().body if isinstance(n, ast.Assign) and n.targets[0].id == name)
	return ast.literal_eval(node.value)


def resolve(dotted):
	"""(module file, function name) exists and defines the function (AST), without importing frappe-bound code."""
	module, _, func = dotted.rpartition(".")
	path = REPO / (module.replace(".", "/") + ".py")
	if not path.exists():
		return False
	return any(isinstance(n, ast.FunctionDef) and n.name == func for n in ast.parse(path.read_text()).body)


def whitelist_methods(path, func):
	"""The `methods=` list of @frappe.whitelist on `func`, or None if not whitelisted."""
	tree = ast.parse(path.read_text())
	fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == func), None)
	if fn is None:
		return None
	for dec in fn.decorator_list:
		if isinstance(dec, ast.Call) and getattr(dec.func, "attr", None) == "whitelist":
			for kw in dec.keywords:
				if kw.arg == "methods":
					return ast.literal_eval(kw.value)
			return ["ALL"]
		if getattr(dec, "attr", None) == "whitelist":
			return ["ALL"]
	return None


def all_files():
	return [p for p in REPO.rglob("*") if p.is_file() and "__pycache__" not in p.parts]


class TestAppMetadata(unittest.TestCase):
	def test_hooks_identity(self):
		self.assertEqual(hook("app_name"), "saarthierp_payment_management")
		self.assertEqual(hook("app_title"), "SaarthiERP Payment Management")
		self.assertEqual(hook("required_apps"), ["frappe/erpnext"])  # only ERPNext; no amba_garments/india_compliance

	def test_modules_txt_and_module_folder(self):
		self.assertEqual((PKG / "modules.txt").read_text().strip(), "SaarthiERP Payment Management")
		self.assertTrue((MODULE_DIR / "__init__.py").exists())
		self.assertTrue((MODULE_DIR / ".frappe").exists())

	def test_pyproject(self):
		meta = tomllib.loads((REPO / "pyproject.toml").read_text())
		self.assertEqual(meta["project"]["name"], "saarthierp_payment_management")
		self.assertEqual(meta["project"]["dynamic"], ["version"])
		self.assertEqual(meta["build-system"]["build-backend"], "flit_core.buildapi")
		# PEP 440 release or pre-release (e.g. 0.1.1-rc.2 is packaged as 0.1.1rc2)
		self.assertRegex((PKG / "__init__.py").read_text(), r'__version__ = "\d+\.\d+\.\d+((a|b|rc)\d+)?"')
		for name in ("README.md", "NOTICE.txt"):
			self.assertTrue((REPO / name).exists(), name)

	def test_patches(self):
		lines = [ln.strip() for ln in (PKG / "patches.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")]
		pre, post = lines.index("[pre_model_sync]"), lines.index("[post_model_sync]")
		adopt = "saarthierp_payment_management.patches.adopt_existing_doctypes"
		roles = "saarthierp_payment_management.patches.create_saarthierp_payment_roles"
		backfill = "saarthierp_payment_management.patches.backfill_pending_checkpoints"
		self.assertTrue(pre < lines.index(adopt) < post)
		self.assertGreater(lines.index(roles), post)
		self.assertGreater(lines.index(backfill), lines.index(roles))
		for entry in (adopt, roles, backfill):
			self.assertTrue(resolve(entry + ".execute"), entry)

	def test_doctypes_owned_by_module(self):
		for name in adoption.DOCTYPES:
			d = adoption.app_definition(name)
			self.assertEqual(d["name"], name)
			self.assertEqual(d["module"], "SaarthiERP Payment Management")

	def test_page_definition(self):
		page = json.loads((PAGE_DIR / "payment_management.json").read_text())
		self.assertEqual(page["name"], access.PAGE_NAME)
		self.assertEqual(page["module"], "SaarthiERP Payment Management")
		self.assertEqual(page["standard"], "Yes")
		self.assertEqual({r["role"] for r in page["roles"]}, set(GOVERNED_ROLES))  # exactly the four roles


class TestNoAmbaDependency(unittest.TestCase):
	def test_no_runtime_import_of_other_custom_apps(self):
		for path in REPO.rglob("*.py"):
			for node in ast.walk(ast.parse(path.read_text())):
				names = []
				if isinstance(node, ast.Import):
					names = [a.name for a in node.names]
				elif isinstance(node, ast.ImportFrom) and node.level == 0:
					names = [node.module or ""]
				for name in names:
					root = name.split(".")[0]
					self.assertNotIn(root, ("amba_garments", "india_compliance", "saarthi_home", "hrms", "lending"),
						f"{path.relative_to(REPO)} imports {name}")

	def test_no_amba_api_route_or_asset_reference(self):
		"""No file of the app (code, hooks, JSON, JS, CSS, assets) points at amba_garments routes, methods or assets."""
		pattern = re.compile(r"amba_garments|/assets/amba|saarthierp_payments\b|saarthi_erp\.")
		allowed = {PKG / "adoption.py"}  # documents the previous owner module by name, in a docstring
		for path in all_files():
			parts = path.relative_to(REPO).parts
			# docs/ is documentation (the migration guide must name the previous app); tests keep historical provenance.
			if path.suffix not in TEXT_SUFFIXES or path in allowed or "tests" in parts or parts[0] == "docs":
				continue
			self.assertIsNone(pattern.search(path.read_text()), str(path.relative_to(REPO)))

	def test_adoption_refers_to_previous_module_only_as_data(self):
		self.assertEqual(adoption.ALLOWED_PREVIOUS_MODULES, ("Amba Garments",))
		tree = ast.parse((PKG / "adoption.py").read_text())
		imports = [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]
		self.assertFalse(any("amba" in ast.unparse(n) for n in imports))


class TestHookWiring(unittest.TestCase):
	def test_every_hook_target_exists_in_this_app(self):
		targets = []
		for ev in hook("doc_events").values():
			targets += list(ev.values())
		targets += list(hook("permission_query_conditions").values()) + list(hook("has_permission").values())
		targets += list(hook("override_whitelisted_methods").values())
		targets += hook("extend_bootinfo")
		targets += [hook("before_install"), hook("after_install"), hook("before_uninstall"), *hook("after_migrate")]
		targets += [t["has_permission"] for t in hook("add_to_apps_screen")]
		for dotted in targets:
			self.assertTrue(dotted.startswith("saarthierp_payment_management."), dotted)
			self.assertTrue(resolve(dotted), dotted)

	def test_overrides_identical_to_module_map(self):
		self.assertEqual(hook("override_whitelisted_methods"), frappe_overrides.OVERRIDES)
		self.assertEqual(len(frappe_overrides.OVERRIDES), 8)

	def test_apps_screen_entry(self):
		(entry,) = hook("add_to_apps_screen")
		self.assertEqual(entry["route"], access.APP_ROUTE)
		logo = entry["logo"].replace("/assets/saarthierp_payment_management/", "")
		self.assertTrue((PKG / "public" / logo).exists(), logo)

	def test_home_bundle_registered_and_present(self):
		self.assertEqual(hook("app_include_js"), [HOME_JS.name])
		self.assertTrue(HOME_JS.name.endswith(".bundle.js"))  # content-hashed by bench build (no stale cache)
		self.assertTrue(HOME_JS.exists())


class TestFrontendContract(unittest.TestCase):
	def test_portal_js_calls_only_existing_whitelisted_endpoints(self):
		js = PORTAL_JS.read_text()
		reads = set(re.findall(r'SEPM_API \+ "(\w+)"', js))
		self.assertEqual(reads, {"get_portal_context", "get_dashboard", "list_my_payments", "list_payments",
			"get_payment", "get_role_overview"})
		for name in reads:
			self.assertEqual(whitelist_methods(PKG / "portal.py", name), ["GET"], name)
		actions = set(re.findall(r"^\t\t\t(\w+): \{ label:", js, re.M))
		self.assertEqual(actions, {"submit_for_verification", "verify", "return", "approve", "reject", "retry_submission"})
		api_names = {"return": "return_to_creator"}  # api.py exposes `return` under a non-keyword name
		for action in actions:
			# The JS posts to api.<action>; `return` is a Python keyword, so it must map through api.py's alias.
			fn = api_names.get(action, action)
			self.assertEqual(whitelist_methods(PKG / "api.py", fn), ["POST"], fn)

	def test_return_action_endpoint_name(self):
		"""The JS posts `api.<action>`; the verifier return endpoint must exist under that exact name."""
		self.assertIsNotNone(whitelist_methods(PKG / "api.py", "return_to_creator"))
		js = PORTAL_JS.read_text()
		self.assertIn('"return_to_creator"', js)

	def test_no_html_injection_sinks(self):
		for path in (PORTAL_JS, HOME_JS):
			text = path.read_text()
			for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", ".html(", "eval("):
				self.assertNotIn(sink, text, f"{sink} in {path.name}")

	def test_routes_agree(self):
		for path in (PORTAL_JS, HOME_JS):
			self.assertIn('"payment-management"', path.read_text())
		self.assertIn(f'"{access.APP_ROUTE}"', HOME_JS.read_text())
		self.assertIn('"saarthierp_payment_management"', HOME_JS.read_text())  # boot key = boot.BOOT_KEY

	def test_back_to_home_present(self):
		js = PORTAL_JS.read_text()
		self.assertIn('__("Back to Home")', js)
		self.assertIn('const SEPM_HOME = "/desk";', js)

	def test_actions_are_post_with_csrf_and_idempotency_key(self):
		js = PORTAL_JS.read_text()
		self.assertIn('"X-Frappe-CSRF-Token": frappe.csrf_token', js)
		self.assertIn("idempotency_key: key", js)
		self.assertIn("expected_version: wf.version || 0", js)
