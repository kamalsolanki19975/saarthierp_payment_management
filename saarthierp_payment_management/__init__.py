"""SaarthiERP Payment Management (standalone Frappe app saarthierp_payment_management) (workflow metadata and audit around existing Payment Entries).

Phase 1 foundation. The Payment Entry stays the source of truth for every financial value; this
package stores only workflow state and an append-only audit trail.

Layering (import rules are enforced by tests/test_static.py):
- constants, workflow.states, workflow.rules, workflow.errors, workflow.snapshot, workflow.engine,
  role_guard, config: pure Python, never import frappe.
- workflow.store, hooks, api, setup and the two DocType controllers: the only modules that touch frappe.
"""

__version__ = "0.2.0"  # release 0.2.0
