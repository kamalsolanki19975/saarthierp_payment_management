# Operations guide — 0.2.0

> Financial writes stay OFF (`saarthierp_payments_financial_writes` absent / 0) until the business explicitly
> authorises them.

## 1. Platform Super Admin provisioning (one time)

The bootstrap grants exactly one role, **SaarthiERP Platform Super Admin**, to one named, enabled System User.

```bash
bench --site <site> execute saarthierp_payment_management.role_authority.bootstrap_platform_super_admin \
  --kwargs "{'user': '<named.person@company>'}"
```

How the bootstrap behaves:
- It runs only from the command line; it is not reachable over HTTP or from Server Scripts.
- It is **single-use**: it refuses once any holder exists.
- It refuses Administrator, Guest, disabled users, Website Users and unknown users.
- Refusals are written to Error Log.
- The grant goes through `User.save`, so Frappe records it in the user's history / Permission Log.
- It changes no other permission and creates no workflow or audit record.

Rollback: before anything else depends on the appointment, the role row can be removed by a database administrator
(the application itself refuses to remove the last active Super Admin). Prefer appointing the correct person first
time: confirm the login with the business owner before running the command.

## 2. Assigning and revoking roles

Only an active Platform Super Admin may grant or remove the four SaarthiERP roles.

**To grant or revoke a role:**
1. Open **Users & Roles** in the application, then **Open user administration (ERPNext)**.
2. Open the user's record, then edit the roles: Creator, Verifier or Approver.
3. Save.

**Rules enforced by the role-authority hooks:**
- Administrator cannot grant these roles.
- The last active Super Admin cannot be removed, disabled or deleted.

**Effect on active sessions:** a grant or revocation takes effect on the user's next request. Every application call
re-reads the user's roles on the server. No sign-out is needed.

**Separation of duties:** these rules are enforced by the workflow engine, not by role combinations.
- One person may hold Verifier and Approver.
- That person can never approve a payment they created, verified or edited in the current review.
- Creator and Verifier may be the same person.

## 3. Company permissions

A SaarthiERP user sees a payment only when **both** of these hold:
- they have a **Company User Permission** for the payment's company (User Permission, Allow = Company);
- standard Payment Entry read permission allows it.

A user without any Company permission sees nothing; this is fail-closed. Grant only the companies the user works for.

Audit events are shown under the company the payment belonged to **when the event was recorded**.

## 4. Onboarding a user

1. Create the User in ERPNext as a System User, with the standard accounting roles your process requires (for
   example Accounts User, for Payment Entry access).
2. Add Company User Permissions.
3. The Super Admin adds the SaarthiERP role(s).
4. The user signs in at `https://<site>/saarthierp`, or through the normal `/login`; admitted users land in the
   application.

## 5. Backup and recovery

**Before every upgrade:**
- run `bench --site <site> backup --with-files`;
- verify the backup: `gzip -t` on the database dump, check that its last line contains "Dump completed", and
  `tar -tf` the file archives;
- keep a copy of `apps/saarthierp_payment_management` and of `sites/assets/assets.json`.

**Recovery of the application code:**
1. Put the saved app directory back.
2. Run `pip install -e apps/saarthierp_payment_management`.
3. Restore `assets.json` (or run `bench build --app saarthierp_payment_management`).
4. Clear the cache, then restart the web and worker processes.

**Recovery of data:** `bench --site <site> restore <database.sql.gz> --with-public-files ... --with-private-files ...`
(this restores the whole site to the backup time).

Workflow and audit records are append-only, and Payment Entries that carry them cannot be deleted. Uninstalling the
app is refused while audit history exists, by design.

## 6. Upgrade and rollback

See `INSTALLATION.md` §7. 0.2.0-rc.1 → 0.2.0-rc.4 has no schema change and no migrate. After `bench build`, a restart
of web and workers is required (new Python module and hooks).

**Rollback** is the reverse: the previous app directory, its `assets.json`, clear the cache, and a restart.

## 7. Monitoring recommendations

| Signal | Where | Why |
|---|---|---|
| `notification_enqueue_failed` entries | site log via `frappe.logger("saarthierp_payment_management")` | in-app notifications are best-effort; repeated failures mean Redis or the workers are down |
| Error Log titles starting "SaarthiERP" | Error Log | notification preparation, landing or bootstrap problems |
| Workflow stage "Accounting Submission Failed" | Payments → Posting failed | only once financial writes are enabled |
| HTTP 5xx rate and p95 latency of `/api/method/saarthierp_payment_management.*` | nginx / gunicorn logs | measured capacity on 1 vCPU: about 25 concurrent active users (p95 383 ms) |
| CPU sustained above 80 % | host | the load test saturated one vCPU at 25 users |
| Background queue depth | `bench --site <site> show-pending-jobs` | notifications are delivered by the short worker |

## 8. Production deployment checklist

Every item must be confirmed before go-live.

- [ ] Business UAT completed and signed off (`UAT-CHECKLIST.md`).
- [ ] Platform Super Admin appointed (named person) and roles assigned by them.
- [ ] Company User Permissions reviewed for every SaarthiERP user.
- [ ] Verified backup taken immediately before deployment; rollback copy of the app and `assets.json` kept.
- [ ] Release archive checksum verified (`sha256sum -c`).
- [ ] Deployed during an agreed window (one web/worker restart, about 20 s).
- [ ] Post-deployment checks: `/saarthierp` loads; Guest refused by the API; the browser smoke run passes.
- [ ] Content-Security-Policy header considered at the reverse proxy (not set by Frappe or this app).
- [ ] **Financial writes** (`saarthierp_payments_financial_writes: 1`): enabled **only** after explicit written
  business authorisation, and after a posting test on a disposable copy of the site.
- [ ] UAT test accounts (`sepm-uat-*`) disabled after UAT.

## 9. Complete payment history (0.2.0-rc.4)

The 0.2.0 "2,000 most recent records" window has been removed. All lists, counts, dashboard metrics and supplier
summaries are computed in SQL by `saas_query.py`:
- one join of workflow state to Payment Entry, on its primary key;
- the workflow DocType's own permission condition;
- filters, sorting (newest submission first by default), `LIMIT`/`OFFSET` and `COUNT` / `SUM` aggregates.

**Measured with 2,150+ records:** list 47–54 ms, overview 88–111 ms, supplier list 83–86 ms.

**Query plan:**
- a single pass over the narrow workflow-state table (one row per payment), with Payment Entry joined via `PRIMARY`;
- cost grows linearly with the visible history;
- re-measure at about 50,000 payments.

## 10. Content-Security-Policy

The SaarthiERP page (`/saarthierp`, every sub-path) is served with:

    default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self';
    connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'

**How the page is built for it:**
- no inline script or style;
- the CSRF token is in a `<meta>` tag;
- the theme bootstrap is an external file;
- the font is declared in the CSS bundle;
- components style elements through the CSS object model.

**Scope.** The header is set by the application for that page only. ERPNext Desk and Frappe pages need inline script,
so they are deliberately unaffected. A site-wide policy for the Desk would be a separate reverse-proxy decision,
started in report-only mode.

**Verification:**
- `curl -skI https://<site>/saarthierp | grep -i content-security-policy`;
- the browser suites assert there are no "Refused to …" console messages.

## 11. Exact backup, restore and recovery commands

```bash
# Backup (database + public + private files) to a dedicated directory, then verify it
B=<backup-root>/$(date -u +%Y%m%dT%H%M%SZ)
mkdir -p $B && bench --site <site> backup --with-files --backup-path $B
gzip -t $B/*database.sql.gz && zcat $B/*database.sql.gz | tail -c 300 | grep -q "Dump completed"
tar -tf $B/*-files.tar >/dev/null && tar -tf $B/*private-files.tar >/dev/null
(cd $B && sha256sum * > SHA256SUMS-backup && chmod 600 *)          # the site_config backup holds credentials

# Application rollback (code only)
tar -czf $B/installed-app.tar.gz -C apps saarthierp_payment_management     # taken before every upgrade
cp sites/assets/assets.json $B/assets.json.before
# to roll back:
rm -rf apps/saarthierp_payment_management && tar -xzf $B/installed-app.tar.gz -C apps/
./env/bin/pip install -e apps/saarthierp_payment_management   # or: uv pip install --python env/bin/python -e ...
cp $B/assets.json.before sites/assets/assets.json
bench --site <site> clear-cache && bench --site <site> clear-website-cache
sudo supervisorctl restart <bench>-web: <bench>-workers:

# Full data restore (returns the WHOLE site to the backup time; drill only on a disposable copy)
bench --site <site> restore $B/<...>-database.sql.gz \
  --with-public-files $B/<...>-files.tar --with-private-files $B/<...>-private-files.tar
```

There is no migration rollback to worry about: 0.2.0-rc.1 → rc.3 contain no schema change and no patch. The
workflow and audit tables keep their rows on rollback.

**Process recovery:**
- `sudo supervisorctl status`, then `sudo supervisorctl restart <bench>-web:` for the web processes and
  `<bench>-workers:` for the workers and scheduler;
- Redis: `sudo supervisorctl restart <bench>-redis:`. Notifications queued during an outage are lost: in-app
  notifications are best-effort, and the work stays visible in each user's queue.

## 12. Monitoring, retention and escalation

| Item | Command / source | Threshold |
|---|---|---|
| Disk | `df -h /` | alert at 85 % (the test host is at 75 %) |
| CPU / memory | `uptime`, `free -m`, or the host monitor | sustained CPU over 80 % or available memory under 300 MB |
| Failed jobs | `bench --site <site> show-pending-jobs`; RQ failed registry | any job failing repeatedly |
| Errors | Error Log (Desk), `logs/web.error.log`, `logs/worker.error.log` | new "SaarthiERP" titles |
| Refused direct submissions | `grep payment_submission_refused logs/saarthierp_payment_management.log` | review regularly; repeated attempts by one user need follow-up |
| Notification delivery | `grep notification_enqueue_failed sites/<site>/logs/saarthierp_payment_management.log` | any |
| Database | `mysqladmin status`, slow query log | slow queries over 1 s |
| Backups | `ls -la` of the backup directory; verify as in §11 | daily backup missing |

**Retention:**
- daily backups for 14 days, weekly for 8 weeks, plus the backup taken before every release;
- Frappe log rotation as configured by bench (`logs/` is rotated by bench's logrotate configuration).

**Escalation:**
1. Application administrator (Platform Super Admin) for access and role issues.
2. ERPNext / server administrator for process, Redis or database failures.
3. The SaarthiERP publisher for application defects.

Financial anomalies go to the finance owner immediately; no payment is posted while financial writes are OFF.

## 13. After Business UAT: cleanup that preserves the audit trail

Do this **only after formal UAT sign-off**. The UAT Payment Entries and their workflow and audit records stay
permanently: they are deletion-protected by design.

1. As System Manager, **disable** each `sepm-uat-*@example.invalid` user (User → Enabled = off). Do not delete them;
   audit events reference these users.
2. Optionally remove their SaarthiERP roles through the Platform Super Admin.
3. Keep the UAT supplier. Do not cancel or delete the UAT Payment Entries; they are drafts, never posted.
4. Verify: signing in as a disabled user fails; `/saarthierp` stays usable for real users; the audit history of the UAT
   payments is unchanged.

## 14. Socket.io network restriction (S-1, host level)

Frappe's socket.io server listens on all interfaces (`*:9000`) and offers no bind-address option. A dedicated nftables
table drops TCP 9000 unless it is addressed to the loopback address. The nginx `/socket.io` proxy (127.0.0.1:9000)
is unaffected; no other port is touched; the policy stays "accept"; fail2ban's table is untouched.

| Item | Location |
|---|---|
| Rule | `/etc/saarthierp/saarthierp-socketio-guard.nft` (table `inet saarthierp_s1`) |
| Persistence | `saarthierp-socketio-guard.service` (oneshot, enabled; loads only that table, never flushes) |
| Verify | `sudo nft list table inet saarthierp_s1`; `curl http://<public-ip>:9000/socket.io/?EIO=4&transport=polling` → no response; `curl https://<site>/socket.io/?EIO=4&transport=polling` → 200 |
| Roll back | `sudo nft delete table inet saarthierp_s1 && sudo systemctl disable --now saarthierp-socketio-guard.service` |

A cloud firewall that allows only 22 / 80 / 443 inbound is still recommended for production.
