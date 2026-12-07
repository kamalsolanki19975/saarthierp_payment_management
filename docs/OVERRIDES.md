# Standard methods overridden by SaarthiERP Payment Management

The app registers eight entries in `override_whitelisted_methods`. Frappe applies them only where a whitelisted method
is called by name over RPC:
- `handler.py` (`/api/method`);
- `api/v2.py`;
- `api/discovery.py`;
- `mcp/tools/methods.py`;
- `desk/treeview.py` and `model/mapper.py` (they resolve through the same `frappe.override_whitelisted_method`).

Direct server-side Python calls are unaffected. There is **no monkeypatching** and **no change to Frappe or ERPNext
files**.

Each wrapper has the same signature as the original. Its behaviour differs only for:
- the two SaarthiERP DocTypes, `SaarthiERP Payment Workflow State` and `SaarthiERP Payment Workflow Audit Log`;
- a Payment Entry that has SaarthiERP workflow or audit records (a "protected" Payment Entry).

For everything else it calls Frappe's original function with the original arguments.

| # | Original method | Why it is wrapped | Behaviour change (SaarthiERP DocTypes / protected Payment Entries only) |
|---|---|---|---|
| 1 | `frappe.desk.form.linked_with.get` | Returns a `hidden_count` per linked DocType from an unscoped query, which would disclose how many inaccessible SaarthiERP records exist | The two DocTypes are left out of the linked-document panel |
| 2 | `frappe.desk.notifications.get_open_count` | Counts caller-chosen linked DocTypes without permission scoping | The two DocTypes are dropped from the counted items |
| 3 | `frappe.desk.doctype.dashboard_chart.dashboard_chart.get` | Accepts an ad-hoc chart definition; the heatmap aggregates with an unscoped query | Charts on the two DocTypes are refused |
| 4 | `frappe.desk.search.search_link` | A caller-supplied `query` could bypass `permission_query_conditions` | Administrator, Guest or a custom `query` on the two DocTypes gets an empty result; `ignore_user_permissions` is dropped for them |
| 5 | `frappe.desk.search.search_widget` | Same | Same |
| 6 | `frappe.client.validate_link_and_fetch` | Same | Same (empty result) |
| 7 | `frappe.desk.form.linked_with.get_linked_docs_to_delete` | The delete dialog would list, or reveal through its error, SaarthiERP records linked to a payment | Generic refusal if the root is protected, if the graph reaches a SaarthiERP record or protected Payment Entry, or if the listing is **truncated** (> 500 documents, not fully inspected) |
| 8 | `frappe.desk.form.linked_with.delete_all_linked_docs` | Could delete or queue the deletion of a graph containing protected records; past the cap it falls back to uncapped background discovery | Same refusal, decided **before** anything is deleted or queued. The capped blocker walk always runs for a root |

The refusal is the generic `ProtectedDeletionError`. It contains no names, DocTypes, identifiers or counts.

## Coexistence

- **Precedence:** Frappe uses the **last** registered override for a method (`frappe.override_whitelisted_method`).
  `install.after_install` refuses to finish if another app's override is in effect for any of the eight methods.
  `install.after_migrate` re-checks after every migrate and writes an Error Log entry and a warning if a conflict
  appears later.
- **Apps checked:** as of 2026-11-18 the reference bench was checked: Frappe 16.56.0 (17 overrides), ERPNext 16.54.0
  (1), India Compliance 16.11.0 (1), HRMS, and Lending (none). None of these apps overrides any of the eight methods.
- **Normal ERPNext behaviour:** for DocTypes other than the two SaarthiERP ones, and for Payment Entries without
  SaarthiERP records, every wrapper returns the original function's result unchanged. This is asserted by the mocked
  tests in `tests/test_phase13_frappe.py` and `tests/test_phase14_deletion.py`. The real-site check is IT-40, which is
  pending.
