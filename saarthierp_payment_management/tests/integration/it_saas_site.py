"""Real-site integration checks for the independent SaarthiERP application (0.2.0), run INSIDE Frappe on a real
MariaDB database, ALWAYS rolled back.

	SAARTHIERP_IT_SITE_OK=<site> bench --site <site> execute \
		saarthierp_payment_management.tests.integration.it_saas_site.run

Everything happens in one database transaction that is rolled back at the end, success or failure:
- temporary users, roles, Company User Permissions and a temporary supplier are created;
- a draft Payment Entry is created through saas_api.create_payment and taken through the real workflow API
  (submit, verify, approve with financial writes OFF, so nothing is posted);
- nothing is committed, no after-commit callback is run against the real queue, and user caches are cleared after the
  rollback. Refuses to run unless SAARTHIERP_IT_SITE_OK names this site and financial writes are OFF.
This exercises the real Frappe permission engine, ERPNext Payment Entry validation and MariaDB, in-process. It does
not exercise HTTP sessions or a browser.
"""

import json
import os
import time
import traceback

import frappe

from saarthierp_payment_management import api, config, saas_api
from saarthierp_payment_management.workflow import engine
from saarthierp_payment_management.constants import (
	AUDIT_DOCTYPE,
	ROLE_APPROVER,
	ROLE_CREATOR,
	ROLE_PLATFORM_SUPER_ADMIN,
	ROLE_VERIFIER,
	STATE_DOCTYPE,
)
from saarthierp_payment_management.workflow import states as S


class Check:
	def __init__(self):
		self.results = []

	def __call__(self, name, cond, detail=""):
		self.results.append({"check": name, "ok": bool(cond), "detail": "" if cond else str(detail)[:400]})
		return bool(cond)


def _key(n):
	return f"saarthierp-it-{n:04d}-" + frappe.generate_hash(length=16)


def _user(tag, roles, companies):
	email = f"sepm-it-{tag}-{frappe.generate_hash(length=6)}@example.invalid"
	# A standard desk role on the record keeps the user a System User (Frappe derives user_type from desk roles).
	doc = frappe.get_doc({"doctype": "User", "email": email, "first_name": f"IT {tag}", "send_welcome_email": 0,
		"user_type": "System User", "enabled": 1, "roles": [{"role": "Accounts User"}]})
	doc.flags.no_welcome_mail = True
	doc.insert(ignore_permissions=True)
	for role in [r for r in roles if r != "Accounts User"]:
		# raw child rows: the role-authority hook (Super Admin only) is not what is under test here
		frappe.get_doc({"doctype": "Has Role", "parent": email, "parenttype": "User", "parentfield": "roles",
			"role": role}).db_insert()
	for company in companies:
		frappe.get_doc({"doctype": "User Permission", "user": email, "allow": "Company", "for_value": company,
			"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	frappe.clear_cache(user=email)
	return email


def _fill_mandatory(doc):
	"""Site customisations may add mandatory fields (e.g. an MSME classification on Supplier): give each a valid
	value (first Select option, first linked record, a placeholder for text, 0 for numbers)."""
	for df in doc.meta.fields:
		if not df.reqd or doc.get(df.fieldname) not in (None, "") or df.fieldtype in ("Table", "Table MultiSelect"):
			continue
		if df.fieldtype == "Select":
			options = [o for o in (df.options or "").split("\n") if o.strip()]
			value = options[0] if options else None
		elif df.fieldtype == "Link":
			value = (frappe.get_all(df.options, pluck="name", limit=1) or [None])[0]
		elif df.fieldtype in ("Int", "Float", "Currency", "Check", "Percent"):
			value = 0
		elif df.fieldtype in ("Date", "Datetime"):
			value = frappe.utils.today()
		else:
			value = "IT"
		doc.set(df.fieldname, value)
	return doc


def _as(user, fn, *a, **k):
	"""One application request by `user`. In production each request is its own transaction and a refused action
	rolls it back completely. Here every step shares ONE outer transaction (rolled back at the end), so each step runs
	behind a savepoint and the engine's full rollback is scoped to that savepoint: same effect for the step, and the
	fixtures of earlier steps survive. Commits are blocked for the whole run (see run)."""
	frappe.db.savepoint("sepm_it_step")
	real_rollback = frappe.db.rollback

	def scoped_rollback(save_point=None, chain=False):
		return real_rollback(save_point=save_point or "sepm_it_step")

	frappe.db.rollback = scoped_rollback
	frappe.set_user(user)
	frappe.local.response = frappe._dict()
	try:
		return fn(*a, **k)
	finally:
		frappe.db.rollback = real_rollback
		frappe.set_user("Administrator")


def run():
	site = frappe.local.site
	if os.environ.get("SAARTHIERP_IT_SITE_OK") != site:
		print(json.dumps({"refused": f"set SAARTHIERP_IT_SITE_OK={site} to run on this site"}))
		return
	if config.financial_writes_enabled(frappe.conf):
		print(json.dumps({"refused": "financial writes are ON; this harness runs only with them OFF"}))
		return
	check = Check()
	users = []
	error = None
	frappe.db.rollback()
	real_commit = frappe.db.commit

	def no_commit(*a, **k):
		raise AssertionError("commit attempted during the rolled-back integration run")

	frappe.db.commit = no_commit
	try:
		_scenario(check, users)
	except Exception:
		error = traceback.format_exc()[-3000:]
	finally:
		frappe.db.commit = real_commit
		frappe.set_user("Administrator")
		frappe.db.after_commit.reset()
		frappe.db.before_commit.reset()
		frappe.db.rollback()
		for u in users:
			frappe.clear_cache(user=u)
	leftovers = sum(frappe.db.count("User", {"name": u}) for u in users)
	check("rollback: no temporary user remains", leftovers == 0, leftovers)
	check("rollback: no temporary supplier remains",
		not frappe.db.exists("Supplier", {"supplier_name": ["like", "SaarthiERP IT Supplier%"]}))
	passed = sum(1 for r in check.results if r["ok"])
	print(json.dumps({"site": site, "passed": passed, "failed": len(check.results) - passed, "error": error,
		"results": check.results}, indent=1, default=str))


def _scenario(check, users):
	companies = [c.name for c in frappe.get_all("Company", fields=["name"], order_by="name asc")]
	check("site has at least two companies (isolation test)", len(companies) >= 2, companies)
	home, other = companies[0], companies[1]
	mop = next(m for m in ("Bank", "RTGS", "Cheque", "Cash") if frappe.db.get_value("Mode of Payment Account",
		{"parent": m, "company": home}, "default_account"))
	group = frappe.get_all("Supplier Group", filters={"is_group": 0}, pluck="name", limit=1)[0]
	supplier = _fill_mandatory(frappe.get_doc({"doctype": "Supplier", "supplier_name": "SaarthiERP IT Supplier " +
		frappe.generate_hash(length=5), "supplier_group": group, "supplier_type": "Company"})).insert(ignore_permissions=True).name
	if frappe.db.get_value("Supplier", supplier, "disabled"):
		frappe.db.set_value("Supplier", supplier, "disabled", 0, update_modified=False)

	acct = ["Accounts User"]
	creator = _user("creator", [ROLE_CREATOR, *acct], [home])
	verifier = _user("verifier", [ROLE_VERIFIER, *acct], [home])
	dual = _user("dual", [ROLE_VERIFIER, ROLE_APPROVER, *acct], [home])
	approver = _user("approver", [ROLE_APPROVER, *acct], [home])
	foreign = _user("foreign", [ROLE_VERIFIER, ROLE_APPROVER, *acct], [other])
	norole = _user("norole", [*acct], [home])
	admin = _user("superadmin", [ROLE_PLATFORM_SUPER_ADMIN, *acct], [])
	users += [creator, verifier, dual, approver, foreign, norole, admin]

	# ---- sessions and navigation
	s = _as(creator, saas_api.get_app_session)
	check("creator session ok, own company only", s.get("ok") and s["companies"] == [home], s)
	check("creator nav has New payment, no approval centre", {"new", "payments"} <= {n["id"] for n in s["nav"]}
		and "approval" not in {n["id"] for n in s["nav"]}, s.get("nav"))
	check("financial writes reported OFF", s.get("financial_writes_enabled") is False, s)
	for u in (norole, "Guest"):
		r = _as(u, saas_api.get_app_session)
		check(f"no application access: {u.split('@')[0]}", r.get("ok") is False and r["error"]["code"] == "ACCESS_DENIED", r)
	adm = _as("Administrator", saas_api.get_app_session)
	check("administrator has full session, companies and all nav views",
		adm.get("ok") and {"overview", "new", "verification", "approval", "roles", "settings"} <= {n["id"] for n in adm["nav"]}
		and home in (adm.get("companies") or []), adm)
	check("administrator can read roles overview and settings",
		_as("Administrator", saas_api.get_roles_overview).get("ok") and _as("Administrator", saas_api.get_settings).get("ok"))
	sa = _as(admin, saas_api.get_app_session)
	check("super admin: administration only", sa.get("ok") and {n["id"] for n in sa["nav"]} == {"roles", "settings"}, sa.get("nav"))
	check("super admin cannot read payments", _as(admin, saas_api.list_payments).get("ok") is False)
	check("temporary users are System Users", all(frappe.db.get_value("User", u, "user_type") == "System User" for u in users), users)
	check("settings readable by super admin", _as(admin, saas_api.get_settings).get("ok"))

	# ---- draft creation (real ERPNext validation, real permissions)
	bad = _as(creator, saas_api.create_payment, data=json.dumps({"company": other, "kind": "advance", "supplier": supplier,
		"mode_of_payment": mop, "posting_date": frappe.utils.today(), "paid_amount": "100"}))
	check("create refused for a company the creator does not have", bad.get("ok") is False and bad["error"]["code"] == "INVALID_INPUT", bad)
	check("verifier cannot create payments", _as(verifier, saas_api.create_payment, data="{}").get("ok") is False)
	ctx0 = _as(creator, saas_api.get_creation_context)
	extra = {}
	for spec in ctx0.get("extra_fields") or []:  # site-specific mandatory fields, filled like the form would
		ft = spec["fieldtype"]
		extra[spec["fieldname"]] = (spec["options"][0] if ft == "Select" else (spec.get("choices") or ["IT"])[0] if ft == "Link"
			else frappe.utils.today() if ft == "Date" else 0 if ft in ("Int", "Check") else "1" if ft in ("Float", "Currency") else "IT")
	check("site-specific mandatory fields are reported to the form", ctx0.get("unsupported_fields") == [], ctx0.get("unsupported_fields"))
	base = {"company": home, "kind": "advance", "supplier": supplier, "mode_of_payment": mop, "posting_date": frappe.utils.today(),
		"paid_amount": "1234.50", "reference_no": "IT-UTR-1", "reference_date": frappe.utils.today(), "remarks": "SaarthiERP integration check"}
	bad = _as(creator, saas_api.create_payment, data=json.dumps({**base, "kind": "invoice", "extra": extra,
		"allocations": [{"invoice": "PINV-DOES-NOT-EXIST", "allocated_amount": "50"}]}))
	check("create refused for an unknown invoice", bad.get("ok") is False and "invoice" in json.dumps(bad).lower(), bad)
	if extra:
		miss = _as(creator, saas_api.create_payment, data=json.dumps(base))
		check("missing organisation fields: clear, labelled error", miss.get("ok") is False and "Required fields are missing" in miss["error"]["what"], miss)
	forged = _as(creator, saas_api.create_payment, data=json.dumps({**base, "extra": {**extra, "docstatus": 1}}))
	check("fields outside the form are refused (no docstatus or other injection)", forged.get("ok") is False, forged)
	if frappe.db.get_value("Account", frappe.db.get_value("Mode of Payment Account", {"parent": mop, "company": home}, "default_account"), "account_type") == "Bank":
		noref = _as(creator, saas_api.create_payment, data=json.dumps({**base, "reference_no": None, "extra": extra}))
		check("bank payment without reference: clear error before ERPNext", noref.get("ok") is False and "reference" in noref["error"]["what"].lower(), noref)
	made = _as(creator, saas_api.create_payment, data=json.dumps({**base, "extra": extra}))
	if not check("draft Payment Entry created through the application API", made.get("ok"), made):
		return
	pe = made["payment_entry"]
	doc = frappe.get_doc("Payment Entry", pe)
	check("draft is a real outgoing supplier Payment Entry, not submitted",
		(doc.docstatus, doc.payment_type, doc.party_type, doc.party, float(doc.paid_amount), doc.owner) ==
		(0, "Pay", "Supplier", supplier, 1234.5, creator), doc.as_dict())
	check("draft is an advance (fully unallocated)", float(doc.unallocated_amount or 0) == 1234.5, doc.unallocated_amount)

	ws = _as(creator, saas_api.get_payment_workspace, payment_entry=pe)
	check("creator workspace: submit allowed", ws.get("ok") and S.SUBMIT_FOR_VERIFICATION in ws["workflow"]["allowed_actions"], ws.get("workflow"))
	vd = _as(verifier, saas_api.get_payment_workspace, payment_entry=pe)
	check("verifier may view a same-company draft (rc.5 engine rule) but has no action on it",
		not vd.get("ok") or vd["workflow"]["allowed_actions"] == [], vd.get("workflow"))

	# ---- workflow through the real action API
	r = _as(creator, api.submit_for_verification, pe, 0, _key(1))
	check("creator submits for verification", r.get("ok"), r)
	n = 1

	def act(user, fn, version, key=None, **kw):
		nonlocal n
		n += 1
		return _as(user, fn, pe, version, idempotency_key=key or _key(n), **kw)

	def ver():
		return frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": pe}, pluck="version")[0]
	q = _as(verifier, saas_api.list_payments, view="verification")
	check("payment in the verifier's queue", q.get("ok") and pe in [i["payment_entry"] for i in q["items"]], q)
	check("verifier cannot open the approval queue", _as(verifier, saas_api.list_payments, view="approval").get("ok") is False)
	check("foreign-company user does not see it in lists", pe not in [i["payment_entry"] for i in
		(_as(foreign, saas_api.list_payments).get("items") or [])])
	fw = _as(foreign, saas_api.get_payment_workspace, payment_entry=pe)
	check("foreign-company user gets a uniform not-found", fw.get("ok") is False and fw["error"]["code"] in ("NOT_FOUND", "ACCESS_DENIED"), fw)
	check("foreign-company user cannot act", act(foreign, api.verify, ver()).get("ok") is False)
	check("creator cannot verify own payment (no verifier role)", act(creator, api.verify, ver()).get("ok") is False)

	k = _key(900)
	v = ver()
	r = act(dual, api.verify, v, key=k, comment="Checked against invoice and bank details")
	check("dual-role user verifies", r.get("ok"), r)
	replay = act(dual, api.verify, v, key=k, comment="Checked against invoice and bank details")
	check("same request replayed, not repeated", replay.get("ok") and replay.get("replayed"), replay)
	stale = act(verifier, api.verify, v)
	check("stale second verification refused", stale.get("ok") is False, stale)
	check("verifier who verified cannot approve (separation of duties)", act(dual, api.approve, ver()).get("ok") is False)
	check("approver queue contains the payment", pe in [i["payment_entry"] for i in
		(_as(approver, saas_api.list_payments, view="approval").get("items") or [])])
	r = act(approver, api.approve, ver(), comment="Approved")
	check("approver approves", r.get("ok"), r)
	st = frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": pe}, fields=["stage", "approval_status", "submission_status"])[0]
	check("approved, not posted (financial writes OFF)", st.stage == S.APPROVED and frappe.db.get_value("Payment Entry", pe, "docstatus") == 0, st)
	check("second approval refused", act(approver, api.approve, ver()).get("ok") is False)
	events = [e.event_type for e in frappe.get_all(AUDIT_DOCTYPE, filters={"payment_entry": pe}, fields=["event_type"], order_by="event_time asc, creation asc")]
	check("approval and posting are distinct audit events", S.APPROVE in events and "submission_blocked" in events, events)
	check("each action recorded once", events.count(S.VERIFY) == 1 and events.count(S.APPROVE) == 1, events)

	# ---- application read API on real data
	o = _as(approver, saas_api.get_overview)
	check("overview counts the approved payment", o.get("ok") and o["metrics"]["stage_counts"].get(S.APPROVED, 0) >= 1, o.get("metrics"))
	check("overview amount in INR", any(t["currency"] == "INR" and t["amount"] >= 1234.5 for t in o["metrics"]["totals"]), o["metrics"]["totals"])
	of = _as(foreign, saas_api.get_overview)
	check("foreign-company overview excludes it", pe not in [r["payment_entry"] for r in of.get("recent", [])], of.get("recent"))
	lst = _as(approver, saas_api.list_payments, view="approved", filters=json.dumps({"search": "IT-UTR-1"}))
	check("search by bank reference finds it", pe in [i["payment_entry"] for i in lst.get("items", [])], lst)
	lst = _as(approver, saas_api.list_payments, filters=json.dumps({"company": other}))
	check("filtering by another company returns nothing", lst.get("ok") and pe not in [i["payment_entry"] for i in lst["items"]], lst)
	lst = _as(approver, saas_api.list_payments, filters=json.dumps({"min_amount": "2000"}))
	check("amount filter excludes it", pe not in [i["payment_entry"] for i in lst.get("items", [])])
	ws = _as(approver, saas_api.get_payment_workspace, payment_entry=pe)
	check("approver workspace: full detail; only the posting retry remains (disabled in the UI while writes are OFF)",
		ws.get("ok") and set(ws["workflow"]["allowed_actions"]) <= {S.RETRY_SUBMISSION} and ws["payment"]["reference_no"] == "IT-UTR-1"
		and ws["financial_writes_enabled"] is False, ws.get("workflow"))
	retry = act(approver, api.retry_submission, ver())
	check("retry with financial writes OFF does not post", frappe.db.get_value("Payment Entry", pe, "docstatus") == 0, retry)
	check("workspace names the verifier and approver", ws["workflow"].get("verifier") == dual and ws["workflow"].get("approver") == approver)
	feed = _as(approver, saas_api.get_audit_feed, payment_entry=pe)
	check("audit centre returns the trail", feed.get("ok") and {e["event_type"] for e in feed["events"]} >= {S.SUBMIT_FOR_VERIFICATION, S.VERIFY, S.APPROVE}, feed)
	check("foreign-company audit feed is empty", (_as(foreign, saas_api.get_audit_feed, payment_entry=pe).get("events") or []) == [])
	sup = _as(approver, saas_api.get_supplier, supplier=supplier)
	check("supplier profile lists the payment", sup.get("ok") and pe in [p["payment_entry"] for p in sup["payments"]], sup)
	sl = _as(approver, saas_api.list_suppliers, search="SaarthiERP IT Supplier")
	check("supplier list includes the supplier", supplier in [i["supplier"] for i in sl.get("items", [])], sl)
	oi = _as(creator, saas_api.get_supplier_open_items, supplier=supplier, company=home)
	check("open items for a new supplier are empty", oi.get("ok") and oi["invoices"] == [] and oi["advances"] == [], oi)
	ctx = _as(creator, saas_api.get_creation_context)
	check("creation context: only the creator's company", ctx.get("ok") and [c["name"] for c in ctx["companies"]] == [home], ctx)

	# ---- notifications: queued after commit only; a queue failure is contained and logged (never run for real)
	# Only SaarthiERP's own notification callbacks are invoked (with the queue mocked to fail). Every other pending
	# callback (e.g. from creating the temporary users) is discarded unrun, so nothing reaches the real queue.
	pending = [fn for fn in frappe.db.after_commit._functions if "FrappeStore.notify" in getattr(fn, "__qualname__", "")]
	check("notifications are queued as after-commit callbacks (none sent yet)", len(pending) >= 1, len(pending))
	logged = []
	real_enqueue, real_logger = frappe.enqueue, frappe.logger

	class _Log:
		def error(self, msg, *a, **k):
			logged.append(msg)

	def down(*a, **k):
		raise ConnectionError("simulated Redis outage")

	frappe.enqueue = down
	frappe.logger = lambda *a, **k: _Log()
	try:
		raised = None
		for fn in pending:
			try:
				fn()
			except Exception as exc:
				raised = exc
	finally:
		frappe.enqueue, frappe.logger = real_enqueue, real_logger
		frappe.db.after_commit.reset()
	check("queue outage: no exception escapes the after-commit callbacks", raised is None, raised)
	check("queue outage: structured log entries written", logged and all(json.loads(m)["event"] == "notification_enqueue_failed" for m in logged), logged)
	check("financial writes still OFF", not config.financial_writes_enabled(frappe.conf))

	# ---- 0.2.0-rc.3: complete history, server-side paging beyond 2,000 records (synthetic rows, rolled back)
	N = 2150
	party_name = frappe.db.get_value("Supplier", supplier, "supplier_name")
	base_dt = frappe.utils.now_datetime()
	for i in range(N):
		pen = f"SEPM-IT-PG-{i:05d}"
		frappe.get_doc({"doctype": "Payment Entry", "name": pen, "company": home, "payment_type": "Pay", "party_type": "Supplier",
			"party": supplier, "party_name": party_name, "paid_amount": 100 + i, "received_amount": 100 + i,
			"paid_from_account_currency": "INR", "paid_to_account_currency": "INR", "posting_date": frappe.utils.add_days(frappe.utils.today(), -(i % 400)),
			"docstatus": 0, "owner": creator, "mode_of_payment": mop, "reference_no": f"PG-{i:05d}"}).db_insert()
		frappe.get_doc({"doctype": STATE_DOCTYPE, "name": pen, "payment_entry": pen, "company": home,
			"stage": S.PENDING_APPROVAL if i % 3 == 0 else S.SUBMITTED if i % 3 == 1 else S.REJECTED, "version": 1, "cycle": 1,
			"creator": creator, "submitted_by": creator, "last_submitted_on": frappe.utils.add_to_date(base_dt, minutes=-i),
			"stage_entered_on": frappe.utils.add_to_date(base_dt, minutes=-i)}).db_insert()
	t = time.perf_counter()
	r = _as(approver, saas_api.list_payments, view="all", limit=20)
	t_list = (time.perf_counter() - t) * 1000
	check("rc.3 paging: total matches include every synthetic record (> 2,000)", r.get("ok") and r["matching"] >= N, r.get("matching"))
	last = _as(approver, saas_api.list_payments, view="all", start=N - 5, limit=20)
	check("rc.3 paging: deep page beyond 2,000 is reachable", last.get("ok") and len(last["items"]) >= 5, (last.get("matching"), len(last.get("items", []))))
	oldest = _as(approver, saas_api.list_payments, view="all", filters=json.dumps({"search": f"PG-{N - 1:05d}"}))
	check("rc.3 paging: the oldest record is found by search", [i["payment_entry"] for i in oldest.get("items", [])] == [f"SEPM-IT-PG-{N - 1:05d}"], oldest.get("items"))
	first_two = [i["payment_entry"] for i in r["items"][:2]]
	check("rc.3 paging: newest submission first", first_two[0] in (pe, "SEPM-IT-PG-00000") or r["items"][0]["last_submitted_on"] >= r["items"][1]["last_submitted_on"], first_two)
	pages = []
	for st in (0, 20, 40):
		pages += [i["payment_entry"] for i in _as(approver, saas_api.list_payments, view="all", start=st, limit=20)["items"]]
	check("rc.3 paging: consecutive pages do not overlap", len(pages) == len(set(pages)) == 60, len(set(pages)))
	appr = _as(approver, saas_api.list_payments, view="approval", limit=5)
	check("rc.3 paging: stage queue counts all matching records", appr["matching"] >= len(range(0, N, 3)), appr.get("matching"))
	fl = _as(approver, saas_api.list_payments, view="all", filters=json.dumps({"min_amount": "2200", "max_amount": "2249.99"}), limit=50)
	check("rc.3 paging: amount filter applies across all pages (exactly 50 synthetic rows)", fl["matching"] == 50, fl.get("matching"))
	srt = _as(approver, saas_api.list_payments, view="all", sort_by="amount", sort_order="desc", limit=3)
	check("rc.3 paging: sort by amount across the whole history", srt["items"][0]["payment"]["paid_amount"] >= 100 + N - 1, [i["payment"]["paid_amount"] for i in srt["items"]])
	rj = _as(approver, saas_api.list_payments, view="rejected", limit=1)
	check("rc.3 paging: rejected payments complete", rj["matching"] >= len(range(2, N, 3)), rj.get("matching"))
	t = time.perf_counter()
	ov = _as(approver, saas_api.get_overview)
	t_over = (time.perf_counter() - t) * 1000
	check("rc.3 overview: counts the complete history", ov.get("ok") and ov["metrics"]["count"] >= N, ov.get("metrics", {}).get("count"))
	check("rc.3 overview: rejected excluded from totals", ov["metrics"]["stage_counts"].get(S.REJECTED, 0) >= len(range(2, N, 3)))
	fo = _as(foreign, saas_api.list_payments, view="all", filters=json.dumps({"search": "PG-0"}))
	check("rc.3 paging: other-company user sees none of them", fo.get("ok") and fo["matching"] == 0, fo.get("matching"))
	cr = _as(creator, saas_api.list_payments, view="all", limit=1)
	check("rc.3 paging: Creator-only user sees own records (complete)", cr.get("ok") and cr["matching"] >= N, cr.get("matching"))
	sp = _as(approver, saas_api.get_supplier, supplier=supplier)
	check("rc.3 supplier profile: counts the complete history and pages payments", sp.get("ok") and sp["summary"]["payments"] >= N and sp["has_more_payments"], sp.get("summary"))
	t = time.perf_counter()
	sl = _as(approver, saas_api.list_suppliers)
	t_sup = (time.perf_counter() - t) * 1000
	check("rc.3 supplier list aggregates the complete history", any(i["supplier"] == supplier and i["payments"] >= N for i in sl.get("items", [])))
	check("rc.3 timings with >2,000 records (ms): list / overview / suppliers", True)
	check.results[-1]["detail"] = f"list={t_list:.0f} overview={t_over:.0f} suppliers={t_sup:.0f}"
	print(json.dumps({"timings_ms": {"list_payments": round(t_list), "get_overview": round(t_over), "list_suppliers": round(t_sup), "records": N}}))
	from saarthierp_payment_management import saas_query

	frappe.set_user(approver)
	try:
		q, ST, _PE = saas_query.scope(approver, {})
		F = saas_query._qb()
		for label, qq in (("page", q.select(ST.name).orderby(ST.last_submitted_on, order=F.Order.desc).limit(20)),
				("stage_groups", q.select(ST.stage, F.Count(ST.name)).groupby(ST.stage))):
			plan = [(r.get("table"), r.get("type"), r.get("key"), r.get("rows")) for r in frappe.db.sql("explain " + qq.get_sql(), as_dict=True)]
			print(json.dumps({"explain": label, "plan": plan}, default=str))
	finally:
		frappe.set_user("Administrator")

	# ---- 0.2.0-rc.4 D-1: submission boundary (every attempt below is refused before any ledger write; all rolled back)
	from saarthierp_payment_management import submission_guard

	def ledger_counts():
		return (frappe.db.count("GL Entry"), frappe.db.count("Payment Ledger Entry"))

	before_ledgers = ledger_counts()

	def make_draft(tag, mode=mop, ref=True):
		payload = {**base, "extra": extra, "mode_of_payment": mode, "remarks": f"rc4 {tag}", "paid_amount": "77"}
		if not ref:
			payload.update(reference_no=None, reference_date=None)
		r = _as(creator, saas_api.create_payment, data=json.dumps(payload))
		return r.get("payment_entry"), r

	def submit_attempt(user, fn):
		try:
			_as(user, fn)
			return "SUBMITTED"
		except frappe.ValidationError as exc:
			return "refused: " + str(exc)[:80]
		except Exception as exc:
			return "error: " + type(exc).__name__

	d1, _r = make_draft("direct")
	check("rc4 D-1: draft for direct-submission tests created", bool(d1), _r)
	desk_doc = frappe.get_doc("Payment Entry", d1).as_dict()
	from frappe.desk.form.save import savedocs

	r = submit_attempt(creator, lambda: savedocs(json.dumps(desk_doc, default=str), "Submit"))
	check("rc4 D-1 #1: Desk submit (savedocs) of an unapproved supplier payment refused", r.startswith("refused") and "cannot be submitted directly" in r, r)
	from frappe import client as frappe_client

	r = submit_attempt(creator, lambda: frappe_client.submit(frappe.get_doc("Payment Entry", d1).as_dict()))
	check("rc4 D-1 #2: REST submit (frappe.client.submit) refused", r.startswith("refused"), r)
	r = submit_attempt(creator, lambda: frappe.enqueue("frappe.client.submit", doc=frappe.get_doc("Payment Entry", d1).as_dict(), now=True))
	check("rc4 D-1 #3: background-job submission (executed synchronously in-process) refused", r.startswith("refused"), r)
	r = submit_attempt(admin, lambda: frappe.get_doc("Payment Entry", d1).submit())
	check("rc4 D-1: server-side doc.submit() by any user refused", r.startswith("refused") or r.startswith("error: PermissionError"), r)
	check("rc4 D-1: the refused draft is still a draft", frappe.db.get_value("Payment Entry", d1, "docstatus") == 0)

	def gate(name):
		ok, code, _st = submission_guard.assess(frappe.get_doc("Payment Entry", name), engine_context=True, writes_enabled=True)
		return ok, code

	check("rc4 D-1 #4: the approved payment passes the gate in SaarthiERP's posting context (evaluated, NOT submitted)", gate(pe) == (True, "approved"), gate(pe))
	check("rc4 D-1: the same approved payment is refused outside SaarthiERP", submission_guard.assess(frappe.get_doc("Payment Entry", pe))[:2] in ((False, "not_through_saarthierp"),), submission_guard.assess(frappe.get_doc("Payment Entry", pe))[:2])
	check("rc4 D-1 #5: missing workflow record refused", gate(d1) == (False, "no_workflow"), gate(d1))
	seq = [100]

	def flow(name, steps):
		for user, fn, kw in steps:
			seq[0] += 1
			v = frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": name}, pluck="version")
			res = _as(user, fn, name, v[0] if v else 0, idempotency_key=_key(seq[0]), **kw)
			if not res.get("ok"):
				return res
		return {"ok": True}

	d_rej, _ = make_draft("rejected")
	flow(d_rej, [(creator, api.submit_for_verification, {}), (verifier, api.verify, {}), (approver, api.reject, {"reason": "rc4 test reject"})])
	check("rc4 D-1 #6: rejected payment refused", gate(d_rej) == (False, "not_approved"), gate(d_rej))
	d_ret, _ = make_draft("returned")
	flow(d_ret, [(creator, api.submit_for_verification, {}), (verifier, api.return_to_creator, {"reason": "rc4 test return"})])
	check("rc4 D-1 #7: returned-for-correction payment refused", gate(d_ret) == (False, "not_approved"), gate(d_ret))
	d_rev, _ = make_draft("revoked")
	flow(d_rev, [(creator, api.submit_for_verification, {}), (verifier, api.verify, {}), (approver, api.approve, {})])
	check("rc4 D-1: freshly approved payment passes the gate (evaluated only)", gate(d_rev) == (True, "approved"), gate(d_rev))

	def edit_remarks(name):
		doc = frappe.get_doc("Payment Entry", name)
		doc.remarks = "rc4 edited after approval"
		doc.custom_remarks = 1
		doc.save()
		return True

	_as(creator, edit_remarks, d_rev)
	st = frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": d_rev}, fields=["stage", "approval_status"])[0]
	check("rc4 D-1 #8: an edit after approval revokes it (review restarted)", st["stage"] == S.PENDING_VERIFICATION, st)
	check("rc4 D-1 #8: revoked approval refused at the gate", gate(d_rev) == (False, "not_approved"), gate(d_rev))
	flow(d_rev, [(creator, api.submit_for_verification, {})] if st["stage"] != S.PENDING_VERIFICATION else [])
	flow(d_rev, [(verifier, api.verify, {}), (approver, api.approve, {})])
	check("rc4 D-1 #12: after a new review cycle the new approval is valid (old approval not reused)", gate(d_rev) == (True, "approved"), gate(d_rev))
	frappe.db.set_value("Payment Entry", d_rev, "paid_amount", 78, update_modified=False)  # tamper below the hooks
	check("rc4 D-1 #9: payment modified after approval (bypassing the edit hooks) refused", gate(d_rev) == (False, "changed_since_approval"), gate(d_rev))
	frappe.db.set_value("Payment Entry", d_rev, "paid_amount", 77, update_modified=False)
	frappe.db.set_value(STATE_DOCTYPE, frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": d_rev}, pluck="name")[0], "company", other, update_modified=False)
	check("rc4 D-1 #11: wrong-company workflow association refused", gate(d_rev) == (False, "company_mismatch"), gate(d_rev))
	st_pe = frappe.get_all(STATE_DOCTYPE, filters={"payment_entry": pe}, fields=list(engine.STATE_FIELDS))[0]
	other_doc = frappe.get_doc("Payment Entry", d_rej)
	ok10 = submission_guard.evaluate({"name": other_doc.name, "payment_type": "Pay", "party_type": "Supplier", "company": other_doc.company},
		st_pe, [{"event_type": S.APPROVE, "actor": st_pe["approver"], "cycle": st_pe["cycle"]}], True, True, st_pe["snapshot_hash"])
	check("rc4 D-1 #10: an approval belonging to another Payment Entry is rejected", ok10 == (False, "workflow_mismatch"), ok10)
	r1 = submit_attempt(creator, lambda: frappe_client.submit(frappe.get_doc("Payment Entry", pe).as_dict()))
	r2 = submit_attempt(approver, lambda: frappe_client.submit(frappe.get_doc("Payment Entry", pe).as_dict()))
	check("rc4 D-1 #12: repeated direct submissions of an APPROVED payment are all refused", r1.startswith("refused") and r2.startswith("refused"), (r1, r2))
	for label, pt, party in (("#13 supplier refund", "Receive", "Supplier"), ("#14 customer receipt", "Receive", "Customer"),
			("#15 internal transfer", "Internal Transfer", None), ("#16 employee payment", "Pay", "Employee")):
		d = frappe.new_doc("Payment Entry")
		d.update({"payment_type": pt, "party_type": party, "company": home, "name": f"rc4-unsaved-{label}"})
		try:
			res = submission_guard.payment_entry_before_submit(d)
			check(f"rc4 D-1 {label}: not affected by the guard", res is None)
		except Exception as exc:
			check(f"rc4 D-1 {label}: not affected by the guard", False, exc)
	check("rc4 D-1: no ledger entry was created by any attempt", ledger_counts() == before_ledgers, (before_ledgers, ledger_counts()))
	check("rc4 D-1 #17: cancellation is not hooked by the guard",
		"before_cancel" not in (frappe.get_hooks("doc_events").get("Payment Entry") or {})
		or not any("submission_guard" in f for f in frappe.get_hooks("doc_events")["Payment Entry"].get("before_cancel", [])))

	# ---- 0.2.0-rc.4 D-2: reference requirement follows the paying account type
	ctx2 = _as(creator, saas_api.get_creation_context)
	req = {m["name"]: (m.get("reference_required") or {}).get(home) for m in ctx2.get("modes_of_payment", [])}
	bank_modes = [m for m in ("Bank", "RTGS", "Cheque") if m in req]
	check("rc4 D-2 #1-3: bank-account modes (incl. 'Bank'/'RTGS' typed Cash) require a reference", bank_modes and all(req[m] for m in bank_modes), req)
	cash_ok = req.get("Cash") is False
	check("rc4 D-2 #4: Cash mode does not require a reference", cash_ok or "Cash" not in req, req)
	for mode in bank_modes:
		e1 = _as(creator, saas_api.create_payment, data=json.dumps({**base, "extra": extra, "mode_of_payment": mode, "reference_no": None}))
		e2 = _as(creator, saas_api.create_payment, data=json.dumps({**base, "extra": extra, "mode_of_payment": mode, "reference_date": None}))
		check(f"rc4 D-2 #5/#6/#9: API refuses missing reference number / date for {mode}",
			e1.get("ok") is False and "reference" in e1["error"]["what"].lower() and e2.get("ok") is False and "reference" in e2["error"]["what"].lower(), (e1, e2))
		ok7 = _as(creator, saas_api.create_payment, data=json.dumps({**base, "extra": extra, "mode_of_payment": mode}))
		check(f"rc4 D-2 #7: valid reference accepted for {mode}", ok7.get("ok"), ok7)
	if cash_ok:
		okc = _as(creator, saas_api.create_payment, data=json.dumps({**base, "extra": extra, "mode_of_payment": "Cash", "reference_no": None, "reference_date": None}))
		check("rc4 D-2 #10: cash payment without reference still accepted", okc.get("ok"), okc)
	check("rc4: still no ledger entry", ledger_counts() == before_ledgers)

	# ---- role management through the real role-authority hooks (0.2.0-rc.2)
	admins = frappe.get_all("Has Role", filters={"role": ROLE_PLATFORM_SUPER_ADMIN, "parenttype": "User"}, pluck="parent")
	real_admin = next((a for a in admins if a not in users and frappe.db.get_value("User", a, "enabled")), None)
	if check("an active Platform Super Admin exists on the site", real_admin, admins):
		def grant(target, role):
			doc = frappe.get_doc("User", target)
			doc.add_roles(role)
			return True

		def revoke(target, role):
			doc = frappe.get_doc("User", target)
			doc.remove_roles(role)
			return True

		def attempt(user, fn, *a):
			try:
				return _as(user, fn, *a)
			except Exception as exc:
				return type(exc).__name__

		r = attempt(approver, grant, norole, ROLE_VERIFIER)
		check("a non-admin cannot grant SaarthiERP roles", r is not True, r)
		r = attempt(real_admin, grant, norole, ROLE_VERIFIER)
		frappe.clear_cache(user=norole)
		check("the Platform Super Admin can grant a SaarthiERP role", r is True and ROLE_VERIFIER in frappe.get_roles(norole), r)
		s2 = _as(norole, saas_api.get_app_session)
		check("granted role takes effect immediately (application access)", s2.get("ok") and "verification" in {n["id"] for n in s2["nav"]}, s2)
		r = attempt(real_admin, revoke, norole, ROLE_VERIFIER)
		frappe.clear_cache(user=norole)
		check("the Platform Super Admin can revoke it", r is True and ROLE_VERIFIER not in frappe.get_roles(norole), r)
		check("revocation takes effect immediately (server refuses)", _as(norole, saas_api.get_app_session).get("ok") is False)
