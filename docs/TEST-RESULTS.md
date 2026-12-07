# Test results — 0.2.0

> Source-level results (unit, mocked, static, simulated) plus in-process integration checks on a real Frappe 16.56 /
> ERPNext 16.54 site with MariaDB.

## 0.2.0-rc.4 summary

| Check | Kind | Result |
|---|---|---|
| Python suite, 3 runs (3.12.3) + 3.14.6 | unit / mocked / static | **519 / 519** each |
| Node 24, stub DOM | simulated | **55 / 55** |
| Real-site integration (rolled back), incl. 35 D-1 / D-2 checks | real Frappe + MariaDB | **118 / 118** (2 runs) |
| D-1 over real HTTP: Desk savedocs, REST submit and REST docstatus update refused; ledgers unchanged | real HTTP | **5 / 5** |
| Chromium E2E, including D-2 form behaviour | real browser | **60 / 60** |
| Chromium visual matrix / smoke / stored-XSS | real browser | **191 / 191**, **25 / 25**, **7 / 7** |
| API security | real HTTP | **47 / 47** |
| S-1: port 9000 dropped on public and VPC addresses; nginx proxy, HTTPS and SSH available | host network | **PASS** |

## 0.2.0-rc.3 summary (earlier)

| Check | Kind | Result |
|---|---|---|
| Python suite, 5 runs (3.12.3) + 3.14.6 | unit / mocked / static | **500 / 500** each |
| Node 24, stub DOM | simulated | **53 / 53** |
| Real-site integration (rolled back), including 2,150-record paging | real Frappe + MariaDB | **83 / 83** (2 runs) |
| Chromium E2E, signed in: remarks persistence, workflow, CSP | real browser | **54 / 54** |
| Chromium visual matrix, 84 screens; no CSP violation | real browser | **191 / 191** |
| Chromium smoke / stored-XSS re-check | real browser | **25 / 25**, **7 / 7** |
| API security, including the CSP header | real HTTP | **47 / 47** |
| Light load regression, 1 and 10 users | real HTTP | 0 errors; p95 167 / 172 ms |

## 0.2.0-rc.2 summary (earlier)

| Check | Kind | Result |
|---|---|---|
| Python suite, 5 runs (3.12.3) + 3.14.6 | unit / mocked / static | **496 / 496** each |
| Node 24, stub DOM | simulated | **52 / 52** |
| Real-site integration harness (rolled back), including role grant / revoke through the real Super Admin path | real Frappe + MariaDB, in-process | **68 / 68** |
| Real browser, Chromium: signed-in end-to-end workflow with UAT accounts | real browser + real HTTP sessions | **48 / 48** |
| Real browser, Chromium: visual matrix, 84 screens (7 viewports, light and dark) | real browser | **190 / 190**; 0 console errors |
| Real browser: stored-XSS checks | real browser | rendered as text, never executed |
| Dynamic API security tests | real HTTP | **44 / 44** |
| Read-only load test, 1 / 10 / 25 concurrent users | real HTTP (app server) | 0 errors; p95 82 / 107 / 383 ms; 21.5 req/s at 25 users |
| ruff / bandit / API check | static | clean / 0 High / 281 resolved |

## 0.2.0-rc.1 summary (earlier)

| Check | Kind | Result |
|---|---|---|
| Python suite (`tests/run_tests.py`), 5 consecutive runs, 3.12.3 | unit / mocked / static | **489 / 489** each |
| Python suite, 3.14.6, stdlib only | unit / mocked / static | **489 / 489** |
| Node 24 (home button 7, legacy portal page 16, SaarthiERP application 28), stub DOM | simulated | **51 / 51** |
| Built production bundle executed in Node with the stub DOM (guest sign-in, signed-in shell) | simulated | pass |
| Real-site integration (`tests/integration/it_saas_site.py`, on the designated existing test site), 3 runs | real Frappe + MariaDB, in-process, rolled back | **61 / 61** each; no data left behind |
| HTTP on the deployed site: `/saarthierp` and deep links served as a standalone page; bundles served; Guest refused (403) by every application API | real HTTP, Guest only | pass |
| ruff correctness (F, E9) | static | all checks passed |
| ruff extended | static | 48 findings, identical to 0.1.1-rc.5 |
| bandit runtime / tests | static | 0 High; runtime 2 × B608 (unchanged, analysed); tests 3 Low |
| Static Frappe 16.56 / ERPNext 16.54 API check | static | 278 / 278 resolved |
| Real browser, authenticated HTTP sessions, load testing | — | **not performed** |

Integration checks cover:
- sessions and navigation per role; refusal for no-role users, Administrator and Guest;
- the Super Admin can administer roles but read no payments;
- draft creation through the application with real ERPNext validation:
  - company access;
  - site-specific mandatory fields;
  - injection of extra fields refused;
  - bank reference required;
  - unknown invoices refused;
- the full workflow through the real action API: submit, verify, approve, with financial writes OFF:
  - separation of duties;
  - replay of the same request;
  - stale and duplicate actions refused;
  - approval and posting as distinct audit events;
- company isolation: lists, workspace, actions, overview, audit feed;
- filters and search, supplier profile, open items, creation context;
- notification queue outage during the after-commit callbacks: contained and logged.

New 0.2.0 Python tests (`test_saas`, 41):
- input validation;
- metrics, filters, sorting and supplier summaries;
- draft validation and allocation checks;
- site-mandatory fields;
- endpoint guards for every endpoint and user class;
- whitelisting (methods, no guest) and hidden internal arguments;
- visibility (company filter, Creator-only, permission-dropped rows, internal fields stripped);
- notification ownership;
- static checks: standalone page, route rule, no HTML sinks, endpoints exist, colours only as tokens, no e-mail or
  messaging, no submit / SQL / ignore_permissions in the application API.

## Earlier results (0.1.1-rc.5)

## Python test suite (`tests/run_tests.py`)

| Run | Interpreter | Tests | Passed | Failed / errors |
|---|---|---|---|---|
| 1 – 5 (consecutive) | Python 3.12.3 (`-B -E -s`) | 448 | **448** each | 0 |
| 6 | Python 3.14.6 (`-I -S`, stdlib only; Frappe not importable) | 448 | **448** | 0 |

Origin of the 448 tests:
- 354 from releases up to rc.2;
- 20 Phase 2.0 hardening tests (`test_phase20_hardening`);
- 43 Phase 2.2 business-rule tests (`test_phase22_business_rules`), covering:
  - ineligible-payment closure from every review stage and payment type, every later action refused, and re-entry;
  - failed-submission corrections: every keep and revoke path;
  - the audit and permission controls for corrections;
  - schema and adoption;
  - branch unsupported;
- 22 final-review tests (`test_final_review`):
  - in-app notifications (recipients, permission filtering, in-app only, after commit, failure isolation);
  - audit timeline paging;
  - percent-sign company names;
  - simulated concurrency (edit versus approval, verifier race, retry versus correction);
  - the nine-item correction audit checklist;
- 9 final-closure tests (F-04, in `test_final_review`): queue (Redis) unavailable at commit, with fault injection:
  - commit does not raise, and later after-commit callbacks still run;
  - a structured log entry is written (no names, amounts or message text);
  - a failing logger is contained, and a rolled-back transaction notifies nobody;
  - the approval path still starts the posting attempt;
  - a retry after a notification failure cannot duplicate the action;
  - a static guard against unguarded after-commit enqueues;
  - the fake Frappe database runs commit callbacks like Frappe 16.56: after COMMIT, without exception handling.

## Other checks

| Check | Result |
|---|---|
| Node 24: home button (7) + portal page (16, including F-05 "Result not confirmed"), stub DOM | 23 / 23 |
| JavaScript syntax; Python compile; JSON parse | OK |
| ruff 0.14.3, correctness rules (F, E9) | all checks passed |
| ruff 0.14.3, extended style rules | 48 findings, identical to rc.4 (inherited, style only) |
| bandit 1.8.6, runtime | 0 High; 2 × B608 (Medium severity, Low confidence) in the permission condition builders: analysed, no injection path, fail-closed |
| bandit 1.8.6, tests | 0 High; 3 Low (integration harness `subprocess`, no shell) |
| Static Frappe 16.56 / ERPNext 16.54 API verification | all references resolved (see the evidence archive) |
| Runtime import scan | `frappe`, this app and stdlib only |
| Microbenchmarks and simulated concurrency (in-memory, not production load) | see the evidence archive |
| Packaging hygiene | no secrets, dumps, site configuration, environment identifiers or placeholder publisher text |

## Not performed (source-only validation)

- installation on a site;
- migrate, patches or adoption against a database;
- `bench build`;
- integration tests IT-35 … IT-49 and the browser check;
- performance or load testing.

See `KNOWN-LIMITATIONS.md`.
