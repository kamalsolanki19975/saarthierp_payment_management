"""Phase 1.7 / 1.7.1 / 2.2 / release checks for 0.2.0: proprietary metadata, version, release notice, packaging hygiene,
import smoke test, safety defaults.

Kinds: static (file / AST inspection) and pure unit (imports with the fake frappe module). NOT real Frappe tests.
"""

import ast
import importlib
import os
import pathlib
import re
import tomllib
import unittest

from saarthierp_payment_management import tests  # noqa: F401  (fake frappe first)

from saarthierp_payment_management import access, config
from saarthierp_payment_management.constants import ROLE_PLATFORM_SUPER_ADMIN
from saarthierp_payment_management.workflow import engine, errors

PKG = pathlib.Path(__file__).resolve().parents[1]
REPO = PKG.parent
THIS = pathlib.Path(__file__).resolve()
RELEASE = "0.2.0"
PEP440 = "0.2.0"
PUBLISHER = "SaarthiERP by Xoloteq Labs"  # confirmed by the product owner (Phase 1.7.1)
PRERELEASE_BANNER = "INTERNAL PRERELEASE — NOT FOR PRODUCTION INSTALLATION"
TEXT_SUFFIXES = {".py", ".json", ".js", ".mjs", ".css", ".txt", ".toml", ".svg", ".md", ".frappe", ""}


def files():
	return sorted(p for p in REPO.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def text_files():
	return [p for p in files() if p.suffix in TEXT_SUFFIXES and p != THIS]


def hook(name):
	tree = ast.parse((PKG / "hooks.py").read_text())
	node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == name)
	return ast.literal_eval(node.value)


class TestProprietaryMetadata(unittest.TestCase):
	def test_hooks(self):
		self.assertEqual(hook("app_license"), "Proprietary")
		self.assertEqual(hook("app_publisher"), PUBLISHER)
		self.assertEqual(hook("app_email"), "")  # no support contact invented

	def test_pyproject(self):
		meta = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]
		self.assertEqual(meta["license"], {"text": "Proprietary"})
		self.assertEqual(meta["authors"], [{"name": PUBLISHER}])  # no e-mail: none authorised
		self.assertIn("License :: Other/Proprietary License", meta["classifiers"])
		self.assertIn("Private :: Do Not Upload", meta["classifiers"])

	def test_no_open_source_licence_file(self):
		for name in ("license.txt", "LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING"):
			self.assertFalse((REPO / name).exists(), name)
		notice = (REPO / "NOTICE.txt").read_text()
		self.assertIn("proprietary software", notice.lower())
		self.assertIn(f"Publisher and designated copyright holder: {PUBLISHER}.", notice)

	def test_no_inherited_publisher_or_open_source_licence_strings(self):
		patterns = [r"\bMIT\b", r"Apache", r"\bGPL", r"\bBSD\b", r"(?i)simpel", r"gmail\.com", r"Copyright \(c\)",
			r"(?i)pending confirmation"]  # rc.2: no publisher / copyright placeholder may remain
		for path in text_files():
			text = path.read_text(errors="replace")
			for pattern in patterns:
				self.assertIsNone(re.search(pattern, text), f"{pattern} in {path.relative_to(REPO)}")

	def test_controller_headers(self):
		for dt in ("saarthierp_payment_workflow_state", "saarthierp_payment_workflow_audit_log"):
			first = (PKG / "saarthierp_payment_management" / "doctype" / dt / f"{dt}.py").read_text().splitlines()[0]
			self.assertIn(f"Proprietary software of {PUBLISHER}; see NOTICE.txt", first)


class TestVersion(unittest.TestCase):
	def test_version_everywhere(self):
		self.assertRegex((PKG / "__init__.py").read_text(), rf'__version__ = "{re.escape(PEP440)}"')
		self.assertEqual(tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["dynamic"], ["version"])
		for doc in ("README.md", "NOTICE.txt", "docs/RELEASE-NOTES.md", "docs/KNOWN-LIMITATIONS.md", "docs/PROVENANCE.md",
			"docs/INSTALLATION.md", "docs/SECURITY.md", "docs/MIGRATION.md", "docs/TEST-RESULTS.md",
			"docs/WORKFLOW-RULES.md"):
			self.assertIn(RELEASE, (REPO / doc).read_text(), doc)

	def test_pep440_canonical(self):
		self.assertRegex(PEP440, r"^\d+\.\d+\.\d+((a|b|rc)\d+)?$")


class TestReleaseNotice(unittest.TestCase):
	def test_no_prerelease_banner_in_release_documents(self):
		for doc in ("README.md", "NOTICE.txt", "docs/INSTALLATION.md", "docs/MIGRATION.md", "docs/SECURITY.md",
			"docs/RELEASE-NOTES.md", "docs/KNOWN-LIMITATIONS.md", "docs/TEST-RESULTS.md", "docs/WORKFLOW-RULES.md"):
			self.assertNotIn(PRERELEASE_BANNER, (REPO / doc).read_text(), doc)


class TestPackagingHygiene(unittest.TestCase):
	FORBIDDEN_NAMES = re.compile(
		r"(\.sql(\.gz)?|\.dump|\.bak|\.sqlite3?|\.db|\.pem|\.key|\.p12|\.pfx|\.tar(\.gz)?|\.zip|\.log)$"
		r"|^(id_rsa.*|id_ed25519.*|\.env.*|site_config.*\.json|common_site_config\.json|\.netrc|credentials.*)$")

	def test_no_forbidden_files(self):
		for path in files():
			self.assertIsNone(self.FORBIDDEN_NAMES.search(path.name), str(path.relative_to(REPO)))
			self.assertNotIn(".git", path.relative_to(REPO).parts)

	def test_no_secrets_or_environment_identifiers(self):
		patterns = [r"BEGIN [A-Z ]*PRIVATE KEY", r"AKIA[0-9A-Z]{16}", r"ghp_[A-Za-z0-9]{30}", r"xox[bp]-",
			r"sk-[A-Za-z0-9_-]{20}", r"(?i)(db_password|encryption_key|api_secret)\s*[:=]\s*['\"][^'\"]{6,}",
			r"(?i)ambatest|erptest|ambagarments", r"\b165\.22\.\d+\.\d+\b", r"_efb8ae70e6e767b9"]
		for path in text_files():
			text = path.read_text(errors="replace")
			for pattern in patterns:
				self.assertIsNone(re.search(pattern, text), f"{pattern} in {path.relative_to(REPO)}")

	def test_only_generic_bench_path_in_integration_gate(self):
		hits = [p for p in text_files() if "/home/frappe" in p.read_text(errors="replace")]
		self.assertEqual([p.name for p in hits], ["it_guard.py"])
		text = (PKG / "tests" / "integration" / "it_guard.py").read_text()
		self.assertEqual(text.count("/home/frappe"), 1)  # Frappe's conventional default bench location only

	def test_integration_gate_reads_deny_lists_from_environment(self):
		from saarthierp_payment_management.tests.integration import it_guard

		conf = {"saarthierp_integration_site": it_guard.MARKER_VALUE, "allow_tests": 1, "db_name": "_secret_prod"}
		os.environ.pop("SAARTHIERP_IT_DENY_DB_NAMES", None)
		it_guard.check_site("saarthierp-it-01", conf, "/opt/itbench")  # allowed: marker, prefix, allow_tests
		os.environ["SAARTHIERP_IT_DENY_DB_NAMES"] = "_other, _secret_prod"
		try:
			with self.assertRaises(it_guard.IntegrationEnvironmentRefused):
				it_guard.check_site("saarthierp-it-01", conf, "/opt/itbench")
		finally:
			os.environ.pop("SAARTHIERP_IT_DENY_DB_NAMES", None)
		with self.assertRaises(it_guard.IntegrationEnvironmentRefused):
			it_guard.check_site("saarthierp-it-01", conf, "/home/frappe/frappe-bench/")
		with self.assertRaises(it_guard.IntegrationEnvironmentRefused):
			it_guard.check_site("site1.local", {"db_name": "x"}, "/opt/itbench")


class TestImportSmoke(unittest.TestCase):
	def test_every_runtime_module_imports(self):
		mods = []
		for path in sorted(PKG.rglob("*.py")):
			rel = path.relative_to(REPO)
			if "tests" in rel.parts:
				continue
			mods.append(".".join(rel.with_suffix("").parts).removesuffix(".__init__"))
		self.assertGreater(len(mods), 30)
		for mod in mods:
			self.assertIsNotNone(importlib.import_module(mod), mod)


class _SuperAdminStore:
	def user_roles(self, user):
		return {ROLE_PLATFORM_SUPER_ADMIN}

	def user_companies(self, user, doctype=None):
		return {"Co A"}

	def get_payment_entry(self, name, for_update=False):
		return {"name": name, "company": "Co A", "owner": "someone@example.invalid"}

	def has_doc_permission(self, user, name, ptype):
		return True


class TestSafetyDefaults(unittest.TestCase):
	def test_financial_writes_off_by_default_and_fail_closed(self):
		self.assertFalse(config.financial_writes_enabled({}))
		for value in (None, 0, "0", "", "yes", "on", 2, "enabled", [1], {"a": 1}):
			self.assertFalse(config.financial_writes_enabled({config.CONFIG_FINANCIAL_WRITES: value}), value)
		self.assertFalse(config.financial_writes_enabled(None))

	def test_super_admin_role_alone_reads_no_payment(self):
		store, user = _SuperAdminStore(), "super@example.invalid"
		with self.assertRaises(errors.NotPermitted):
			engine.list_workflows(store, user)
		with self.assertRaises(errors.NotPermitted):
			engine.audit_history(store, user, "PE-1")
		with self.assertRaises(errors.NotFound):  # even with company + document permission
			engine.get_workflow(store, user, "PE-1")
		descriptor = access.portal_access(user, "System User", 1, [ROLE_PLATFORM_SUPER_ADMIN])
		self.assertFalse(descriptor["payment_access"])
		self.assertEqual([v["id"] for v in descriptor["views"]], ["roles"])
