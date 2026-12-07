# Known limitations — 0.2.0

## 0. Independent application (0.2.0)

| ID | Limitation |
|---|---|
| A-01 | Real-browser testing done with **Chromium only** (headless shell on the test host): desktop 1920/1440/1366/1280 and mobile 390/375/430, light and dark, signed-in workflows. **Firefox and WebKit were not tested** |
| A-02 | Signed-in end-to-end tests ran through real HTTP sessions with dedicated UAT accounts. Database, Redis and worker outages were **not** induced on the shared host; queue outage, network interruption, session expiry, duplicate and concurrent actions were tested |
| A-03 | (Resolved in rc.3) Complete history with server-side paging; no record window |
| A-04 | Draft creation supports outgoing supplier payments in the **company currency** only, and invoice allocation to submitted Purchase Invoices. Multi-currency payments, allocating existing advances to invoices (Payment Reconciliation) and editing a Payment Entry are done in ERPNext; any edit restarts the review |
| A-05 | Site-specific mandatory custom fields of these types are collected: Data, Select, Link (first 50 choices, with live search when more exist), Date, Int, Float, Currency, Check, Small Text, Text. Any other mandatory type sends the user to ERPNext |
| A-06 | (Resolved in rc.2) Users admitted to SaarthiERP land on `/saarthierp` after a normal `/login`; others keep Frappe's landing. The SaarthiERP sign-in at `/saarthierp` opens the application. The Desk home button and the apps-screen tile open `/saarthierp` |
| A-07 | Theme preference is stored per user (Frappe user defaults) and in the browser's local storage. Notification links open `/saarthierp/payments/<name>` |
| A-09 | (Resolved for the application in rc.3) A strict CSP is sent with `/saarthierp`. The ERPNext Desk has no CSP; a site-wide policy is a separate reverse-proxy decision |
| A-10 | Load tested only up to 25 concurrent read users on a 1-vCPU host (CPU-bound at that level); larger loads need representative hardware |
| A-11 | **Not verified, because no disposable environment was available:** financial posting with writes ON, accounting reconciliation, restore drill, fresh install, and rollback execution. Owner-designated alternative was the shared test site itself, which the release rules forbid for these tests |
| A-12 | Paging cost grows linearly with each user's visible history (measured 47–111 ms at 2,150 records); re-measure at about 50,000 payments |
| A-13 | `adoption.py` names the "Amba Garments" module: adoption of DocTypes from an earlier in-app build on that customer's site. Inert elsewhere; kept for compatibility |
| A-14 | **D-1 site-wide behaviour (rc.4):** outgoing supplier Payment Entries can no longer be submitted directly in ERPNext (Desk, REST, scripts, jobs) by any user. They are posted only by SaarthiERP after approval, and only with financial writes ON. While writes are OFF, no supplier payment can be posted on the site. Other payment types and cancellation are unchanged |
| A-15 | Refused direct submissions are logged in the application log (`logs/saarthierp_payment_management.log`, event `payment_submission_refused`), not in the workflow audit table: the refused request's transaction rolls back by design |
| A-08 | Metrics have no historical snapshot. The "waiting > 3 days" indicator uses the time the payment entered its current stage |

## 1. Not yet validated on a real Frappe site

**Update (0.2.0-rc.4):** in-process integration checks of the application API and the workflow (submit, verify,
approve with financial writes OFF, isolation, separation of duties, idempotency) passed on a real Frappe 16.56 /
ERPNext 16.54 site with MariaDB, inside a rolled-back transaction (see `TEST-RESULTS.md`). The items below remain
open unless that list says otherwise.

Every result for this release is **source-level**: unit, mocked (in-memory Frappe double), static or simulated
(Node with a stub DOM). The following have **never been run**:

| ID | Test |
|---|---|
| IT-35 … IT-40 | deletion protection on real Desk, REST v1/v2, bulk and background routes; ledger and GL rollback; truncation; concurrency |
| IT-41 … IT-44, IT-44b | portal entry, home button, direct URL and API enforcement, session expiry, real browser at desktop and mobile sizes |
| IT-45 | first install from the release archive; idempotent migrate; uninstall refusal |
| IT-46 | adoption of an earlier build on a disposable site |
| IT-47 | Phase 2.2 business rules on a real site: migrate applies the new Select options; closure of a payment made ineligible (Desk / REST edit and out-of-band); a real bank-reference submission failure; approval-preserving completion with field-level permissions; retry submit-permission check |
| IT-48 | in-app notifications on a real site: Notification Log rows created after commit for the right users; no e-mail sent (type Alert); behaviour when Redis or the background workers are unavailable: the action succeeds, no error is shown, `notification_enqueue_failed` appears in the site log, and the posting attempt after approval still runs |
| IT-49 | portal on a plain-HTTP site (idempotency keys without `crypto.randomUUID`); audit timeline "Show more history" on a payment with more than 200 events; "Result not confirmed" message when the connection drops during an action |
| — | `bench build` of the Desk bundle |

Before running the integration tests, the operator should export the production identifiers that the test gate must
refuse: `SAARTHIERP_IT_DENY_DB_NAMES` and `SAARTHIERP_IT_DENY_BENCH_PATHS`, comma-separated. From this release on they
are no longer shipped in the source (see `tests/integration/it_guard.py`). Without them the gate still refuses any site
that lacks the explicit integration marker.

## 2. Legal and publisher metadata

| Item | Status |
|---|---|
| Publisher and designated copyright holder | **SaarthiERP by Xoloteq Labs**, confirmed by the product owner (Phase 1.7.1) |
| Licence | proprietary / commercial. `NOTICE.txt` grants no licence |
| Commercial licence terms | **not written yet**. They must be added before any customer or public distribution |
| Support e-mail and website | intentionally blank (none authorised) |

## 3. Residual-risk register

| ID | Risk | Decision / control | Status |
|---|---|---|---|
| P22-S2 | When completing a previously blank bank reference after a failed submission, a Creator or Approver could enter an **incorrect** reference / UTR. Approval is kept | **Accepted by the product owner**, with mandatory controls, all implemented: <br>• before and after values recorded for every corrected field; <br>• correcting user and timestamp recorded; <br>• event labelled as a post-approval, post-submission-failure correction; <br>• field-level write permission enforced (fails closed); <br>• every other approved field still revokes approval. <br>The allowlist is limited to `reference_no` and `reference_date` | accepted; controls source-tested only |
| P20-W3 | Branch filtering unsupported: ERPNext's Branch has no company link and Payment Entry has no branch field | owner decision: keep unsupported; no Branch DocType and no invented ownership mapping | accepted |
| P20-S1/S2 | Two string-SQL permission conditions (bandit B608). No injection path | kept by design (the Frappe hook contract returns SQL strings) | accepted |
| P20-S1 (`%`) | Company names containing `%` | **resolved by analysis**: every user-facing Frappe 16.56 list, report, export and count path runs through the query-builder engine, which always passes a parameter dict, so the driver turns `%%` back into `%` and the name matches exactly (regression test `TestPercentCompanyNames`). Only Frappe's legacy query engine, unused by user paths in v16, would leave `%%` and **deny** (fail closed) | closed; real-site confirmation recommended |
| F-02a | In-app notifications are **best-effort**. They are queued after commit through Frappe's standard background queue. If Redis or the workers are unavailable, that notification is lost: there is no durable outbox and no automatic retry. Since rc.5 (F-04) such a failure no longer reaches the user or the workflow: the committed action is reported as done, later after-commit work (including the posting attempt after approval) still runs, and the failure is written to the site's structured application log (`saarthierp_payment_management` logger, event `notification_enqueue_failed`). Recipients still see the work in their queue on the portal | a durable outbox or guaranteed delivery needs a new DocType, a migration and real-site testing: integration-stage requirement, not implemented | accepted; IT-48 |
| F-04a | Another installed app's after-commit callback that raises can still surface an error after a SaarthiERP action was committed (Frappe 16.56 runs these callbacks without exception handling). The portal reports such an outcome as **not confirmed** and reloads the payment (F-05); a repeated click cannot act twice | outside the application boundary | accepted; IT-48 |
| F-02b | Notification volume: every eligible Verifier or Approver of the company receives the queue notification (broadcast, first action wins) | follows the confirmed business rules | accepted |
| P20-D1 | The deletion guard's locking reads may briefly block concurrent submissions (gap locks) | deliberate, for correctness | needs real-site measurement |
| — | Audit records of permitted corrections contain the bank reference values; they are visible to users who may read that audit event (event-time company; Creator-only users see only their own payments) | consequence of the P22-S2 controls | accepted |

## 4. Behavioural limitations carried from earlier phases

| ID | Limitation |
|---|---|
| L14-1 | Server-side code calling `frappe.delete_doc(..., ignore_on_trash=True)` bypasses the deletion guard |
| L14-2 | ERPNext's own `on_trash` writes ledger deletions before the guard refuses; protection relies on the caller's rollback (all user routes roll back) |
| L14-4a | Delete dialog and delete-all-linked refuse any graph over 500 documents, even with nothing protected |
| R13-4 | Server Scripts, bench console and direct database access are outside the application boundary |
| AUD-D-04 | The audit log is append-only at application level only (no database-level immutability) |
| P16-F4 | Administrator can open the empty portal page shell (Frappe gives Administrator every role); every data call refuses |
| P16-F2 | Another app overriding the same eight methods would replace the protections. Installation refuses on conflict; migrate logs it |

The open business decisions (OD-2 … OD-14, AUD-D-08/09/10, P12-OD-1/3/4/6) are unchanged; see
`docs/history/phase1-6/PHASE1-6-OPEN-DECISIONS.md`.

## 5. Packaging

- **Python version:** `requires-python >= 3.14`, as for Frappe v16. The source-level suite also passes on 3.12.
- **Version string:** the package version is `0.2.0`.
