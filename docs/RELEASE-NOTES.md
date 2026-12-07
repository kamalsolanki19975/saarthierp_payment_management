# Release notes — 0.2.0

| | |
|---|---|
| Release | 0.2.0 (Python package version `0.2.0`) |
| Previous release | 0.2.0-rc.4 (Python package version `0.2.0rc4`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Changes since 0.2.0-rc.4

- **Creator drafts view (`My drafts`):** wired `saas_api.list_drafts` to a new `My drafts` tab on Payments so Creators can find and open draft Payment Entries (including drafts created in ERPNext Desk) before submitting for verification.
- **Edit in ERPNext on Drafts:** fixed the visibility condition on `payment.js` so Creators see the `Edit in ERPNext` link on newly created Drafts (where no workflow state row exists yet), not only on Returned payments.
- **Searchable mandatory custom Link fields (`search_extra_link`):** when a site-specific mandatory custom Link field has more than 50 records (e.g., Brand), `New payment` now provides a live searchable combobox backed by `saas_api.search_extra_link` instead of truncating choices at 50.
- **Role setup (`setup.ensure_roles`):** ensures governed SaarthiERP roles have `desk_access = 1` even if pre-existing Role records had `desk_access = 0`.
- **Defensive validation:** `create_payment` checks for missing party payable accounts before currency lookup, and `New payment` flags unconfigured Mode of Payment accounts immediately on selection.

## Earlier: 0.2.0-rc.4

| | |
|---|---|
| Release | 0.2.0-rc.4 (Python package version `0.2.0rc4`) |
| Previous release | 0.2.0-rc.3 (frozen; app fingerprint `3852c250621c0a7a`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Changes since 0.2.0-rc.3

| ID | Severity | Change |
|---|---|---|
| D-1 | High | **Submission boundary control.** A new `before_submit` hook on Payment Entry (`submission_guard.py`) runs on every submission path: Desk, REST, RPC, background jobs and scripts. Outgoing supplier payments (Pay / Supplier) may now be submitted **only** by SaarthiERP's own posting after approval, and only while financial writes are enabled. The approval is re-validated from server-side records: workflow record for the same Payment Entry and company; approved stage; approver distinct from creator and verifier; payment unchanged since approval; an approval event in the current review cycle. Anything else fails closed with a plain message and a structured log entry. Supplier refunds, customer receipts, internal transfers, employee payments and cancellation are unaffected. **Site-wide behaviour change:** supplier payments can no longer be submitted directly in ERPNext Desk |
| D-2 | Low | **Reference requirement from the paying account.** The creation context reports, per company and mode of payment, whether the default account is a Bank account (ERPNext's rule). The form marks reference number and date as required in advance and updates when the mode or company changes; the server applies the same rule |

No schema change and no migrate. Run `bench build --app saarthierp_payment_management`, clear the cache, and restart the web and worker processes.

## Earlier: 0.2.0-rc.3

| | |
|---|---|
| Release | 0.2.0-rc.3 (Python package version `0.2.0rc3`) |
| Previous release | 0.2.0-rc.2 (frozen; app fingerprint `efe20650a8fd6612`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Changes since 0.2.0-rc.2

| ID | Change |
|---|---|
| R3-01 | **Complete history: server-side paging.** The 2,000-record window is removed. Lists, counts, dashboard metrics, supplier summaries and supplier history are computed in SQL (`saas_query.py`) over the caller's complete visible history, with exact match counts, stable sorting (newest submission first) and filters applied across all pages. Visibility is the workflow DocType's own permission condition (Payment Entry read, live company, row-level match conditions, Creator-only), applied to every query |
| R3-02 | **Strict Content-Security-Policy** on the SaarthiERP page: no inline script or style, no `unsafe-inline`, no `unsafe-eval`, same-origin only. The CSRF token moves to a meta tag; the theme bootstrap moves to an external file; components set styles through the CSS object model. Desk and other Frappe pages are unaffected |
| R3-03 | Activation on the test site of the 0.2.0-rc.2 remarks fix (R2-05) |
| R3-04 | The Creator-only audit filter uses a subquery instead of an unbounded name list |

No schema change and no migrate. Run `bench build --app saarthierp_payment_management`, clear the cache, and restart the web and worker processes.

## Earlier: 0.2.0-rc.2

| | |
|---|---|
| Release | 0.2.0-rc.2 (Python package version `0.2.0rc2`) |
| Previous release | 0.2.0-rc.1 (frozen; app fingerprint `42c4f894b79302eb`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Changes since 0.2.0-rc.1 (production-readiness hardening)

| ID | Severity | Change |
|---|---|---|
| R2-01 | High (security) | **CSRF protection was not enforced for application-only sessions.** Frappe enforces CSRF only once the session holds a token, and only the Desk generated one. A user who signed in at `/saarthierp` and never opened the Desk had no token, so CSRF checks were skipped. The application page now generates the token exactly as the Desk does. The client also refuses to send a write without a token |
| R2-02 | Medium (accessibility) | Field labels pointed at wrapper elements, so the supplier search had no accessible label. Labels now always target the focusable control |
| R2-03 | Low (visual) | Oversized icons in breadcrumbs and the "waiting" KPI; truncated breadcrumb title; sidebar background stopped at viewport height |
| R2-05 | Medium (data) | **Remarks entered in the application were silently replaced** by ERPNext's generated summary (`set_remarks`). Drafts with remarks now set `custom_remarks` |
| R2-06 | Medium (mobile) | Payment detail and Overview scrolled sideways on phones (grid children did not shrink; hover tooltips stayed after a tap). Fixed; verified at 390/375/430 px |
| R2-07 | Low | The status badge showed the long server display status (for example "Approved - Submission Blocked (Financial Writes Disabled)"). It now shows the short label, with the full text as a tooltip |
| R2-04 | Feature | After a normal `/login`, users admitted to SaarthiERP land on `/saarthierp` (Frappe hook `get_website_user_home_page`). Administrator and users without a SaarthiERP role keep Frappe's normal landing. The profile menu links to the ERPNext Desk |

No schema change. Restart web and workers after upgrading (new Python module and hooks). New documentation: `docs/OPERATIONS.md` (provisioning, roles, company permissions, backup and recovery, monitoring, production checklist) and `docs/UAT-CHECKLIST.md`.

## Earlier: 0.2.0-rc.1

| | |
|---|---|
| Release | 0.2.0-rc.1 (Python package version `0.2.0rc1`) |
| Previous release | 0.1.1-rc.5 (frozen; app fingerprint `4632b9c7cca1995d`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Changes since 0.1.1-rc.5: independent SaarthiERP application

**New: a standalone SaaS-style application at `/saarthierp`.** It is served by this app as a `www` page, with no Desk
and no website chrome, and it has its own routing, design system, light and dark themes, and responsive layout.

Pages:
- Overview;
- Payments;
- Payment History;
- Verification Centre;
- Approval Centre;
- Rejected Payments;
- Audit Centre;
- Suppliers and Supplier profile;
- Notifications;
- New payment (draft);
- Users & Roles (Platform Super Admin);
- System Settings (read-only);
- Profile.

Sign-in uses Frappe's own login API (no second credential system); logout uses Frappe's logout.

**Backend.** New whitelisted read API `saas_api.py`, with its pure logic in `saas_logic.py`. Every endpoint:
- requires a SaarthiERP role (Guest and Administrator are refused);
- applies the engine's visibility rules: companies from Company User Permissions, Creator-only users see only their
  own payments, and Payment Entry fields are read through the permission-scoped `frappe.get_list`;
- computes metrics only from rows the caller may see.

All workflow actions still use the existing idempotent POST endpoints in `api.py`.

**Only new writes:**
- `create_payment` creates a **draft** Payment Entry (standard ERPNext validation and the caller's own permissions;
  never submitted; single company currency only);
- marking one's own notifications read (Frappe's `mark_as_read`);
- the caller's theme preference.

**Entry points changed:**
- the Desk home button and the apps-screen tile open `/saarthierp`;
- notification links open `/saarthierp/payments/<name>`.

The Desk page `/desk/payment-management` remains available as a fallback.

**Unchanged:**
- business rules, the workflow engine, roles, permissions, DocTypes, patches and deletion protection;
- notification recipients;
- the financial-writes switch, which stays OFF.

There is no schema change, so `bench migrate` is not required. Run `bench build --app saarthierp_payment_management`
and restart the web and worker processes (new Python modules, hooks and `www` page).

### Not included in this release

These are not shown as features:
- bank reconciliation;
- allocating existing advances to invoices (done in ERPNext Payment Reconciliation);
- editing Payment Entry fields (done in ERPNext; any edit restarts the review);
- multi-currency payment creation;
- branch filtering.

## Earlier: 0.1.1-rc.5

| | |
|---|---|
| Release | 0.1.1-rc.5 (Python package version `0.1.1rc5`) |
| Previous release | 0.1.1-rc.4 (frozen; app fingerprint `d161937d0ed3ed1a`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Changes since 0.1.1-rc.4 (final development closure)

| ID | Severity | Change |
|---|---|---|
| F-04 | Medium | **Notification failures could misreport a committed action.** Frappe 16.56 runs after-commit callbacks after the SQL COMMIT without exception handling. rc.4 queued notifications through `enqueue_create_notification`, whose callback raises if Redis is unavailable. The approval, verification or other action was already committed, but the user saw an error, later after-commit callbacks were skipped and, after an approval, the posting attempt did not start. Notifications are now queued by the app's own after-commit callback, which never raises and writes a structured log entry (`notification_enqueue_failed`: payment, workflow event, recipient count, error type; no names, no amounts, no message text) |
| F-05 | Low | **Portal wording when the outcome is unknown.** If an action's response was lost (connection failure, proxy or server error without a workflow answer), the portal said "Not done" although the action may have been saved. It now says "Result not confirmed" and reloads the payment to show its current status. A repeated click cannot act twice (expected-version check). A JSON `null` response body no longer throws |

Unchanged: business rules, recipients and eligibility of notifications (in-app only, type Alert, company access and read permission, never the actor, Administrator or Guest), DocTypes, hooks, patches, roles, permissions, deletion protection and the financial-writes setting. No schema change, so `bench migrate` is not required for rc.4 → rc.5. Run `bench build` for the portal script.

Notification delivery remains **best-effort** (no durable outbox, no automatic retry); see `KNOWN-LIMITATIONS.md` F-02a.

## Tests (rc.5)

- 448 source-level tests (rc.4: 439), plus 23 Node tests (rc.4: 18).
- New: queue-unavailable fault injection at commit, later callbacks still run, logger failure contained, rollback discards notifications, approval path with the queue down (posting still runs), retry after a notification failure cannot duplicate the action, static guard against unguarded after-commit enqueues, and portal "Result not confirmed" handling (network failure, HTTP 500, proxy 502, `null` body).
- The fake Frappe database now runs commit callbacks exactly like Frappe 16.56 (after COMMIT, no exception handling) and discards them on rollback.
- No real Frappe, database, Redis or browser test has been run.

| | |
|---|---|
| Release | 0.1.1-rc.4 (Python package version `0.1.1rc4`) |
| Previous release | 0.1.1-rc.3 (frozen; app fingerprint `2135671e6c4fcc5b`) |

## Earlier: changes in 0.1.1-rc.4 (since 0.1.1-rc.3, final independent review)

| ID | Severity | Change |
|---|---|---|
| F-01 | Medium | **Portal actions failed on plain-HTTP sites.** Browsers provide `crypto.randomUUID` only on secure contexts; the fallback key contained a `.` and was rejected by the server. Keys now come from `crypto.getRandomValues` (available everywhere), with a format-safe last resort |
| F-02 | Medium (gap) | **In-app notifications** (confirmed requirement, previously not implemented): Frappe Notification Log, type Alert (never e-mailed), created after commit, only to users with company access and read permission. Recipients are listed in `WORKFLOW-RULES.md` |
| F-03 | Low | **Audit timeline completeness:** the payment detail showed only the first 200 (oldest) events. It now reports whether more exist, and "Show more history" loads them through the existing endpoint |

Unchanged: business rules, DocTypes, hooks, patches, roles, permissions and deletion protection. No schema change, so `bench migrate` is not required for rc.3 → rc.4 (it is still required when upgrading from rc.2 or earlier). Run `bench build` for the portal script.

### Tests (rc.4)

- 439 source-level tests (rc.3: 417), plus 18 Node tests (rc.3: 15).
- New:
  - percent-sign company names;
  - simulated concurrency (edit versus approval, verifier race, retry versus correction);
  - the nine-item correction audit checklist;
  - notifications;
  - timeline paging;
  - idempotency keys on non-secure contexts.
- No real Frappe, database or browser test has been run.


| | |
|---|---|
| Release | 0.1.1-rc.3 (Python package version `0.1.1rc3`) |
| Previous release | 0.1.1-rc.2 (frozen; app fingerprint `de8c07ae60966fdc`) |
| Publisher / copyright holder | SaarthiERP by Xoloteq Labs (unchanged); proprietary / commercial licence (unchanged) |

## Earlier: changes in 0.1.1-rc.3 (since 0.1.1-rc.2)

### Business rules (owner decisions)

| Decision | Change |
|---|---|
| P20-W1: ineligible payments | A payment that stops being an outgoing supplier payment while under review is closed: new stage **`Closed - Not Eligible`** and audit event `workflow_closed` (actor, reason, new payment type and party). This happens on the edit, or when a later review action finds it ineligible. All history is kept. The Payment Entry is never cancelled or modified. Later review actions are refused. Re-entry uses the **same Payment Entry**, only by the **original creator**, once it is eligible again, and starts a fresh verification and approval cycle |
| P20-W2: failed accounting submission | Approval is kept after a failed submission. Completing blank `reference_no` / `reference_date` fields (the only allow-listed fields) keeps approval when **all** of these hold: <br>• the failure classified the field as missing; <br>• the editor is the original Creator or an Approver; <br>• the editor has write and field-level permission; <br>• no other field and no company changed. <br>Event `submission_correction` records before and after values, user, time and a post-approval / post-submission-failure label. **Every other change revokes approval and restarts verification.** Retry also requires submit permission |
| P20-W3: branch | Branch filtering stays **unsupported**: ERPNext's Branch has no company link and Payment Entry has no branch field. No Branch DocType or mapping was added |

### Hardening (Phase 2.0 review)

| ID | Change |
|---|---|
| P20-S3 | Lists of workflow records are restricted to Payment Entries the user can read at row level |
| P20-S1/S2 | Permission conditions emit only escaped string values; malformed values fail closed |
| P20-P1/P2/P3 | Audit history filtered and paged in the query; per-request caching of permission reads; stable ordering |
| P20-F1/F3 | The portal handles incomplete responses and only links to `/desk/` paths |

### Schema (metadata only)

- New Select options: stage `Closed - Not Eligible`; audit events `workflow_closed` and `submission_correction`.
- Both DocType `modified` timestamps bumped, so `bench migrate` reloads the definitions.
- No new field, table or column.
- Adoption of earlier builds accepts additional Select options.

### Tests

- 417 source-level tests (was 354), plus 15 Node tests.
- No real Frappe, database or browser test has been run.

## Earlier: upgrade from 0.1.1-rc.2

`bench migrate` is required, to apply the new Select options. Not validated on a real site.


| | |
|---|---|
| Release | 0.1.1-rc.2 (Python package version `0.1.1rc2`) |
| Previous release | 0.1.1-rc.1 (frozen; app fingerprint `e745ee5c73f85990`) |
| Release type | internal release candidate, distributed as a versioned archive |

## Earlier: changes in 0.1.1-rc.2 (since 0.1.1-rc.1; Phase 1.7.1, metadata only)

**No functional change.** The product owner confirmed the publisher and copyright holder.

| Place | 0.1.1-rc.1 | 0.1.1-rc.2 |
|---|---|---|
| `hooks.py` `app_publisher` | placeholder (publisher not yet provided) | `SaarthiERP by Xoloteq Labs` |
| `hooks.py` `app_email` | empty | empty (no support contact authorised) |
| `hooks.py` `app_license` | `Proprietary` | `Proprietary` (unchanged) |
| `pyproject.toml` author | placeholder (publisher not yet provided) | `SaarthiERP by Xoloteq Labs` (no e-mail) |
| `pyproject.toml` licence / classifiers | Proprietary | unchanged |
| `NOTICE.txt` | copyright holder and publisher "not yet confirmed" | names `SaarthiERP by Xoloteq Labs` as publisher and designated copyright holder; states the commercial licence terms are not written yet |
| DocType controller headers (2 files, comments) | copyright holder marked as unconfirmed | "Proprietary software of SaarthiERP by Xoloteq Labs" |
| `__version__` | `0.1.1rc1` | `0.1.1rc2` |
| README, provenance, known limitations, release notes, guides | rc.1 / pending wording | rc.2 / confirmed publisher |
| Tests (`test_phase17_release`, one comment in `test_phase16_standalone`) | expected rc.1 values | expect rc.2 values and the confirmed publisher; additionally fail if any publisher / copyright placeholder text remains. Test count unchanged (354) |
| `tests/integration/it_guard.py` docstring | "(release 0.1.1-rc.1)" | "(since release 0.1.1-rc.1)" |

No registered legal entity, registration number, address, support contact or licence terms were added.

## Earlier: changes in 0.1.1-rc.1 (since 0.1.0)

| | |
|---|---|
| Release | 0.1.1-rc.1 (Python package version `0.1.1rc1`) |
| Previous release | 0.1.0 (frozen; app fingerprint `23f0a52801917258`) |
| Release type | internal release candidate, distributed as a versioned archive |



**No functional change.** The workflow engine, permissions, deletion protection, portal, home button, hooks, patches,
DocTypes and Desk page behave exactly as in 0.1.0. Every code change is in metadata, comments, tests, or one message
text: the adoption refusal now points to `docs/MIGRATION.md`, the guide's new location.

### Publisher and licence metadata (owner decisions, Phase 1.7)

| Place | 0.1.0 | 0.1.1-rc.1 |
|---|---|---|
| `hooks.py` `app_publisher` | inherited publisher name | placeholder (publisher not yet provided; replaced in rc.2) |
| `hooks.py` `app_email` | inherited contact e-mail | empty (no contact confirmed) |
| `hooks.py` `app_license` | open-source licence identifier | `Proprietary` |
| `pyproject.toml` authors | inherited name and e-mail | placeholder, no e-mail (replaced in rc.2) |
| `pyproject.toml` licence | file `license.txt` (open-source) | `{ text = "Proprietary" }`, classifiers `License :: Other/Proprietary License` and `Private :: Do Not Upload` |
| `license.txt` | open-source licence file | **removed** |
| `NOTICE.txt` | — | **new**: concise proprietary / internal-prerelease notice; copyright holder pending |
| DocType controller headers (2 files) | inherited copyright line + "see license.txt" | proprietary notice line (holder pending) |
| `README.md` | open-source licence section | proprietary notice, prerelease banner |
| `docs/history/phase1-6/PHASE1-6-OPEN-DECISIONS.md` | quoted the inherited publisher, e-mail and licence | values redacted |

### Version

`__version__` changed from `0.1.0` to `0.1.1rc1` (the PEP 440 form of 0.1.1-rc.1; flit reads it dynamically).

### Distribution

Versioned release archives only. The documentation no longer relies on `bench get-app` or a git repository
(`docs/INSTALLATION.md` §2, §7).

### Documentation

- Phase 1.6 reports moved to `docs/history/phase1-6/`.
- The operative guides are now `docs/INSTALLATION.md`, `docs/MIGRATION.md` and `docs/SECURITY.md`.
- New: `docs/KNOWN-LIMITATIONS.md`, `docs/PROVENANCE.md` and these notes.

### Tests

- The Phase 1.6 metadata tests were updated for the new licence and version.
- New `tests/test_phase17_release.py`:
  - proprietary metadata consistency;
  - no inherited publisher or open-source licence strings;
  - prerelease notice;
  - packaging hygiene (no secrets, dumps or site configuration);
  - import smoke test of every runtime module;
  - financial-writes and Super Admin safety re-asserted.

## Upgrade from 0.1.0

There are no new patches or schema changes. Replace the source as in `docs/INSTALLATION.md` §7.
This has not been validated on a real site.
