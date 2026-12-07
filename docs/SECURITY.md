# Security — 0.2.0

> Release 0.2.0. The full Phase 1.6 review is in `history/phase1-6/PHASE1-6-SECURITY-REVIEW.md`.

## 1. Access model

| Who | Can do |
|---|---|
| Guest | nothing (all endpoints require a session) |
| **Administrator** | **no application-level access** to workflow or audit data: <br>• forms, lists, reports, exports, REST and search all return nothing or not-found; <br>• every portal API refuses; <br>• never a role authority. |
| SaarthiERP Payment Creator / Verifier / Approver | payment work, limited by Company User Permissions (fail-closed: none means no data), standard Payment Entry permissions and separation of duties |
| SaarthiERP Platform Super Admin | role administration only (read-only list in the portal; grants and removals on the standard User form). **No payment records through this role** |
| System Manager / Accounts roles without a SaarthiERP role | no portal access; Desk access to the two DocTypes stays company-scoped |

## 2. Controls

| Area | Control |
|---|---|
| Workflow integrity | separation of duties; first action wins (expected version and row locks); idempotency keys; edits reset review; post-approval edits revoke approval |
| Audit trail | append-only at application level: writes only through the engine; no delete; Administrator cannot write either |
| Company isolation | live Payment Entry company for workflow state; event-time company for audit history; uniform not-found; no totals |
| Deletion protection | Payment Entries with workflow or audit records cannot be deleted. The refusal is generic and names nothing; it fails closed when the linked-document listing is truncated |
| Lists of workflow records | restricted to Payment Entries the user can read at row level (Frappe's own Payment Entry conditions inside the company subquery); fail-closed |
| Ineligible payments | a payment that stops being an outgoing supplier payment while under review is closed (`Closed - Not Eligible`), with actor and reason recorded; no further review action; re-entry only by the original creator through a new submission once eligible |
| Corrections after a failed submission | approval is kept only for completing blank `reference_no` / `reference_date` fields that the failure classified as missing, by the original Creator or an Approver with write **and field-level** permission. Before and after values, user, time and a post-approval / post-failure label are audited. Every other change revokes approval |
| Retry | needs the Approver role, company scope, separation of duties **and** standard submit permission; never submits twice |
| In-app notifications | only to users who currently have the payment's company and read permission (role holders for queue notifications; the creator / approver for outcomes); never the actor, Administrator or Guest; text contains the payment number but no amounts; type Alert (never e-mailed by Frappe); created only after commit; a queue failure never raises into the committed action and is logged without names, amounts or message text (F-04) |
| Portal actions | CSRF token; a fresh idempotency key per action, valid on HTTPS and plain-HTTP sites; links only to `/desk/` paths |
| Standard-method overrides | 8, at RPC entry points only; listed in `OVERRIDES.md`; install refuses if another app's override is in effect |
| Portal and home button | server-side entry check on every API; the button is presentation only; text-only DOM; CSRF on actions |

## 2a. Independent application (0.2.0)

- **Access:** `/saarthierp` is a static shell with no data. Every read goes through `saas_api.py`, whose endpoints:
  - are `@frappe.whitelist` with explicit HTTP methods, never guest;
  - re-check the SaarthiERP role.
- **Rows:** come only from the caller's visible workflow records (the engine's company and Creator-only rules). Payment
  Entry fields are read through the permission-scoped `frappe.get_list`, and rows without read permission are dropped.
- **Metrics:** computed only from visible rows.
- **Untrusted input:** companies must be the caller's own; names are re-read under permission; amounts, dates, filters,
  sorts and paging are validated (`saas_logic.py`). Internal workflow fields (snapshot hash, idempotency data,
  editors) never leave the server.
- **Writes:**
  - a draft Payment Entry through standard ERPNext validation and the caller's own create permission (no
    `ignore_permissions`, never submitted; extra fields only from the site's declared mandatory custom fields);
  - the caller's own notifications marked read through Frappe's `mark_as_read`;
  - the caller's theme.
- **Actions:** workflow actions use the existing CSRF-protected, idempotent POST endpoints.
- **Rendering:** the frontend renders every server value as text (no HTML sinks; enforced by a static test). It only
  navigates within `/saarthierp`, and it reports a lost action response as "Result not confirmed", never as failed.

## 2b. rc.2 security fixes and checks

- **R2-01 (High): CSRF for application-only sessions.** The `/saarthierp` page now generates the session's CSRF token.
  Writes without, or with a forged, token are refused (verified over real HTTP). The client never sends a write
  without a token.
- **Cookies:** `sid` is HttpOnly and SameSite; it is Secure over HTTPS (verified on the deployed site).
- **Headers:** HSTS, X-Frame-Options, X-Content-Type-Options and Referrer-Policy are present. **No Content-Security-Policy
  header** is set; add one at the reverse proxy.
- **Stored XSS:** Frappe sanitises markup on save, and the application renders all server text as text (verified in a
  real browser).

## 2c. rc.3

- **Strict CSP on `/saarthierp`:**
  - no `unsafe-inline`, no `unsafe-eval`, same-origin only, `object-src 'none'`, `frame-ancestors 'self'`;
  - verified in HTTPS responses and in Chromium (no violations).
- **Paging queries** run with the workflow DocType's permission condition. User values are bound parameters, sorting
  is whitelisted, and LIKE wildcards in user text are escaped.

## 2d. rc.4

- **D-1:** `before_submit` guard on Payment Entry; outgoing supplier payments are posted only by SaarthiERP after a
  re-validated approval (server records only, fail closed); refusals are logged.
- **S-1:** socket.io port 9000 reachable only via loopback (host firewall table).

## 3. Configuration security

| Setting | Default | Security note |
|---|---|---|
| `saarthierp_payments_financial_writes` (site_config) | absent = **OFF** | fail-closed parsing: only an explicit 1/true enables it. Keep it OFF until financial writes are authorised |
| `saarthierp_payment_management_allow_uninstall_with_data` (site_config) | absent = OFF | must be explicitly 1 to uninstall while records exist (uninstall deletes the audit history) |
| First Platform Super Admin | none | created only by a one-time command-line bootstrap. Administrator can never be the target |

The release contains no credentials, keys, site configuration or data. This is checked by `tests/test_phase17_release.py`.

## 4. Outside the application boundary

The following are **not** restricted by the app:
- host, database and bench-console administrators;
- Server Scripts (Script Manager);
- server-side Python that bypasses `on_trash` with `ignore_on_trash=True`.

Govern these operationally.
