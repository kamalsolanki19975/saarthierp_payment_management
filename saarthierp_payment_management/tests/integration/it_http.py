"""IT-35 ... IT-40 over REAL HTTP against the isolated bench's own web server (gunicorn / `bench serve`).

PREPARED, NOT RUN. Uses the same endpoints, session cookie and X-Frappe-CSRF-Token header as Desk
(form.js savetrash -> get_linked_docs_to_delete -> model.js frappe.client.delete; bulk_operations.js delete_items;
form.js delete_all_linked_docs), and token auth for REST v1 (api/v1.py:151) and REST v2 (api/v2.py:323).
It is not a browser test: no JavaScript is executed; the HTTP requests are what Desk sends.

Run with the ISOLATED bench's Python, from the isolated bench directory:
	env/bin/python -m saarthierp_payment_management.tests.integration.it_http \
		--bench <isolated-bench-path> --site saarthierp-it-01 --base-url http://127.0.0.1:<isolated-port> \
		--out <results.json> [--only IT-35,IT-36,...]

Measurements run through `bench --site <site> execute ...it_measure.snapshot_json` (ORM reads on the same site).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from urllib.parse import quote

import requests

from saarthierp_payment_management.tests.integration import it_guard

GENERIC = "controlled payment process"
CSRF_RE = re.compile(r'frappe\.csrf_token\s*=\s*"([^"]+)"')
LEAK_MARKERS = ("SaarthiERP Payment Workflow State", "SaarthiERP Payment Workflow Audit Log", "LinkExistsError",
	"is linked with")
PE = "Payment Entry"


class Ctx:
	def __init__(self, args):
		self.bench, self.site, self.base = args.bench, args.site, args.base_url.rstrip("/")
		it_guard.check_base_url(self.base)
		with open(os.path.join(self.bench, "sites", self.site, "site_config.json")) as fh:
			conf = json.load(fh)
		it_guard.check_site(self.site, conf, self.bench)
		with open(os.path.join(self.bench, "sites", self.site, "private", "saarthierp_it_manifest.json")) as fh:
			self.m = json.load(fh)
		if self.m.get("site") != self.site:
			raise it_guard.IntegrationEnvironmentRefused("manifest belongs to another site")
		self.leak = LEAK_MARKERS + tuple(self.m["state_names"]) + tuple(self.m["audit_names"])
		self.results = []

	# ------------------------------------------------------------ clients
	def desk(self, who):
		"""Session login + CSRF token from /desk (www/desk.html:68), as a browser would hold them."""
		user = "Administrator" if who == "Administrator" else self.m["users"][who]
		s = requests.Session()
		r = s.post(f"{self.base}/api/method/login", data={"usr": user, "pwd": self.m["passwords"][who]}, timeout=60)
		r.raise_for_status()
		token = CSRF_RE.search(s.get(f"{self.base}/desk", timeout=60).text)
		if not token:
			raise RuntimeError("CSRF token not found in /desk")
		s.headers["X-Frappe-CSRF-Token"] = token.group(1)
		return s

	def token(self, who):
		k = self.m["api_keys"][who]
		s = requests.Session()
		s.headers["Authorization"] = f"token {k['api_key']}:{k['api_secret']}"
		return s

	# ------------------------------------------------------------ routes
	def desk_delete(self, s, name):
		"""Desk form delete: dialog listing first, then frappe.client.delete only if the listing allowed it."""
		r1 = s.post(f"{self.base}/api/method/frappe.desk.form.linked_with.get_linked_docs_to_delete",
			data={"doctype": PE, "name": name}, timeout=120)
		if r1.status_code != 200:
			return r1
		return s.post(f"{self.base}/api/method/frappe.client.delete", data={"doctype": PE, "name": name}, timeout=120)

	def v1_delete(self, s, name, doctype=PE):
		return s.delete(f"{self.base}/api/resource/{quote(doctype)}/{quote(name)}", timeout=120)

	def v2_delete(self, s, name, doctype=PE):
		return s.delete(f"{self.base}/api/v2/document/{quote(doctype)}/{quote(name)}", timeout=120)

	def call(self, s, method, **data):
		return s.post(f"{self.base}/api/method/{method}", data=data, timeout=300)

	# ------------------------------------------------------------ measurement (other process, same site)
	def bench_execute(self, fn, kwargs, tag):
		out = subprocess.run(["bench", "--site", self.site, "execute",
			f"saarthierp_payment_management.tests.integration.it_measure.{fn}", "--kwargs", repr(kwargs)],
			cwd=self.bench, capture_output=True, text=True, timeout=300, check=True).stdout
		line = next(x for x in out.splitlines() if x.startswith(tag + " "))
		return json.loads(line[len(tag) + 1:])

	def snap(self, names):
		return self.bench_execute("snapshot_json", {"names": list(names)}, "IT_SNAPSHOT")

	def queued(self):
		return self.bench_execute("queued_job_ids", {}, "IT_QUEUED")

	def messages_since(self, since):
		return self.bench_execute("recent_messages", {"since": since}, "IT_MESSAGES")

	# ------------------------------------------------------------ assertions
	def record(self, it, case, ok, **detail):
		self.results.append({"it": it, "case": case, "outcome": "pass" if ok else "FAIL", **detail})
		print(f"[{'pass' if ok else 'FAIL'}] {it} {case}", flush=True)

	def refused(self, r):
		body = r.text
		return (r.status_code == 417 and GENERIC in body and not any(x in body for x in self.leak)), \
			{"status": r.status_code, "body_excerpt": body[:400] if any(x in body for x in self.leak) else None}


# ================================================================ IT-35
def it35(c):
	"""Protected draft (C) and cancelled (A) PE via Desk / REST v1 / REST v2, as Administrator and Accounts
	Manager: identical generic 417, no names, data unchanged. Unprotected drafts are really deleted (control)."""
	clean = list(c.m["pes"]["U"])
	for who in ("Administrator", "acctmgr"):
		routes = {"desk": (c.desk(who), c.desk_delete), "rest_v1": (c.token(who), c.v1_delete),
			"rest_v2": (c.token(who), c.v2_delete)}
		for route, (session, fn) in routes.items():
			for key in ("C", "A"):
				name = c.m["pes"][key]
				before = c.snap([name])
				ok, detail = c.refused(fn(session, name))
				c.record("IT-35", f"{route} {who} protected {key}", ok and c.snap([name]) == before, **detail)
			name = clean.pop()
			r = fn(session, name)
			gone = c.snap([name])["payment_entry_docstatus"][name] is None
			c.record("IT-35", f"{route} {who} unprotected draft deleted", r.status_code in (200, 202) and gone,
				status=r.status_code)


# ================================================================ IT-36 (route steps 1-6; steps 7-8 in it_inprocess)
def it36(c):
	p = c.m["pes"]
	watch = [p["A"], p["B"], p["C"]]
	for case, (session, fn, name) in {
		"step1 desk Administrator A": (c.desk("Administrator"), c.desk_delete, p["A"]),
		"step2 rest_v1 acctmgr A": (c.token("acctmgr"), c.v1_delete, p["A"]),
		"step3 rest_v2 acctmgr B (audit-only)": (c.token("acctmgr"), c.v2_delete, p["B"]),
	}.items():
		before = c.snap(watch)
		ok, detail = c.refused(fn(session, name))
		c.record("IT-36", case, ok and c.snap(watch) == before, **detail)
	# step 4: bulk delete A, B, C, D2 (synchronous, <= 10): D2 deleted with its ledger rows, A/B/C identical
	before = c.snap(watch)
	ledger_d2 = c.snap([p["D2"]])["payment_ledger"][p["D2"]]["count"]
	r = c.call(c.desk("acctmgr"), "frappe.desk.reportview.delete_items", doctype=PE,
		items=json.dumps([p["A"], p["B"], p["C"], p["D2"]]))
	after_d2 = c.snap([p["D2"]])
	c.record("IT-36", "step4 bulk sync", c.snap(watch) == before and after_d2["payment_entry_docstatus"][p["D2"]]
		is None and after_d2["payment_ledger"][p["D2"]]["count"] == 0 and ledger_d2 > 0
		and not any(x in r.text for x in c.leak), status=r.status_code)
	# step 6: delete-all-linked rooted at A: refusal before any job is queued (workers STOPPED for this step)
	before, q0 = c.snap(watch), c.queued()
	ok, detail = c.refused(c.call(c.desk("acctmgr"), "frappe.desk.form.linked_with.delete_all_linked_docs",
		root_doctype=PE, root_name=p["A"]))
	c.record("IT-36", "step6 delete_all_linked root A", ok and c.queued() == q0 and c.snap(watch) == before, **detail)
	# step 5 (background bulk) is covered by IT-37's 12-document case.


# ================================================================ IT-37 (workers RUNNING for the 12-document case)
def it37(c):
	p = c.m["pes"]
	s = c.desk("acctmgr")
	three = [p["bulk3_protected"], *p["bulk3_clean"]]
	before = c.snap([p["bulk3_protected"]])
	r = c.call(s, "frappe.desk.reportview.delete_items", doctype=PE, items=json.dumps(three))
	after = c.snap(three)
	c.record("IT-37", "bulk 3 synchronous", after["payment_entry_docstatus"][p["bulk3_protected"]] is not None
		and all(after["payment_entry_docstatus"][n] is None for n in p["bulk3_clean"])
		and c.snap([p["bulk3_protected"]]) == before and not any(x in r.text for x in c.leak),
		status=r.status_code, message_names_only_caller_supplied=p["bulk3_protected"] in r.text)
	twelve = [p["bulk12_protected"], *p["bulk12_clean"]]
	since = time.strftime("%Y-%m-%d %H:%M:%S")
	before = c.snap([p["bulk12_protected"]])
	r = c.call(s, "frappe.desk.reportview.delete_items", doctype=PE, items=json.dumps(twelve))
	deadline = time.time() + 300
	while time.time() < deadline:
		after = c.snap(twelve)
		if all(after["payment_entry_docstatus"][n] is None for n in p["bulk12_clean"]):
			break
		time.sleep(5)
	msgs = json.dumps(c.messages_since(since))
	c.record("IT-37", "bulk 12 background", after["payment_entry_docstatus"][p["bulk12_protected"]] is not None
		and all(after["payment_entry_docstatus"][n] is None for n in p["bulk12_clean"])
		and c.snap([p["bulk12_protected"]]) == before and not any(x in msgs for x in c.leak),
		status=r.status_code)


# ================================================================ IT-38 (workers STOPPED: queued jobs stay visible)
def it38(c):
	sup = c.m["suppliers"]
	s = c.desk("acctmgr")
	dialog = "frappe.desk.form.linked_with.get_linked_docs_to_delete"
	dall = "frappe.desk.form.linked_with.delete_all_linked_docs"
	q0 = c.queued()
	# protected PE itself
	ok, d = c.refused(c.call(s, dialog, doctype=PE, name=c.m["pes"]["C"]))
	c.record("IT-38", "dialog protected PE", ok, **d)
	# complete listing (<= 500) reaching a protected PE
	ok, d = c.refused(c.call(s, dialog, doctype="Supplier", name=sup["graph_protected"]))
	c.record("IT-38", "dialog supplier graph with protected PE", ok, **d)
	# complete listing, nothing protected: unchanged Frappe behaviour (the 3 PEs listed)
	r = c.call(s, dialog, doctype="Supplier", name=sup["graph_clean"])
	listed = {d.get("name") for d in (r.json().get("message") or {}).get("docs", [])} if r.ok else set()
	c.record("IT-38", "dialog clean supplier graph listed normally", r.status_code == 200
		and set(c.m["pes"]["graph_clean"]) <= listed, status=r.status_code)
	# truncated listing (501) with the protected PE beyond the cap: refused (Phase 1.4.2)
	ok, d = c.refused(c.call(s, dialog, doctype="Supplier", name=sup["big_protected"]))
	c.record("IT-38", "dialog truncated graph (protected beyond cap)", ok, **d)
	# truncated listing with nothing protected: refused as well (fail closed, L14-4a)
	ok, d = c.refused(c.call(s, dialog, doctype="Supplier", name=sup["big_clean"]))
	c.record("IT-38", "dialog truncated clean graph (L14-4a fail closed)", ok, **d)
	# delete-all-linked: synchronous docs list and background discovery (docs omitted), protected and truncated
	gp = c.m["pes"]["graph_protected"]
	for case, kw in {
		"delete_all docs+root protected": {"docs": json.dumps([{"doctype": PE, "name": n} for n in gp]),
			"root_doctype": "Supplier", "root_name": sup["graph_protected"]},
		"delete_all background discovery protected": {"root_doctype": "Supplier", "root_name": sup["graph_protected"]},
		"delete_all background discovery truncated": {"root_doctype": "Supplier", "root_name": sup["big_protected"]},
		"delete_all truncated clean (L14-4a)": {"root_doctype": "Supplier", "root_name": sup["big_clean"]},
	}.items():
		before = c.snap(gp + [c.m["pes"]["big_protected_marker"]])
		ok, d = c.refused(c.call(s, dall, **kw))
		c.record("IT-38", case, ok and c.queued() == q0 and c.snap(gp + [c.m["pes"]["big_protected_marker"]])
			== before, **d)
	# Administrator: same refusals
	ok, d = c.refused(c.call(c.desk("Administrator"), dialog, doctype="Supplier", name=sup["big_protected"]))
	c.record("IT-38", "dialog truncated graph as Administrator", ok, **d)


# ================================================================ IT-39
def it39(c):
	"""submit_for_verification (creator, session) and DELETE (acctmgr, REST v1) of the same draft at the same time."""
	creator, deleter = c.desk("creator"), c.token("acctmgr")
	tally = {}
	for name in c.m["pes"]["it39"]:
		barrier, out = threading.Barrier(2), {}

		def submit():
			barrier.wait()
			out["submit"] = c.call(creator, "saarthierp_payment_management.api.submit_for_verification",
				payment_entry=name, expected_version=0, idempotency_key=f"it39-{name}")

		def delete():
			barrier.wait()
			out["delete"] = c.v1_delete(deleter, name)

		threads = [threading.Thread(target=submit), threading.Thread(target=delete)]
		for t in threads:
			t.start()
		for t in threads:
			t.join(300)
		snap = c.snap([name])
		pe_exists = snap["payment_entry_docstatus"][name] is not None
		records = snap["state"][name]["count"] + snap["audit"][name]["count"]
		sub_ok = out["submit"].status_code == 200 and (out["submit"].json().get("message") or {}).get("ok") is not False
		if not pe_exists:
			outcome, ok = "delete won", records == 0 and not sub_ok
		elif records:
			refused, _ = c.refused(out["delete"])
			outcome = "submit won"
			ok = sub_ok and (refused or out["delete"].status_code in (409, 417, 423)) \
				and not any(x in out["delete"].text for x in c.leak)
		else:
			outcome, ok = "neither (lock contention)", not any(x in out["delete"].text for x in c.leak)
		tally[outcome] = tally.get(outcome, 0) + 1
		c.record("IT-39", f"{name}: {outcome}", ok, submit_status=out["submit"].status_code,
			delete_status=out["delete"].status_code, orphaned_records=(not pe_exists and records > 0))
	c.results.append({"it": "IT-39", "case": "tally", "outcome": "info", "tally": tally})


# ================================================================ IT-40
def it40(c):
	"""Unrelated DocType deletion over REST v2, and company isolation of the dialog for another company's user."""
	r = c.v2_delete(c.token("acctmgr"), c.m["pes"]["note"], doctype="Note")
	c.record("IT-40", "unrelated DocType (Note) deleted via REST v2", r.status_code in (200, 202), status=r.status_code)
	r = c.call(c.desk("otherco"), "frappe.desk.form.linked_with.get_linked_docs_to_delete", doctype=PE,
		name=c.m["pes"]["C"])
	c.record("IT-40", "other-company user: no access, no names", r.status_code in (403, 417)
		and not any(x in r.text for x in c.leak), status=r.status_code)


ALL = {"IT-35": it35, "IT-36": it36, "IT-37": it37, "IT-38": it38, "IT-39": it39, "IT-40": it40}


def main(argv=None):
	ap = argparse.ArgumentParser()
	ap.add_argument("--bench", required=True)
	ap.add_argument("--site", required=True)
	ap.add_argument("--base-url", required=True)
	ap.add_argument("--out", required=True)
	ap.add_argument("--only", default=",".join(ALL))
	args = ap.parse_args(argv)
	c = Ctx(args)  # all isolation checks happen here, before any request
	for it in args.only.split(","):
		try:
			ALL[it.strip()](c)
		except Exception as exc:  # noqa: BLE001 - an aborted IT is recorded, never reported as passed
			c.results.append({"it": it, "case": "aborted", "outcome": "ERROR", "error": repr(exc)[:500]})
	with open(args.out, "w") as fh:
		json.dump({"site": c.site, "results": c.results}, fh, indent=1)
	failed = [r for r in c.results if r["outcome"] in ("FAIL", "ERROR")]
	print(f"{len(c.results)} results, {len(failed)} failed/errored")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
