# Installation, Upgrade, Configuration and Uninstall Guide

> Release 0.2.0 (Python package version `0.2.0`). Follow the operational checklist in `OPERATIONS.md` before enabling `saarthierp_payments_financial_writes: 1`.

## 1. Compatibility

| Component | Supported | Developed and statically verified against |
|---|---|---|
| Frappe | 16.56.x | 16.56.0, commit 49789a17 |
| ERPNext | 16.54.x (`required_apps`) | 16.54.0, commit 495380b5 |
| Python | ≥ 3.14 | test suite passes on 3.12.3 and 3.14.6 (stdlib only) |
| MariaDB / Redis | as required by Frappe 16 | — |
| Other apps | none required. Coexists with India Compliance, HRMS and Lending (no shared overrides) | override precedence checked at install |

## 2. Get the app (versioned release archive)

The app is distributed **only as versioned release archives** (owner decision, Phase 1.7). There is no git
repository. `bench get-app`, which expects a git source, is therefore not the supported route.

The archive contains a standard Frappe app layout: `pyproject.toml` (flit) and a `saarthierp_payment_management/`
package with `hooks.py`, `modules.txt` and `patches.txt`.

On the **isolated test bench** only:

```bash
sha256sum -c saarthierp_payment_management-0.2.0.tar.gz.sha256     # verify first
tar -xzf saarthierp_payment_management-0.2.0.tar.gz -C ~/frappe-bench/apps/
cd ~/frappe-bench
./env/bin/pip install -e apps/saarthierp_payment_management             # or: bench pip install -e ...
# add the app to sites/apps.txt (one name per line), then:
bench build --app saarthierp_payment_management
```

This route has not been validated on a real bench yet (IT-45).

## 3. Install on a site

```bash
bench --site <site> install-app saarthierp_payment_management
```

What happens, in Frappe's order (`frappe/installer.py install_app`):

1. `required_apps` makes sure ERPNext is installed.
2. **`before_install`** runs the adoption check (`adoption.py`). On a fresh site it reports
   `"absent"` and changes nothing. On a site with an earlier build of the two DocTypes, see the migration guide.
3. Module Def **SaarthiERP Payment Management** is created. The two DocTypes and the Desk page
   `payment-management` are synced.
4. Patches are **marked as completed, not run** (Frappe's normal behaviour on install).
5. **`after_install`**:
   - creates the four roles (Creator, Verifier, Approver, Platform Super Admin), assigned to nobody;
   - checks override precedence and **refuses** if another app's override of one of the eight methods is in effect.

No fixtures are shipped. No existing Role, Workflow, Custom Field or Property Setter is touched.

## 4. First Platform Super Admin (one time, command line only)

```bash
bench --site <site> execute saarthierp_payment_management.role_authority.bootstrap_platform_super_admin \
  --kwargs "{'user': 'named.person@example.com'}"
```

The bootstrap refuses if:
- it is called over HTTP;
- the target is Administrator or Guest;
- the target user is disabled or not a System User;
- the role is missing;
- **any** Super Admin already exists (it is single-use).

Refusals are written to Error Log.

From then on, only an active Platform Super Admin may grant or remove the four roles, on the standard **User** form.
Administrator cannot. The last active Super Admin cannot be removed, disabled or deleted.

## 5. Give people access

Access needs **two** things:

1. **A SaarthiERP role**, granted by a Super Admin on the User form:
   - Creator, Verifier and/or Approver for payment work;
   - Platform Super Admin for role administration only. **This role grants no payment access.**
2. **A Company User Permission** for every company whose payments the user may see:
   User Permission, Allow = `Company`, applicable to all DocTypes or to Payment Entry.
   **Access is fail-closed:** without a Company User Permission a user sees no SaarthiERP data. This applies to
   Administrator and System Managers too.

Users holding a role then see:
- the **Payment Management** button on the Desk home page;
- the Payment Management tile on the apps screen.

Both open `/desk/payment-management`. Administrator never sees the button, and every portal API refuses Administrator.

## 6. Configuration reference (`site_config.json`)

| Key | Default | Meaning |
|---|---|---|
| `saarthierp_payments_financial_writes` | absent = **OFF** | Only an explicit `1` / `true` lets an approval submit the Payment Entry to accounts. Anything else, including malformed values, is OFF. Leave it OFF until the owner authorises financial writes |
| `saarthierp_payment_management_allow_uninstall_with_data` | absent = OFF | Must be explicitly `1` to uninstall while workflow or audit records exist (§8) |

No other settings. The app writes neither key.

## 6a. The SaarthiERP application (0.2.0)

- **URL:** `https://<site-host>/saarthierp`. Deep links such as `/saarthierp/payments/<Payment Entry>` work directly
  and survive refresh. Routing comes from `website_route_rules`: `/saarthierp/<path>` renders `www/saarthierp.html`.
- **Sign-in:** a signed-out visitor sees the SaarthiERP sign-in, which uses Frappe's own `/api/method/login`. It
  admits only enabled System Users who hold a SaarthiERP role; Administrator and Guest are refused.
- **Required after installing or upgrading:**
  - `bench build --app saarthierp_payment_management` (builds `saarthierp_app.bundle.js` / `.css`);
  - a restart of the web and worker processes, because new Python modules and hooks load only at process start.
- The Desk page `/desk/payment-management` remains available as a fallback.

## 7. Upgrade (from a newer release archive)

```bash
bench --site <site> backup --with-files                # first; verify the backup
sha256sum -c saarthierp_payment_management-<new>.tar.gz.sha256
mv apps/saarthierp_payment_management ~/saarthierp_payment_management-<old>   # keep the old release for rollback
tar -xzf saarthierp_payment_management-<new>.tar.gz -C apps/
./env/bin/pip install -e apps/saarthierp_payment_management
bench --site <site> migrate          # 0.1.1-rc.5 -> 0.2.0-rc.4: no schema change; migrate is optional
bench build --app saarthierp_payment_management
bench --site <site> clear-cache && bench --site <site> clear-website-cache
sudo supervisorctl restart <bench>-web: <bench>-workers:   # new modules and hooks are loaded at process start
```

Rollback: put the old release directory back, reinstall it with `pip install -e`, and restore the backup if the new
release's patches have already run.

| Phase of migrate | What runs |
|---|---|
| `pre_model_sync` | the adoption patch (idempotent: `"owned"` → nothing to do) |
| `post_model_sync` | the roles patch (idempotent) |
| `after_migrate` | override precedence re-check: a warning plus an Error Log entry on conflict. It never blocks the migrate |

Patches are recorded in Patch Log and run once per site.

Take a backup before every upgrade (`bench --site <site> backup --with-files`).

## 8. Uninstall and data retention

**Warning.** `bench --site <site> uninstall-app saarthierp_payment_management` drops this app's DocTypes and
therefore their **tables**: the complete workflow state and the payment **audit history**.

- **While records exist:** the app's `before_uninstall` hook refuses unless
  `saarthierp_payment_management_allow_uninstall_with_data: 1` is set.
- **Before removing anything:** take and verify a backup (`bench --site <site> backup`) and export the audit log.
- **Payment Entries:** they are ERPNext documents and are **not** deleted by uninstalling. Their deletion protection
  ends with the app.
- **Roles:** the four roles remain as standard Role records. Remove them separately if required.

## 9. Rollback of an installation

| Situation | Steps |
|---|---|
| Fresh install, no records yet | `bench --site <site> uninstall-app saarthierp_payment_management` (allowed while the tables are empty), then remove the app from the bench with `bench remove-app saarthierp_payment_management` |
| After use | restore the pre-install backup (`bench --site <site> restore <backup.sql.gz>`). Uninstalling would delete the audit history |
