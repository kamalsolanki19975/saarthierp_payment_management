"""Names shared by every layer. Pure module: no frappe import."""

STATE_DOCTYPE = "SaarthiERP Payment Workflow State"
AUDIT_DOCTYPE = "SaarthiERP Payment Workflow Audit Log"
PAYMENT_ENTRY = "Payment Entry"

# Dedicated roles (standard Role records; never the generic Verify / Verify 2 / Verify PI roles).
ROLE_CREATOR = "SaarthiERP Payment Creator"
ROLE_VERIFIER = "SaarthiERP Payment Verifier"
ROLE_APPROVER = "SaarthiERP Payment Approver"
# The only authority that may grant or remove the SaarthiERP roles, including this role itself (owner decisions
# D-01/D-02, Phase 1.2). Administrator is NOT an alternative authority. The first holder is appointed only by the
# CLI bootstrap in role_authority.py. It carries no data permissions of its own.
ROLE_PLATFORM_SUPER_ADMIN = "SaarthiERP Platform Super Admin"

PAYMENT_ROLES = (ROLE_CREATOR, ROLE_VERIFIER, ROLE_APPROVER)
GOVERNED_ROLES = PAYMENT_ROLES + (ROLE_PLATFORM_SUPER_ADMIN,)
ALL_ROLES = GOVERNED_ROLES

# Payment Administrator is intentionally NOT created in Phase 1: no confirmed Phase 1 operation needs it
# (see PHASE1-OPEN-DECISIONS.md, OD-2).

# site_config key. Fail-closed: anything other than the exact value 1 / true means OFF.
CONFIG_FINANCIAL_WRITES = "saarthierp_payments_financial_writes"

ADMINISTRATOR = "Administrator"
GUEST = "Guest"
# Built-in Frappe accounts: never a SaarthiERP role authority and never a Platform Super Admin (owner decision D-01/D-02).
STANDARD_USERS = (ADMINISTRATOR, GUEST)
