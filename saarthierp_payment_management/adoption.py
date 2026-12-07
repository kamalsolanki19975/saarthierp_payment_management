"""Adopt SaarthiERP workflow DocTypes that an earlier installation created under another module (Phase 1.6).

Earlier development builds shipped "SaarthiERP Payment Workflow State" and "SaarthiERP Payment Workflow Audit Log" in
the `Amba Garments` module of the amba_garments app. On such a site the DocType records, their tables and their rows
already exist. This module hands ownership of those DocTypes to the `SaarthiERP Payment Management` module WITHOUT
touching the tables or rows:

- fresh site (DocType absent): nothing to do; the normal install sync creates the DocTypes;
- already owned by our module: nothing to do (idempotent);
- owned by an allowed previous module, compatible schema, and the previous app no longer ships the DocType files:
  only `tabDocType.module` is changed. Rows, names (= Payment Entry names) and audit history are untouched;
- anything else: refuse with a clear error (nothing is changed).

Compatibility (pure, `compare_schema`): every field present in the database definition must exist in the app
definition with the same fieldtype, options and unique flag (Select fields: the app may add options, never drop one); autoname, istable, issingle and is_submittable must
match. Fields that exist only in the app definition are additive and allowed. Removing or retyping a field is refused
because it could orphan or misinterpret stored audit data.

Runs from `before_install` (fresh `install-app`: Frappe marks patches as done instead of running them) and from the
`pre_model_sync` patch (sites that already have the app and run `bench migrate`).
"""

import json
import os

TARGET_MODULE = "SaarthiERP Payment Management"
TARGET_APP = "saarthierp_payment_management"
# Modules an earlier build may have used. Adoption from any other module is refused.
ALLOWED_PREVIOUS_MODULES = ("Amba Garments",)
DOCTYPES = ("SaarthiERP Payment Workflow State", "SaarthiERP Payment Workflow Audit Log")
COMPARED_FIELD_PROPS = ("fieldtype", "options", "unique")
COMPARED_DOCTYPE_PROPS = ("autoname", "istable", "issingle", "is_submittable")


class AdoptionRefused(Exception):
	pass


def scrub(name: str) -> str:
	return name.replace(" ", "_").replace("-", "_").lower()


def app_definition(doctype: str) -> dict:
	here = os.path.dirname(os.path.abspath(__file__))
	path = os.path.join(here, "saarthierp_payment_management", "doctype", scrub(doctype), scrub(doctype) + ".json")
	with open(path) as fh:
		return json.load(fh)


def _norm(value):
	"""Unset, empty, 0 and False are the same thing in DocType metadata (JSON omits defaults, the DB stores 0)."""
	return "" if value in (None, "", 0, "0", False) else value


def compare_schema(db_doctype: dict, db_fields: list[dict], app_def: dict) -> list[str]:
	"""Pure. Problems that make adoption unsafe; [] means compatible."""
	problems = []
	for prop in COMPARED_DOCTYPE_PROPS:
		if _norm(db_doctype.get(prop)) != _norm(app_def.get(prop)):
			problems.append(f"DocType property {prop!r} differs (site={db_doctype.get(prop)!r}, app={app_def.get(prop)!r})")
	app_fields = {f["fieldname"]: f for f in app_def.get("fields", []) if f.get("fieldname")}
	for f in db_fields:
		name = f.get("fieldname")
		if not name:
			continue
		if name not in app_fields:
			problems.append(f"field {name!r} exists on the site but not in the app definition")
			continue
		for prop in COMPARED_FIELD_PROPS:
			site_value, app_value = f.get(prop), app_fields[name].get(prop)
			if prop == "options" and f.get("fieldtype") == "Select" == app_fields[name].get("fieldtype"):
				# Phase 2.2: adding Select options is additive (stored values stay valid). Only an option the site has and
				# the app lacks could invalidate stored data, so that is refused.
				missing = set((site_value or "").split("\n")) - set((app_value or "").split("\n"))
				if missing:
					problems.append(f"field {name!r}: Select options {sorted(missing)!r} exist on the site but not in the app")
				continue
			if _norm(site_value) != _norm(app_value):
				problems.append(f"field {name!r}: {prop} differs (site={site_value!r}, app={app_value!r})")
	return problems


def plan(doctype, current_module, problems, previous_app_still_ships) -> str:
	"""Pure decision: 'absent' | 'owned' | 'adopt' | raises AdoptionRefused."""
	if current_module is None:
		return "absent"
	if current_module == TARGET_MODULE:
		return "owned"
	if current_module not in ALLOWED_PREVIOUS_MODULES:
		raise AdoptionRefused(f"{doctype} belongs to module {current_module!r}, which is not an allowed previous owner.")
	if previous_app_still_ships:
		raise AdoptionRefused(
			f"{doctype} is still shipped by the app that owns module {current_module!r}. Remove its DocType folder and "
			"SaarthiERP hooks from that app first (see docs/MIGRATION.md); otherwise its next migrate "
			"would take the DocType back.")
	if problems:
		raise AdoptionRefused(f"{doctype} schema is incompatible: " + "; ".join(problems))
	return "adopt"


# ---------------------------------------------------------------- frappe side

def _previous_app_ships(frappe, module, doctype) -> bool:
	app = frappe.db.get_value("Module Def", module, "app_name")
	if not app or app == TARGET_APP or app not in frappe.get_installed_apps():
		return False
	try:
		module_path = frappe.get_module_path(module)
	except Exception:
		return False
	return os.path.exists(os.path.join(module_path, "doctype", scrub(doctype), scrub(doctype) + ".json"))


def adopt_existing_doctypes(dry_run=False) -> dict:
	import frappe

	report = {}
	decisions = {}
	for doctype in DOCTYPES:
		current = frappe.db.get_value("DocType", doctype, "module")
		problems, ships = [], False
		if current and current != TARGET_MODULE:
			db_doctype = frappe.db.get_value("DocType", doctype, list(COMPARED_DOCTYPE_PROPS), as_dict=True) or {}
			db_fields = frappe.get_all("DocField", filters={"parent": doctype, "parenttype": "DocType"},
				fields=["fieldname", *COMPARED_FIELD_PROPS])
			problems = compare_schema(dict(db_doctype), [dict(f) for f in db_fields], app_definition(doctype))
			ships = _previous_app_ships(frappe, current, doctype)
		try:
			decisions[doctype] = (plan(doctype, current, problems, ships), current)
		except AdoptionRefused as exc:
			# Nothing has been changed for either DocType yet (decide for both first, then act).
			frappe.throw(f"SaarthiERP Payment Management adoption refused: {exc}", title="Adoption refused")
	for doctype, (decision, current) in decisions.items():
		if decision == "adopt" and not dry_run:
			if not frappe.db.table_exists(doctype):
				frappe.throw(f"SaarthiERP Payment Management adoption refused: table for {doctype} is missing.")
			# Ownership only: no row, table or column is changed here.
			frappe.db.set_value("DocType", doctype, "module", TARGET_MODULE, update_modified=False)
		report[doctype] = {"decision": decision, "previous_module": current}
	print("SaarthiERP Payment Management adoption:", json.dumps(report, sort_keys=True))
	return report
