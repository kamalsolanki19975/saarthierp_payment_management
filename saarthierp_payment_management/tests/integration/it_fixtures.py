"""Synthetic fixtures for IT-35 ... IT-40 (REAL database writes, disposable integration site ONLY).

Run once, after the owner-approved site exists and ERPNext setup is complete:
	bench --site saarthierp-it-01 execute saarthierp_payment_management.tests.integration.it_fixtures.build

Writes and COMMITS synthetic data (the HTTP tests run in other processes and must see it) and a manifest at
<site>/private/saarthierp_it_manifest.json (mode 0600) holding the synthetic users' generated passwords/API keys.
All identities and secrets are synthetic and exist only on the disposable site, which is dropped afterwards.

Financial postings (submit / cancel of Payment Entries) happen here, on the disposable site only, to create ledger
rows. They are fixture actions by Administrator, not SaarthiERP workflow actions; SaarthiERP's
`saarthierp_payments_financial_writes` flag is NOT needed and is left OFF.
"""

import json
import os
import secrets

import frappe
from frappe.utils import nowdate

from saarthierp_payment_management import api, role_authority
from saarthierp_payment_management.constants import (
	PAYMENT_ENTRY, ROLE_APPROVER, ROLE_CREATOR, ROLE_VERIFIER, STATE_DOCTYPE)
from saarthierp_payment_management.tests.integration import it_guard

COMPANY = "SaarthiERP IT Co"
ABBR = "SITC"
OTHER_COMPANY = "SaarthiERP IT Other Co"
OTHER_ABBR = "SITO"
DOMAIN = "example.invalid"  # RFC 2606: never deliverable
USERS = {
	"superadmin": f"it-superadmin@{DOMAIN}",
	"creator": f"it-creator@{DOMAIN}",
	"verifier": f"it-verifier@{DOMAIN}",
	"acctmgr": f"it-acctmgr@{DOMAIN}",
	"otherco": f"it-otherco@{DOMAIN}",
}
SUPPLIERS = {"main": "IT Supplier", "graph_protected": "IT Graph Supplier P", "graph_clean": "IT Graph Supplier U",
	"big_protected": "IT Big Supplier P", "big_clean": "IT Big Supplier U"}
BIG = 501  # one past MAX_LINKED_DOCUMENTS_LISTED (frappe/desk/form/linked_with.py)
IT39_ITERATIONS = 20
MANIFEST = "saarthierp_it_manifest.json"


def _refuse_if_not_ready():
	it_guard.assert_isolated_site()
	if not frappe.is_setup_complete():
		frappe.throw("Complete the ERPNext setup wizard on the integration site first.")
	if str(frappe.conf.get("saarthierp_payments_financial_writes")) in ("1", "True", "true"):
		frappe.throw("Leave saarthierp_payments_financial_writes OFF for Phase 1.4.2 integration tests.")


def _company(name, abbr):
	if not frappe.db.exists("Company", name):
		frappe.get_doc({"doctype": "Company", "company_name": name, "abbr": abbr, "default_currency": "INR",
			"country": "India", "chart_of_accounts": "Standard"}).insert()
	return frappe.get_doc("Company", name)


def _supplier(name):
	if not frappe.db.exists("Supplier", name):
		group = frappe.db.get_value("Supplier Group", {"is_group": 0}, "name") or "All Supplier Groups"
		frappe.get_doc({"doctype": "Supplier", "supplier_name": name, "supplier_group": group}).insert()
	return name


def _user(email, roles, companies):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0],
			"user_type": "System User", "send_welcome_email": 0}).insert()
	doc = frappe.get_doc("User", email)
	doc.add_roles(*roles)
	for company in companies:
		if not frappe.db.exists("User Permission", {"user": email, "allow": "Company", "for_value": company}):
			frappe.get_doc({"doctype": "User Permission", "user": email, "allow": "Company",
				"for_value": company, "apply_to_all_doctypes": 1}).insert()
	password = secrets.token_urlsafe(18)
	from frappe.utils.password import update_password

	update_password(email, password)
	return password


def _grant_saarthi_roles(superadmin, assignments):
	"""Governed roles may only be granted by an active Platform Super Admin (D-01/D-02): do it as that user."""
	frappe.set_user(superadmin)
	try:
		for email, roles in assignments.items():
			frappe.get_doc("User", email).add_roles(*roles)
	finally:
		frappe.set_user("Administrator")


def _api_keys(email):
	from frappe.core.doctype.user.user import generate_keys

	frappe.set_user("Administrator")
	return generate_keys(email)  # {"api_key", "api_secret"} (user.py:1571-1587)


def _pe(company, supplier, amount, as_user):
	"""Draft outgoing supplier payment (in workflow scope: Pay + Supplier)."""
	co = frappe.get_cached_doc("Company", company)
	frappe.set_user(as_user)
	try:
		doc = frappe.get_doc({"doctype": PAYMENT_ENTRY, "payment_type": "Pay", "company": company,
			"posting_date": nowdate(), "party_type": "Supplier", "party": supplier,
			"paid_from": co.default_cash_account, "paid_to": co.default_payable_account,
			"paid_amount": amount, "received_amount": amount, "source_exchange_rate": 1,
			"target_exchange_rate": 1, "reference_no": "IT", "reference_date": nowdate()}).insert()
		return doc.name
	finally:
		frappe.set_user("Administrator")


def _submit_for_verification(name, creator):
	frappe.set_user(creator)
	try:
		result = api.submit_for_verification(name, 0, f"it-{name}")
	finally:
		frappe.set_user("Administrator")
	if not (isinstance(result, dict) and result.get("ok") is not False):
		frappe.throw(f"fixture: submit_for_verification failed for {name}: {result}")
	if not frappe.db.exists(STATE_DOCTYPE, {"payment_entry": name}):
		frappe.throw(f"fixture: no workflow state created for {name}")


def _post_and_cancel(name):
	doc = frappe.get_doc(PAYMENT_ENTRY, name)
	doc.submit()
	doc.reload()
	doc.cancel()


def build():
	_refuse_if_not_ready()
	frappe.set_user("Administrator")
	_company(COMPANY, ABBR)
	_company(OTHER_COMPANY, OTHER_ABBR)
	for s in SUPPLIERS.values():
		_supplier(s)

	settings = frappe.get_doc("Accounts Settings")
	settings.delete_linked_ledger_entries = 1  # IT-36: ERPNext on_trash deletes ledger rows before our guard
	settings.enable_immutable_ledger = 0  # otherwise ERPNext refuses earlier (accounts_controller.py:603-607)
	settings.save()

	pw = {
		"superadmin": _user(USERS["superadmin"], ["System Manager"], [COMPANY]),
		"creator": _user(USERS["creator"], ["Accounts User"], [COMPANY]),
		"verifier": _user(USERS["verifier"], ["Accounts User"], [COMPANY]),
		"acctmgr": _user(USERS["acctmgr"], ["Accounts Manager", "Accounts User"], [COMPANY]),
		"otherco": _user(USERS["otherco"], ["Accounts Manager", "Accounts User"], [OTHER_COMPANY]),
	}
	if not role_authority.super_admin_holders():
		# Disposable site only (gate above). Never run on production: owner decision D-01.
		role_authority.bootstrap_platform_super_admin(user=USERS["superadmin"])
	_grant_saarthi_roles(USERS["superadmin"], {USERS["creator"]: [ROLE_CREATOR],
		USERS["verifier"]: [ROLE_VERIFIER, ROLE_APPROVER], USERS["acctmgr"]: [ROLE_CREATOR]})
	for key in ("creator", "acctmgr", "otherco"):
		if not frappe.has_permission(PAYMENT_ENTRY, "delete", user=USERS[key]):
			frappe.throw(f"fixture precondition: {USERS[key]} lacks Payment Entry delete permission")
	admin_pw = secrets.token_urlsafe(18)
	from frappe.utils.password import update_password

	update_password("Administrator", admin_pw)  # disposable site only

	creator = USERS["creator"]
	pes = {}
	# IT-35 / IT-36 core set (PHASE1-4-1-IT-36-SPECIFICATION.md)
	pes["A"] = _pe(COMPANY, SUPPLIERS["main"], 1000, creator)
	_submit_for_verification(pes["A"], creator)
	_post_and_cancel(pes["A"])  # cancelled, ledger rows (reversed), State + Audit
	pes["B"] = _pe(COMPANY, SUPPLIERS["main"], 1100, creator)
	_submit_for_verification(pes["B"], creator)
	_post_and_cancel(pes["B"])
	frappe.db.delete(STATE_DOCTYPE, {"payment_entry": pes["B"]})  # audit-only inconsistency case
	pes["C"] = _pe(COMPANY, SUPPLIERS["main"], 1200, creator)
	_submit_for_verification(pes["C"], creator)  # draft with workflow record
	pes["D"] = _pe(COMPANY, SUPPLIERS["main"], 1300, creator)
	_post_and_cancel(pes["D"])  # cancelled, NO SaarthiERP records (control)
	pes["D2"] = _pe(COMPANY, SUPPLIERS["main"], 1310, creator)
	_post_and_cancel(pes["D2"])  # second control (HTTP route deletes it for real)
	pes["N"] = _pe(COMPANY, SUPPLIERS["main"], 1400, creator)
	_submit_for_verification(pes["N"], creator)
	_post_and_cancel(pes["N"])  # IT-36 step 8 negative control only
	pes["E_other"] = _pe(OTHER_COMPANY, SUPPLIERS["main"], 1500, USERS["otherco"])
	# IT-35 unprotected drafts deleted for real by the three routes x two users
	pes["U"] = [_pe(COMPANY, SUPPLIERS["main"], 100 + i, creator) for i in range(6)]
	# IT-37 bulk delete: 3 (synchronous) and 12 (> 10: background)
	pes["bulk3_protected"] = pes["C"]
	pes["bulk3_clean"] = [_pe(COMPANY, SUPPLIERS["main"], 200 + i, creator) for i in range(2)]
	p12 = _pe(COMPANY, SUPPLIERS["main"], 300, creator)
	_submit_for_verification(p12, creator)
	pes["bulk12_protected"] = p12
	pes["bulk12_clean"] = [_pe(COMPANY, SUPPLIERS["main"], 301 + i, creator) for i in range(11)]
	# IT-38 blocker graphs, rooted at a Supplier (every Payment Entry to it links to it)
	gp = [_pe(COMPANY, SUPPLIERS["graph_protected"], 400 + i, creator) for i in range(3)]
	_submit_for_verification(gp[0], creator)
	pes["graph_protected"] = gp
	pes["graph_clean"] = [_pe(COMPANY, SUPPLIERS["graph_clean"], 410 + i, creator) for i in range(3)]
	bp = [_pe(COMPANY, SUPPLIERS["big_protected"], 500 + i, creator) for i in range(BIG)]
	_submit_for_verification(bp[-1], creator)  # the protected one is beyond the first 500 in creation order
	pes["big_protected_count"] = len(bp)
	pes["big_protected_marker"] = bp[-1]
	pes["big_clean_count"] = BIG
	for i in range(BIG):
		_pe(COMPANY, SUPPLIERS["big_clean"], 2000 + i, creator)
	# IT-39 concurrency: drafts owned by the creator (only the creator may submit for verification)
	pes["it39"] = [_pe(COMPANY, SUPPLIERS["main"], 3000 + i, creator) for i in range(IT39_ITERATIONS)]
	# IT-40: an unrelated document type
	pes["note"] = frappe.get_doc({"doctype": "Note", "title": "IT unrelated note", "public": 1}).insert().name

	keys = {k: _api_keys(USERS[k]) for k in ("acctmgr", "creator", "otherco")}
	keys["Administrator"] = _api_keys("Administrator")
	frappe.db.commit()

	manifest = {"site": frappe.local.site, "created_on": nowdate(), "users": USERS,
		"passwords": {**pw, "Administrator": admin_pw}, "api_keys": keys, "companies": [COMPANY, OTHER_COMPANY],
		"suppliers": SUPPLIERS, "pes": pes,
		"state_names": frappe.get_all(STATE_DOCTYPE, pluck="name"),
		"audit_names": frappe.get_all("SaarthiERP Payment Workflow Audit Log", pluck="name")}
	path = frappe.get_site_path("private", MANIFEST)
	fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
	with os.fdopen(fd, "w") as fh:
		json.dump(manifest, fh, indent=1, default=str)
	print(f"IT_FIXTURES_OK manifest={path} (contains synthetic secrets of the disposable site; mode 0600)")


def load_manifest() -> dict:
	it_guard.assert_isolated_site()
	with open(frappe.get_site_path("private", MANIFEST)) as fh:
		return json.load(fh)
