"""IT-41 ... IT-44: portal entry, home button, direct URL / API enforcement and company isolation over REAL HTTP.

PREPARED, NOT RUN. Same gate, fixtures and harness as it_http.py (isolated site only; loopback; never production):
	env/bin/python -m saarthierp_payment_management.tests.integration.it_portal \
		--bench <isolated-bench> --site saarthierp-it-01 --base-url http://127.0.0.1:<port> --out it-portal.json

Optional browser layer (IT-44b, desktop 1366x900 and mobile 390x844), only if Playwright is installed in the VM:
	... it_portal --browser
"""

import argparse
import json
import re
import sys

from saarthierp_payment_management.tests.integration.it_http import Ctx

PORTAL = "saarthierp_payment_management.portal."
BOOT_RE = re.compile(r'"saarthierp_payment_management"\s*:\s*\{')
ALLOWED = ("creator", "acctmgr", "superadmin", "verifier", "Administrator")  # hold a SaarthiERP role (or Administrator)
REFUSED = ("otherco",)  # otherco: Accounts Manager without SaarthiERP roles


def it41_home_button(c):
	"""Boot flag (button) present exactly for SaarthiERP role holders and Administrator; never twice."""
	for who in ALLOWED + REFUSED:
		s = c.desk(who)
		html = s.get(f"{c.base}/desk", timeout=60).text
		hits = len(BOOT_RE.findall(html))
		expected = 1 if who in ALLOWED else 0
		c.record("IT-41", f"boot flag {who}", hits == expected, hits=hits)


def it42_direct_url_and_page(c):
	"""Direct URL: the Desk page definition and portal context are allowed for SaarthiERP role holders and
	Administrator; refused for users without a SaarthiERP role."""
	for who in ALLOWED + REFUSED:
		s = c.desk(who)
		r = s.get(f"{c.base}/api/method/frappe.desk.desk_page.getpage", params={"name": "payment-management"},
			timeout=60)
		if who in ALLOWED or who == "Administrator":
			ok = r.status_code == 200
		else:
			ok = r.status_code == 403
		c.record("IT-42", f"getpage {who}", ok, status=r.status_code)
		r = s.get(f"{c.base}/api/method/{PORTAL}get_portal_context", timeout=60)
		body = r.json().get("message") or {}
		ok = (r.status_code == 200 and body.get("ok")) if who in ALLOWED else (r.status_code == 403 and
			(body.get("error") or {}).get("code") == "ACCESS_DENIED")
		c.record("IT-42", f"get_portal_context {who}", bool(ok), status=r.status_code)


def it43_api_enforcement(c):
	"""Every portal read endpoint refuses unauthorised users; the Super Admin role alone reads no payment records;
	the other-company user cannot see company A's payment."""
	pe = c.m["pes"]["C"]
	calls = [("get_dashboard", {}), ("list_payments", {"view": "history"}), ("list_my_payments", {}),
		("get_payment", {"payment_entry": pe}), ("get_role_overview", {})]
	for who in REFUSED:
		s = c.desk(who)
		for method, params in calls:
			r = s.get(f"{c.base}/api/method/{PORTAL}{method}", params=params, timeout=60)
			c.record("IT-43", f"{method} {who} refused", r.status_code == 403 and pe not in r.text, status=r.status_code)
	s = c.desk("superadmin")
	for method, params in calls[:-1]:
		r = s.get(f"{c.base}/api/method/{PORTAL}{method}", params=params, timeout=60)
		c.record("IT-43", f"{method} superadmin has no payment access", r.status_code == 403 and pe not in r.text,
			status=r.status_code)
	r = s.get(f"{c.base}/api/method/{PORTAL}get_role_overview", timeout=60)
	c.record("IT-43", "get_role_overview superadmin", r.status_code == 200 and (r.json()["message"] or {}).get("ok"),
		status=r.status_code)
	r = c.desk("creator").get(f"{c.base}/api/method/{PORTAL}get_payment", params={"payment_entry": pe}, timeout=60)
	c.record("IT-43", "creator reads own payment", r.status_code == 200, status=r.status_code)
	# company isolation: a verifier-level user of the other company (otherco has no SaarthiERP role -> 403 above);
	# the creator asks for the other company's payment -> NOT_FOUND, identical to a missing one.
	other = c.m["pes"]["E_other"]
	r1 = c.desk("creator").get(f"{c.base}/api/method/{PORTAL}get_payment", params={"payment_entry": other}, timeout=60)
	r2 = c.desk("creator").get(f"{c.base}/api/method/{PORTAL}get_payment", params={"payment_entry": "PE-DOES-NOT-EXIST"},
		timeout=60)
	same = r1.status_code == r2.status_code == 404 and r1.json()["message"]["error"] == r2.json()["message"]["error"]
	c.record("IT-43", "other company payment indistinguishable from missing", same, statuses=[r1.status_code, r2.status_code])


def it44_session(c):
	"""Logout / expired session: portal APIs refuse a signed-out session (no data)."""
	s = c.desk("creator")
	s.get(f"{c.base}/api/method/logout", timeout=60)
	r = s.get(f"{c.base}/api/method/{PORTAL}get_portal_context", timeout=60)
	c.record("IT-44", "signed-out session refused", r.status_code in (401, 403) and "views" not in r.text,
		status=r.status_code)


def it44b_browser(c):
	"""Real browser (Playwright, Chromium): button visible once on Desk home, opens the portal in the same tab, Back to
	Home returns to /desk, refresh keeps the view; desktop and mobile viewports. Skipped (recorded) if unavailable."""
	try:
		from playwright.sync_api import sync_playwright
	except ImportError:
		c.results.append({"it": "IT-44b", "case": "browser", "outcome": "SKIPPED", "reason": "playwright not installed"})
		return
	with sync_playwright() as p:
		browser = p.chromium.launch()
		for label, viewport in (("desktop", {"width": 1366, "height": 900}), ("mobile", {"width": 390, "height": 844})):
			page = browser.new_context(viewport=viewport).new_page()
			page.goto(f"{c.base}/login")
			page.fill("#login_email", c.m["users"]["verifier"])  # Verifier + Approver in it_fixtures
			page.fill("#login_password", c.m["passwords"]["verifier"])
			page.click(".btn-login")
			page.wait_for_url(re.compile(r"/desk"))
			page.wait_for_selector("a[data-sepm-home]", timeout=15000)
			count = page.locator("a[data-sepm-home]").count()
			pages_before = len(page.context.pages)
			page.locator("a[data-sepm-home]").first.click()
			page.wait_for_url(re.compile(r"/desk/payment-management"))
			same_tab = len(page.context.pages) == pages_before
			page.reload()
			page.wait_for_selector(".sepm-root .sepm-tab")
			page.get_by_role("button", name="Back to Home").first.click()
			page.wait_for_url(re.compile(r"/desk/?$"))
			c.record("IT-44b", f"browser {label}", count == 1 and same_tab, button_count=count, same_tab=same_tab)
		browser.close()


ALL = {"IT-41": it41_home_button, "IT-42": it42_direct_url_and_page, "IT-43": it43_api_enforcement,
	"IT-44": it44_session}


def main(argv=None):
	ap = argparse.ArgumentParser()
	ap.add_argument("--bench", required=True)
	ap.add_argument("--site", required=True)
	ap.add_argument("--base-url", required=True)
	ap.add_argument("--out", required=True)
	ap.add_argument("--browser", action="store_true")
	args = ap.parse_args(argv)
	c = Ctx(args)  # all isolation checks happen here, before any request
	for it, fn in ALL.items():
		try:
			fn(c)
		except Exception as exc:  # an aborted IT is recorded, never reported as passed
			c.results.append({"it": it, "case": "aborted", "outcome": "ERROR", "error": repr(exc)[:500]})
	if args.browser:
		try:
			it44b_browser(c)
		except Exception as exc:
			c.results.append({"it": "IT-44b", "case": "aborted", "outcome": "ERROR", "error": repr(exc)[:500]})
	with open(args.out, "w") as fh:
		json.dump({"site": c.site, "results": c.results}, fh, indent=1)
	failed = [r for r in c.results if r["outcome"] in ("FAIL", "ERROR")]
	print(f"{len(c.results)} results, {len(failed)} failed/errored")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
