# Migration Guide: adopting an earlier `amba_garments` build

> Release 0.2.0. This guide concerns only sites that ran
> an earlier development build. The app itself has no dependency on `amba_garments`.

**Not executed anywhere. Never run on production.** The adoption code is unit- and mock-tested only.
Its first real run must be on a disposable copy of a site (IT-46, pending).

## 1. Which sites need this

Only sites where an **earlier development build** of SaarthiERP Payment Management was installed inside the
`amba_garments` app. On those sites:
- the DocTypes `SaarthiERP Payment Workflow State` and `SaarthiERP Payment Workflow Audit Log` exist in module
  **Amba Garments**;
- the code lives in `amba_garments/saarthierp_payments/` and is registered in `amba_garments/hooks.py`.

| Site | Status (as of 2026-11-18) |
|---|---|
| Sites that never ran an earlier build (including production sites that only have released versions) | **Not affected.** `before_install` reports `"absent"` and the install is a fresh install. If it reports `"adopt"` or refuses on such a site, stop and investigate |
| Development / test sites that ran the Phase 1 … 1.4.2 code | Affected: follow §3 |

## 2. What adoption does and does not do

| Does | Does not |
|---|---|
| Change `tabDocType.module` of the two DocTypes to `SaarthiERP Payment Management` | touch any row, table or column. Workflow records, audit events and their links to Payment Entries (record name = Payment Entry name) stay as they are |
| Refuse when the DocType belongs to a module other than `Amba Garments` | create duplicate DocTypes or tables. The DocType names are unchanged, so the tables `tabSaarthiERP Payment Workflow State` / `…Audit Log` are reused |
| Refuse when the schema is incompatible: a field exists on the site but not in the app; a field's type, options or unique flag differ; or autoname, istable, issingle or is_submittable differ. Fields that exist only in the app are additive and allowed | change a DocType partially. It decides for both DocTypes first, then acts |
| Refuse while the previous app still ships the DocType JSON, because that app's next migrate would take the DocType back | run on its own. It is called by `before_install` and the `pre_model_sync` patch |

Re-running it is a no-op (`"owned"`). A dry run is available from the bench console:
`saarthierp_payment_management.adoption.adopt_existing_doctypes(dry_run=True)`.

## 3. Procedure (maintenance window; one site at a time)

Background, verified in Frappe 16.56.0:
- `bench migrate` deletes the DocType *record* of any DocType whose JSON file no longer exists in any installed app
  (`frappe/model/sync.py remove_orphan_doctypes`). The table and its rows remain, but the DocType definition is lost
  until something recreates it.
- `install-app` does not run patches.

Hence the order below. Do **not** run `bench migrate` between steps 3 and 5.

1. **Backup.** Run `bench --site <site> backup --with-files` and verify it (restore it on a scratch site).
2. **Record the before-state.** Count the State and Audit rows and hash the audit rows (queries in the IT-36
   specification, §4). Keep the output.
3. **Remove the old code from `amba_garments`** (source change only; review it as a normal change):
   - delete `amba_garments/saarthierp_payments/`;
   - delete `amba_garments/amba_garments/doctype/saarthierp_payment_workflow_state/` and
     `…/saarthierp_payment_workflow_audit_log/`;
   - in `amba_garments/hooks.py`, delete the SaarthiERP entries:
     - the Payment Entry `doc_events`;
     - the SaarthiERP handlers for User, Role and Role Profile;
     - the two `permission_query_conditions` and two `has_permission` entries;
     - the eight `override_whitelisted_methods`;
   - in `amba_garments/patches.txt`, delete the line `amba_garments.saarthierp_payments.patches.create_saarthierp_payment_roles`.
     Its Patch Log entry stays; it is harmless.
4. **Restart workers and web** so that the old hooks are no longer loaded: `bench restart`. Until step 5 completes,
   Payment Entry edits are not recorded by the workflow, so keep the window short and stop user activity.
5. **Get and install the app:**
   ```bash
   # unpack and register the release archive as in INSTALLATION.md §2, then:
   bench --site <site> install-app saarthierp_payment_management
   ```
   `before_install` must print `"decision": "adopt"` for both DocTypes. If it refuses, nothing has been changed:
   read the message, fix the cause and repeat step 5.
6. **Migrate and restart:**
   ```bash
   bench --site <site> migrate
   bench build --app saarthierp_payment_management
   bench restart
   ```
7. **Verify.** Repeat step 2 and compare: the counts and audit hash must be identical. Then check:
   - `DocType.module` = `SaarthiERP Payment Management` for both DocTypes;
   - the four roles exist with the same holders;
   - Patch Log shows the adoption patch;
   - no override conflict appears in Error Log.
8. **Role holders and permissions are unchanged.** Roles are standard Role records keyed by name, and Has Role rows are
   untouched.

## 4. Rollback

| When | How |
|---|---|
| Adoption refused in step 5 | nothing was changed by the app. Restore the `amba_garments` code from step 3 (git) and restart if you want to return to the old build |
| After step 5 or 6 | restore the step 1 backup (database and the `amba_garments` checkout), then `bench restart`. **Do not** use `uninstall-app` to roll back: it would drop the adopted tables and the audit history (the app refuses while records exist) |

## 5. Fresh installations

No migration needed: see INSTALLATION.md §3. `before_install` reports `"absent"`, and Frappe creates
the DocTypes normally.
