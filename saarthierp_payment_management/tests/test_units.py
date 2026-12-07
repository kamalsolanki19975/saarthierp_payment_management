"""Pure-function tests: rules, config switch, snapshot diff, role guard (no mocks needed)."""

import unittest

from saarthierp_payment_management import config, tests  # noqa: F401
from saarthierp_payment_management.workflow import errors, rules
from saarthierp_payment_management.workflow import snapshot as snap


class TestFinancialWriteSwitch(unittest.TestCase):
	def test_default_off(self):
		"""Missing key = OFF (fail-closed default)."""
		self.assertFalse(config.financial_writes_enabled({}))

	def test_only_explicit_true_enables(self):
		for value in (1, True, "1", "true", " TRUE "):
			self.assertTrue(config.financial_writes_enabled({"saarthierp_payments_financial_writes": value}), value)
		for value in (0, False, None, "", "yes", "on", 2, "0", [], {}, 1.0, "enabled"):
			self.assertFalse(config.financial_writes_enabled({"saarthierp_payments_financial_writes": value}), value)

	def test_broken_config_is_off(self):
		class Broken:
			def get(self, key):
				raise RuntimeError("unreadable")
		self.assertFalse(config.financial_writes_enabled(Broken()))


class TestRules(unittest.TestCase):
	def test_scope(self):
		self.assertTrue(rules.in_workflow_scope("Pay", "Supplier"))
		for args in (("Receive", "Supplier"), ("Pay", "Customer"), ("Pay", "Employee"), ("Internal Transfer", None)):
			self.assertFalse(rules.in_workflow_scope(*args), args)

	def test_separation(self):
		none = {"submitted": set(), "verified": set(), "edited": set()}
		self.assertEqual(rules.approver_conflicts("a", "c", none), [])
		self.assertTrue(rules.approver_conflicts("c", "c", none))
		self.assertTrue(rules.approver_conflicts("v", "c", {**none, "verified": {"v"}}))
		self.assertTrue(rules.approver_conflicts("e", "c", {**none, "edited": {"e"}}))
		self.assertTrue(rules.approver_conflicts("s", "c", {**none, "submitted": {"s"}}))
		with self.assertRaises(errors.SeparationOfDuties):
			rules.require_separation("c", "c", none)

	def test_reason_and_comment(self):
		self.assertEqual(rules.clean_reason("  ok  "), "ok")
		for bad in (None, "", "  ", 5, ["x"]):
			with self.assertRaises(errors.InvalidInput):
				rules.clean_reason(bad)
		self.assertIsNone(rules.clean_comment("   "))
		with self.assertRaises(errors.InvalidInput):
			rules.clean_comment({"x": 1})

	def test_request_hash_is_stable_and_specific(self):
		a = rules.request_hash("verify", "PE-1", 1, "c", None)
		self.assertEqual(a, rules.request_hash("verify", "PE-1", 1, "c", None))
		self.assertNotEqual(a, rules.request_hash("verify", "PE-1", 2, "c", None))
		self.assertNotEqual(a, rules.request_hash("verify", "PE-2", 1, "c", None))

	def test_version(self):
		self.assertEqual(rules.check_expected_version("3"), 3)
		for bad in (None, "x", -1, True):
			with self.assertRaises(errors.InvalidInput):
				rules.check_expected_version(bad)


class TestSnapshot(unittest.TestCase):
	def test_system_fields_ignored(self):
		self.assertEqual(snap.changed_fields({"modified": 1, "owner": "a", "x": 1}, {"modified": 2, "owner": "b", "x": 1}), [])

	def test_child_row_order_and_idx_ignored(self):
		a = {"references": [{"idx": 1, "name": "r1", "reference_name": "PI-1"}, {"idx": 2, "name": "r2", "reference_name": "PI-2"}]}
		b = {"references": [{"idx": 1, "name": "r9", "reference_name": "PI-2"}, {"idx": 2, "name": "r8", "reference_name": "PI-1"}]}
		self.assertEqual(snap.changed_fields(a, b), [])

	def test_detects_real_changes_names_only(self):
		self.assertEqual(snap.changed_fields({"paid_amount": 10, "remarks": "a"}, {"paid_amount": 11, "remarks": "a"}),
			["paid_amount"])
		self.assertEqual(snap.changed_fields({"x": None}, {"x": ""}), [])
		self.assertEqual(snap.snapshot_hash({"a": 1.0}), snap.snapshot_hash({"a": 1}))


class TestRoleGuardMoved(unittest.TestCase):
	"""Role-authority tests moved to test_role_authority.py in Phase 1.2 (owner decisions D-01/D-02)."""

	def test_pointer(self):
		import importlib
		self.assertIsNotNone(importlib.import_module("saarthierp_payment_management.tests.test_role_authority"))


if __name__ == "__main__":
	unittest.main()
