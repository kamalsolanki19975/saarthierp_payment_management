# SaarthiERP Payment Management

> Release **0.2.0** (Python package version `0.2.0`). Proprietary (commercial) software of **SaarthiERP by Xoloteq Labs**,
> the publisher and designated copyright holder; see `NOTICE.txt`.

A Frappe application for ERPNext. It adds a **Creator → Verifier → Approver** workflow, an append-only audit trail and a
**Payment Management** portal around standard ERPNext **supplier Payment Entries**. The Payment Entry stays the
accounting source of truth: the app stores workflow state and audit events only, and never creates its own payment
records.

**Status:** release **0.2.0**. Source-level Python and Node test suites pass, and real-site integration checks run on
Frappe 16.56 / ERPNext 16.54 with MariaDB (see `docs/KNOWN-LIMITATIONS.md` and `docs/TEST-RESULTS.md`).

## What it provides

| Feature | Where |
|---|---|
| Workflow engine: idempotent actions, first action wins, separation of duties, edit detection and reset, company isolation, audit history | `saarthierp_payment_management/workflow/` |
| Two DocTypes: SaarthiERP Payment Workflow State and SaarthiERP Payment Workflow Audit Log (append-only) | module **SaarthiERP Payment Management** |
| Four roles: SaarthiERP Payment Creator, Verifier and Approver, plus SaarthiERP Platform Super Admin | created on install; assigned to nobody |
| Role authority: only an active Platform Super Admin grants or removes these roles; Administrator cannot | `role_guard.py`, `doc_hooks.py` |
| Deletion protection for Payment Entries that have workflow or audit records | `deletion_guard.py`, `frappe_overrides.py` |
| **SaarthiERP application, `/saarthierp`**: an independent SaaS-style frontend with its own sign-in, navigation, design system and light/dark themes. Pages: Overview, Payments, Payment History, Verification Centre, Approval Centre, Rejected Payments, Audit Centre, Suppliers, Notifications, New payment (draft), Users & Roles, Settings | `www/saarthierp.*`, `public/js/saarthierp_app/`, `saas_api.py` |
| Invoice payments use the payable account configured on the selected Purchase Invoice; invoices using different payable accounts must be paid separately | `saas_api.py` |
| The creator sets Price Check and Attachment Check for Purchase Invoice and Purchase Order payments. The verifier completes the other applicable checkpoints; creator-set checkpoints are read-only to the verifier. Only the built-in Administrator can update applicable checkpoints during Pending Verification or Pending Approval; each change is audited, and an Administrator who changed checkpoints cannot approve that review cycle. Permission-scoped Purchase Invoice and Purchase Order files are available in Payment Entry documents | Payment workspace and workflow state |
| A one-time migration defaults applicable checkpoints to checked for workflow records already Pending Verification or Pending Approval. Each changed record gets a separate audit event identifying this as a user-authorized backfill, not a manual review | `patches/backfill_pending_checkpoints.py` |
| When the site's Payment Entry has a Favouring Name custom field, the New Payment form pre-fills it from the selected supplier, allows editing, saves it, and shows it beside the supplier | Payment workspace and creation form |
| Post-login landing: admitted payment-role users, Platform Super Admins, and Administrator go directly to Payment Management; other users keep the normal Desk landing | `landing.py` |
| Legacy portal, `/desk/payment-management` (fallback): dashboard, Payment Creation, Verification, Approval, Rejected Payments, Payment History, workflow and audit history, Role Administration | Desk page `payment-management` |
| **SaarthiERP Payments** button on the Desk home page, plus a tile on the apps screen; both open `/saarthierp` | shown only to the four SaarthiERP roles |
| In-app notifications (no e-mail) for workflow events, to the users who must act or who need the outcome | Frappe Notification Log, type Alert; best-effort, a queue failure never affects the committed action |

## Requirements

| Component | Version |
|---|---|
| Frappe | 16.56.x (statically checked against 16.56.0, commit 49789a17) |
| ERPNext | 16.54.x (statically checked against 16.54.0, commit 495380b5); listed in `required_apps` |
| Python | ≥ 3.14 (Frappe v16) |

No other app is required.

## Documentation

| Document | Content |
|---|---|
| `docs/INSTALLATION.md` | install from the release archive, configuration, upgrade, uninstall and data retention, rollback |
| `docs/MIGRATION.md` | only for sites that ran an earlier development build of these DocTypes |
| `docs/SECURITY.md` | security controls and configuration security |
| `docs/WORKFLOW-RULES.md` | the payment workflow rules, including ineligible payments and corrections after a failed submission |
| `docs/OVERRIDES.md` | the eight standard Frappe methods wrapped by the app |
| `docs/KNOWN-LIMITATIONS.md` | limitations and pending tests |
| `docs/RELEASE-NOTES.md` | changes in this release |
| `docs/TEST-RESULTS.md` | source-only validation results |
| `docs/PROVENANCE.md` | starting point and verification of this release |
| `docs/history/phase1-6/` | Phase 1.6 reports (historical record) |

## Safety defaults

- **Financial writes are OFF.** Approval never posts to accounts unless the site owner sets
  `saarthierp_payments_financial_writes: 1` in `site_config.json`. Anything other than an explicit 1/true counts as OFF.
- **Uninstall is refused** while workflow or audit records exist.

## Tests

The test suite runs on plain Python with an in-memory Frappe double. No site, database or Redis is needed.

```bash
python3 -B -E -s saarthierp_payment_management/tests/run_tests.py report.json
node --test saarthierp_payment_management/tests/js/home_button.test.mjs
```

Real integration tests IT-35 to IT-44 are in `saarthierp_payment_management/tests/integration/`. They refuse to run
anywhere except a disposable site that is explicitly marked for integration tests. **None has been run.**

## Licence

Proprietary. See `NOTICE.txt`.
