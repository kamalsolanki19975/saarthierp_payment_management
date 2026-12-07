"""Run the isolated Phase 1 suite and write a per-test JSON report.

Usage (from the development copy root, never inside the bench environment):
	nice -n 19 python3 -B -E -s saarthierp_payment_management/tests/run_tests.py <report.json>
"""

import json
import pathlib
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]  # repository root (contains the python package)
sys.path.insert(0, str(ROOT))

MOCKED = {"test_engine": "mocked (in-memory store)", "test_frappe_layer": "mocked (fake frappe)",
	"test_units": "pure unit", "test_static": "static",
	"test_role_authority": "pure unit + mocked (fake frappe)", "test_phase12_engine": "mocked (in-memory store)",
	"test_phase12_frappe": "mocked (fake frappe)", "test_phase13_frappe": "mocked (fake frappe)",
	"test_phase13_engine": "mocked (in-memory store)", "test_phase13_static": "static",
	"test_phase14_deletion": "mocked Frappe (delete-lifecycle model) + static",
	"test_phase16_standalone": "static (standalone app metadata / wiring / frontend contract)",
	"test_phase16_portal": "pure unit + mocked (fake frappe): portal, boot, adoption, uninstall",
	"test_phase17_release": "static + pure unit: release metadata, hygiene, import smoke, safety defaults",
	"test_phase20_hardening": "pure unit + mocked (fake frappe): Phase 2.0 regression tests",
	"test_phase22_business_rules": "mocked (in-memory store) + pure unit + static: Phase 2.2 business rules",
	"test_final_review": "mocked + pure unit + static + simulated concurrency: final review regression tests",
	"test_saas": "pure unit + mocked (fake frappe) + static: independent SaarthiERP application (0.2.0)",
	"test_rc4_controls": "pure unit + mocked (fake frappe) + static: D-1 submission guard, D-2 reference rules"}


class Recorder(unittest.TextTestResult):
	def __init__(self, *a, **k):
		super().__init__(*a, **k)
		self.rows = []

	def _row(self, test, outcome, detail=""):
		module = test.__class__.__module__.rsplit(".", 1)[-1]
		self.rows.append({"module": module, "class": test.__class__.__name__, "test": test._testMethodName,
			"purpose": (test.shortDescription() or "").strip(), "kind": MOCKED.get(module, "?"),
			"outcome": outcome, "detail": detail[-600:]})

	def addSuccess(self, test):
		super().addSuccess(test)
		self._row(test, "pass")

	def addFailure(self, test, err):
		super().addFailure(test, err)
		self._row(test, "FAIL", self._exc_info_to_string(err, test))

	def addError(self, test, err):
		super().addError(test, err)
		self._row(test, "ERROR", self._exc_info_to_string(err, test))


def main(out):
	import saarthierp_payment_management.tests  # noqa: F401  (fake frappe first)

	suite = unittest.defaultTestLoader.discover(str(ROOT / "saarthierp_payment_management/tests"),
		top_level_dir=str(ROOT))
	started = time.time()
	result = unittest.TextTestRunner(resultclass=Recorder, verbosity=1).run(suite)
	report = {"python": sys.version.split()[0], "seconds": round(time.time() - started, 3), "total": result.testsRun,
		"failures": len(result.failures), "errors": len(result.errors), "rows": result.rows}
	pathlib.Path(out).write_text(json.dumps(report, indent=1))
	return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
	sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "phase1-test-results.json"))
