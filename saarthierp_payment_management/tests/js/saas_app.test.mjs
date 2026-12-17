// SaarthiERP independent application: Node tests against the real ES modules with a stub DOM and fake fetch.
// SIMULATED: no browser, no server. Real-site checks are in tests/integration/it_saas_site.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { flush, makeDocument, makeFetch, makeWindow, memoryStorage } from "./dom_stub.mjs";

const core = await import("../../public/js/saarthierp_app/core.js");
const comp = await import("../../public/js/saarthierp_app/components.js");
const pages = await import("../../public/js/saarthierp_app/pages.js");
const pay = await import("../../public/js/saarthierp_app/payment.js");
const appMod = await import("../../public/js/saarthierp_app/app.js");

const API = "saarthierp_payment_management.saas_api.";
const ACT = "saarthierp_payment_management.api.";

function setup(handler, { pathname = "/payment-management/overview", search = "" } = {}) {
	const document = makeDocument();
	const window = makeWindow(pathname, search);
	const fetch = makeFetch(handler || (() => ({ status: 404, body: {} })));
	core.setEnv({ document, window, fetch, storage: memoryStorage() });
	return { document, window, fetch };
}

const ok = (body) => ({ status: 200, body: { message: { ok: true, ...body } } });
const SESSION = { user: "v@x.com", full_name: "Vera Verifier", user_image: null, roles: ["SaarthiERP Payment Verifier"], companies: ["Acme Ltd"],
	nav: [{ id: "overview", label: "Overview", section: "workspace" }, { id: "payments", label: "Payments", section: "workspace" },
		{ id: "verification", label: "Verification Centre", section: "workspace" }, { id: "audit", label: "Audit Centre", section: "workspace" }],
	payment_access: true, super_admin: false, financial_writes_enabled: false, theme: "system", unread_notifications: 2, version: "0.2.0rc1" };
const ROW = (name, extra = {}) => ({ payment_entry: name, stage: "Pending Verification", display_status: "Pending Verification", creator: "c@x.com",
	last_submitted_on: "2026-11-18 10:00:00", version: 1, payment: { name, party: "SUP-1", party_name: "Supplier <b>One</b>", paid_amount: 1500, currency: "INR",
		posting_date: "2026-11-18", company: "Acme Ltd", mode_of_payment: "NEFT" }, ...extra });

// ------------------------------------------------------------------ routing and keys
test("routes: every application page resolves, names are decoded, unknown paths are not found", () => {
	setup();
	assert.deepEqual(core.parseRoute("/payment-management"), { name: "overview", param: null });
	assert.deepEqual(core.parseRoute("/payment-management/payments/ACC-PAY-2026-00001"), { name: "payment", param: "ACC-PAY-2026-00001" });
	assert.deepEqual(core.parseRoute("/payment-management/payments/new"), { name: "new", param: null });
	assert.deepEqual(core.parseRoute(core.path("payment", "PE/1 x")), { name: "payment", param: "PE/1 x" });
	assert.deepEqual(core.parseRoute("/payment-management/suppliers/S%25"), { name: "supplier", param: "S%" });
	assert.equal(core.parseRoute("/payment-management/payments/%E0%A4%A").name, "notfound");
	assert.equal(core.parseRoute("/payment-management/bank-reconciliation").name, "notfound");
	for (const n of ["login", "overview", "payments", "history", "verification", "approval", "rejected", "audit", "suppliers", "notifications", "roles", "settings", "profile"])
		assert.equal(core.parseRoute(core.path(n)).name, n);
	assert.equal(core.path("login"), "/payment-management/login");
});

test("only same-origin application paths are navigated to", () => {
	for (const bad of ["https://evil.example/", "//evil.example", "/desk", "/payment-management//x", "/payment-management/\\x", null, "/payment-management/\u0001"])
		assert.equal(core.safeAppPath(bad), "/payment-management/overview", String(bad));
	assert.equal(core.safeAppPath("/payment-management/payments/PE-1"), "/payment-management/payments/PE-1");
});

test("idempotency keys match the server format and are unique, with or without crypto", () => {
	setup();
	const keys = new Set();
	for (let i = 0; i < 200; i++) keys.add(core.newKey());
	core.env.window = { crypto: undefined };
	for (let i = 0; i < 50; i++) keys.add(core.newKey());
	assert.equal(keys.size, 250);
	for (const k of keys) assert.match(k, /^[A-Za-z0-9_-]{16,64}$/);
});

// ------------------------------------------------------------------ API client
test("GET requests are de-duplicated while in flight", async () => {
	let n = 0;
	setup(async () => { n++; await flush(); return ok({ items: [] }); });
	const [a, b] = await Promise.all([core.apiGet(API + "list_payments", { view: "all" }), core.apiGet(API + "list_payments", { view: "all" })]);
	assert.equal(n, 1);
	assert.equal(a.ok, true);
	assert.equal(b.ok, true);
});

test("POST sends JSON with the CSRF token; lost or unstructured responses are 'outcome unknown', never 'failed'", async () => {
	const { fetch } = setup((m) => ({ a: ok({}), b: "throw", c: { status: 500, body: { exc_type: "ConnectionError" } }, d: { status: 502, html: true },
		e: { status: 500, body: null }, f: { status: 409, body: { message: { ok: false, error: { code: "VERSION_CONFLICT", what: "Changed." } } } } })[m]);
	assert.equal((await core.apiPost("a", { x: 1 })).ok, true);
	assert.equal(fetch.calls[0].opts.headers["X-Frappe-CSRF-Token"], "CSRF-1");
	assert.deepEqual(fetch.calls[0].body, { x: 1 });
	for (const m of ["b", "c", "d", "e"]) {
		const r = await core.apiPost(m, {});
		assert.equal(r.ok, false, m);
		assert.equal(r.outcome_unknown, true, m);
	}
	const conflict = await core.apiPost("f", {});
	assert.equal(conflict.outcome_unknown, undefined);
	assert.equal(conflict.error.code, "VERSION_CONFLICT");
});

test("expired sessions are recognised", async () => {
	setup((m) => ({ a: { status: 401, body: {} }, b: { status: 403, body: { exc_type: "SessionExpired", session_expired: 1 } }, c: { status: 403, body: {} } })[m]);
	assert.equal((await core.apiGet("a")).session_ended, true);
	assert.equal((await core.apiGet("b")).session_ended, true);
	const plain403 = await core.apiGet("c");
	assert.equal(plain403.session_ended, false);
	assert.equal(plain403.auth_problem, true);
});

// ------------------------------------------------------------------ formatting and theme
test("formatting", () => {
	assert.equal(core.money(1234567.5, "INR"), "₹12,34,567.50");
	assert.equal(core.money(null, "INR"), "₹0.00");
	assert.equal(core.fmtDate("2026-11-19"), "19 Nov 2026");
	assert.equal(core.fmtDate(null), "—");
	assert.equal(core.initials("vera.verifier@x.com"), "VV");
	assert.equal(core.stageMeta("Rejected by Approver").tone, "danger");
	assert.equal(core.relTime("2026-11-19 11:59:30", new Date("2026-11-19T12:00:00")), "just now");
});

test("theme: explicit light/dark, system follows the OS, preference stored", () => {
	const { document } = setup();
	assert.equal(core.resolveTheme("system", true), "dark");
	assert.equal(core.resolveTheme("light", true), "light");
	core.applyTheme("dark");
	assert.equal(document.documentElement.getAttribute("data-theme"), "dark");
	assert.equal(core.storedTheme(), "dark");
});

// ------------------------------------------------------------------ components
test("server text is rendered as text only", () => {
	const { document } = setup();
	const t = comp.table([{ key: "x", label: "X", render: (r) => r.x }], [{ x: "<img src=x onerror=alert(1)>" }]);
	document.body.appendChild(t);
	assert.equal(t.querySelectorAll("img").length, 0);
	assert.match(t.textContent, /<img src=x onerror=alert\(1\)>/);
});

test("disabled buttons explain themselves and do nothing", () => {
	setup();
	let clicked = 0;
	const b = comp.button("Retry", { disabled: true, tip: "Posting is disabled.", onClick: () => clicked++ });
	b.click();
	assert.equal(clicked, 0);
	assert.equal(b.getAttribute("data-tip"), "Posting is disabled.");
	assert.equal(b.getAttribute("aria-disabled"), "true");
});

test("success toast is compact and uses a tone-aware icon", () => {
	const { document } = setup();
	const t = comp.toast("Draft saved", "success", 1);
	assert.equal(t.className, "sx-toast success");
	assert.equal(t.querySelector(".sx-toast-icon.success").querySelector("svg").getAttribute("viewBox"), "0 0 24 24");
	assert.equal(t.querySelector(".sx-toast-message").textContent, "Draft saved");
});

test("confirmation dialog requires a reason when asked", async () => {
	const { document } = setup();
	const p = comp.confirmDialog({ title: "Reject", confirmLabel: "Reject", reason: true });
	const dlg = document.body.querySelector(".sx-overlay");
	assert.ok(dlg);
	dlg.byText("Reject", "button").click(); // empty reason: refused
	assert.ok(document.body.querySelector(".sx-overlay"), "still open");
	assert.match(dlg.textContent, /at least 3 characters/);
	dlg.querySelector("textarea").value = "Wrong bank account";
	dlg.byText("Reject", "button").click();
	assert.deepEqual(await p, { reason: "Wrong bank account", comment: null });
	assert.equal(document.body.querySelector(".sx-overlay"), null);
});

test("charts: nice scale and one point per month", () => {
	setup();
	assert.equal(comp.niceMax(0), 1);
	assert.equal(comp.niceMax(730), 1000);
	assert.equal(comp.niceMax(180), 200);
	const svg = comp.areaChart([{ label: "Oct 26", value: 10 }, { label: "Nov 26", value: 30 }], "INR");
	assert.equal(svg.querySelectorAll("circle").length, 2);
});

// ------------------------------------------------------------------ pages
function fakeApp(document, extra = {}) {
	const root = document.createElement("div");
	document.body.appendChild(root);
	const app = { session: { ...SESSION }, crumbsSet: [], went: [], authHandled: 0,
		crumbs(c) { this.crumbsSet.push(c); }, go(u) { this.went.push(u); }, handleAuth(r) { if (r && r.session_ended) { this.authHandled++; return true; } return false; },
		refreshUnread() {}, setTheme() {}, ...extra };
	return { app, root };
}

test("payment list: rows, filters from the URL, sorting, pagination and row navigation", async () => {
	const { document, fetch, window } = setup((m, o, params) => {
		if (m === API + "list_payments") {
			const first = ROW("PE-1");
			first.payment.favouring_name = "Alpha Payee";
			return ok({ items: [first, ROW("PE-2")], people: { "c@x.com": { full_name: "Cara Creator" } },
				start: Number(params.start || 0), limit: 20, has_more: true, matching: 41 });
		}
	}, { pathname: "/payment-management/payments", search: "?company=Acme%20Ltd&search=steel" });
	const { app, root } = fakeApp(document);
	await pages.listPage(app, root, "payments");
	const first = fetch.calls[0];
	assert.deepEqual(JSON.parse(first.params.filters), { company: "Acme Ltd", search: "steel" });
	assert.equal(first.params.sort_by, "submitted");
	assert.match(root.textContent, /PE-1/);
	assert.match(root.textContent, /Supplier <b>One<\/b>/); // text, not markup
	assert.match(root.textContent, /Favouring Name: Alpha Payee/);
	assert.match(root.textContent, /Cara Creator/);
	assert.match(root.textContent, /1–2 of 41/);
	root.querySelectorAll("button").find((b) => b.getAttribute("aria-label") === "Sort by Supplier").click();
	await flush();
	assert.equal(fetch.calls.at(-1).params.sort_by, "supplier");
	root.byText("Next", "button").click();
	await flush();
	assert.equal(fetch.calls.at(-1).params.start, "20");
	assert.match(window.location.search, /start=20/);
	root.querySelector("tbody").querySelector("tr").dispatch("click");
	assert.deepEqual(app.went, ["/payment-management/payments/PE-1"]);
});

test("payment list: empty, error with retry, and session expiry", async () => {
	let mode = "empty";
	const { document } = setup((m) => mode === "empty" ? ok({ items: [], has_more: false, start: 0, limit: 20, matching: 0 })
		: mode === "error" ? { status: 500, body: null } : { status: 401, body: {} });
	const { app, root } = fakeApp(document);
	await pages.listPage(app, root, "verification");
	assert.match(root.textContent, /Nothing here yet/);
	mode = "error";
	await pages.listPage(app, root, "verification");
	assert.match(root.textContent, /could not be completed/);
	assert.ok(root.byText("Try again", "button"));
	mode = "expired";
	await pages.listPage(app, root, "verification");
	assert.equal(app.authHandled, 1);
});

test("overview: KPIs, queues and charts from the API; a null response renders an error, not a crash", async () => {
	const metrics = { count: 3, stage_counts: { "Pending Verification": 2, "Pending Approval": 1, Approved: 0, Submitted: 0, "Rejected by Approver": 0 },
		stage_amounts: { "Pending Verification": { INR: 3000 } }, totals: [{ currency: "INR", amount: 4500 }], waiting_over_threshold: 1, waiting_days: 3,
		trend: [{ month: "2026-10", amounts: { INR: 1000 } }, { month: "2026-11", amounts: { INR: 3500 } }], primary_currency: "INR" };
	let body = ok({ metrics, queues: [{ key: "verification", label: "Awaiting your verification", count: 2 }], recent: [ROW("PE-9")], activity: [], people: {} });
	const { document } = setup(() => body);
	const { app, root } = fakeApp(document);
	await pages.overviewPage(app, root);
	assert.match(root.textContent, /₹4,500\.00/);
	assert.match(root.textContent, /Awaiting your verification/);
	assert.match(root.textContent, /Waiting > 3 days/);
	assert.ok(root.querySelector("svg"));
	body = { status: 200, body: null };
	await pages.overviewPage(app, root);
	assert.match(root.textContent, /could not be completed/);
});

test("overview keeps ledger reports out of the dashboard", async () => {
	const metrics = { count: 0, stage_counts: {}, stage_amounts: {}, totals: [], waiting_over_threshold: 0, waiting_days: 3,
		trend: [], primary_currency: null };
	const { document } = setup((m) => m === API + "get_overview" ? ok({ metrics, queues: [], recent: [], activity: [],
		people: {} }) : ok({}));
	const { app, root } = fakeApp(document);
	await pages.overviewPage(app, root);
	assert.equal(root.byText("Supplier Ledger", "button"), null);
	assert.equal(root.byText("General Ledger", "button"), null);
	assert.doesNotMatch(root.textContent, /Supplier Ledger Summary/);
	assert.doesNotMatch(root.textContent, /General Ledger/);
});

test("audit centre loads older pages on demand", async () => {
	const ev = (i) => ({ event_type: "verify", actor: "v@x.com", event_time: "2026-11-18 10:00:00", payment_entry: "PE-" + i, from_state: "Pending Verification", to_state: "Pending Approval" });
	const { document, fetch } = setup((m, o, p) => ok({ events: Number(p.start) ? [ev(3)] : [ev(1), ev(2)], has_more: !Number(p.start), people: {} }));
	const { app, root } = fakeApp(document);
	await pages.auditPage(app, root);
	await flush();
	assert.equal(root.querySelectorAll("li").length, 2);
	root.byText("Load older events", "button").click();
	await flush();
	await flush();
	assert.equal(fetch.calls.at(-1).params.start, "2");
	assert.equal(root.querySelectorAll("li").length, 3);
	assert.match(root.textContent, /Beginning of the audit trail/);
});

// ------------------------------------------------------------------ payment workspace and actions
const WORKSPACE = (wf = {}) => ok({ payment: { name: "PE-1", docstatus: 0, payment_type: "Pay", party_type: "Supplier", company: "Acme Ltd", posting_date: "2026-11-18", party: "SUP-1", party_name: "Supplier One",
	paid_amount: 1500, paid_from_account_currency: "INR", references: [{ reference_doctype: "Purchase Invoice", reference_name: "PI-1", allocated_amount: 1500, total_amount: 2000, outstanding_amount: 2000 }],
	deductions: [], owner: "c@x.com" }, supplier: { supplier_name: "Supplier One" }, workflow: { stage: "Pending Verification", version: 4, allowed_actions: ["verify", "return"], creator: "c@x.com", ...wf },
	events: [{ event_type: "submit_for_verification", actor: "c@x.com", event_time: "2026-11-18 10:00:00" }], events_has_more: false, events_next_start: null, supplier_history: [],
	open_items: { invoices: [], advances: [] }, procurement: [{ invoice: "PI-1", purchase_orders: ["PO-7"], purchase_receipts: [] }], attachments: [], people: {}, financial_writes_enabled: false, desk_url: "/desk/payment-entry/PE-1" });

test("payment workspace renders the server's allowed actions only", async () => {
	const { document } = setup(() => WORKSPACE());
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	assert.match(root.textContent, /₹1,500\.00/);
	assert.ok(root.byText("Verify and forward", "button"));
	assert.ok(root.byText("Return for correction", "button"));
	assert.equal(root.byText("Approve", "button"), null);
	root.byText("Invoices 1", "button").click();
	assert.match(root.textContent, /PO-7/);
});

test("purchase invoice attachments are available in documents with the shared PDF preview", async () => {
	const workspace = WORKSPACE();
	workspace.body.message.purchase_invoice_attachments = [{
		name: "FILE-PI-1", file_name: "invoice.pdf", file_url: "/private/files/invoice.pdf",
		is_private: 1, creation: "2026-11-18 10:00:00", purchase_invoice: "PI-1",
	}];
	const { document } = setup((m) => m === API + "get_payment_workspace" ? workspace : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	assert.ok(root.byText("Documents 1", "button"));
	root.byText("Documents 1", "button").click();
	assert.match(root.textContent, /Purchase Invoice PI-1 attachments/);
	assert.ok(root.byText("Preview", "summary"));
	assert.ok(root.querySelector("iframe"));
});

test("payment detail displays the saved favouring name beside the supplier", async () => {
	const workspace = WORKSPACE();
	workspace.body.message.payment.favouring_name = "IIGM PAYMENTS";
	const { document } = setup((m) => m === API + "get_payment_workspace" ? workspace : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	assert.match(root.textContent, /Favouring Name: IIGM PAYMENTS/);
	root.byText("Supplier", "button").click();
	assert.match(root.textContent, /IIGM PAYMENTS/);
});

test("payment detail has ledger buttons beside Print and opens complete downloadable reports", async () => {
	const { document, window, fetch } = setup((m, o, p) => {
		if (m === API + "get_payment_workspace") {
			const workspace = WORKSPACE({ stage: "Submitted", allowed_actions: [] });
			workspace.body.message.can_print = true;
			return workspace;
		}
		if (m === API + "get_payment_ledger_page" && p.report_type === "supplier") return ok({
			columns: [
				{ label: "Supplier", fieldname: "party", fieldtype: "Link" },
				{ label: "Supplier Group", fieldname: "supplier_group", fieldtype: "Link" },
				{ label: "Opening Balance", fieldname: "opening_balance", fieldtype: "Currency", options: "currency" },
				{ label: "Invoiced Amount", fieldname: "invoiced_amount", fieldtype: "Currency", options: "currency" },
				{ label: "Paid Amount", fieldname: "paid_amount", fieldtype: "Currency", options: "currency" },
				{ label: "Debit Note", fieldname: "return_amount", fieldtype: "Currency", options: "currency" },
				{ label: "Closing Balance", fieldname: "closing_balance", fieldtype: "Currency", options: "currency" },
				{ label: "Currency", fieldname: "currency", fieldtype: "Link", hidden: 1 },
				{ label: "Dr/Cr", fieldname: "dr_or_cr", fieldtype: "Data" },
			],
			items: [{ party: "SUP-1", supplier_group: "Local", opening_balance: 100, invoiced_amount: 500,
				paid_amount: 250, return_amount: -25, closing_balance: 325, currency: "INR", dr_or_cr: "Credit" }],
			start: 0, limit: 50, matching: 1, has_more: false, report_name: "Supplier Ledger Summary",
		});
		if (m === API + "get_payment_ledger_page") return ok({
			columns: [
				{ label: "GL Entry", fieldname: "gl_entry", fieldtype: "Link", hidden: 1 },
				{ label: "Posting Date", fieldname: "posting_date", fieldtype: "Date" },
				{ label: "Account", fieldname: "account", fieldtype: "Link" },
				{ label: "Debit", fieldname: "debit", fieldtype: "Currency", options: "presentation_currency" },
				{ label: "Credit", fieldname: "credit", fieldtype: "Currency", options: "presentation_currency" },
				{ label: "Balance", fieldname: "balance", fieldtype: "Currency", options: "presentation_currency" },
				{ label: "Voucher Type", fieldname: "voucher_type", fieldtype: "Link" },
				{ label: "Voucher Subtype", fieldname: "voucher_subtype", fieldtype: "Data" },
				{ label: "Voucher No", fieldname: "voucher_no", fieldtype: "Dynamic Link" },
				{ label: "Against Account", fieldname: "against" },
				{ label: "Party Type", fieldname: "party_type" },
				{ label: "Party", fieldname: "party" },
				{ label: "Supplier Invoice No", fieldname: "bill_no" },
			],
			items: Number(p.start) ? [{ gl_entry: "GL-51", posting_date: "2026-11-18", account: "Bank - A",
				presentation_currency: "INR", account_currency: "INR", voucher_type: "Payment Entry", voucher_subtype: "Pay",
				voucher_no: "PE-51", against: "Payable - A", party_type: "Supplier", party: "SUP-1", bill_no: "B-51",
				debit: 0, credit: 250, balance: 250 }]
				: Array.from({ length: 50 }, (_, i) => ({ gl_entry: "GL-" + (i + 1), posting_date: "2026-11-18",
					account: "Bank - A", presentation_currency: "INR", account_currency: "INR", voucher_type: "Payment Entry",
					voucher_subtype: "Pay", voucher_no: "PE-" + (i + 1), against: "Payable - A", party_type: "Supplier",
					party: "SUP-1", bill_no: "B-" + (i + 1), debit: 0, credit: 250, balance: 250 })),
			start: Number(p.start), limit: 50, matching: 51, has_more: !Number(p.start), report_name: "General Ledger",
		});
		return ok({});
	});
	const downloads = [];
	window.URL = { createObjectURL: (blob) => { downloads.push(blob); return "blob:test"; }, revokeObjectURL: () => {} };
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	const actionButtons = root.querySelectorAll("button").map((b) => b.textContent);
	assert.ok(actionButtons.indexOf("Print") >= 0);
	assert.deepEqual(actionButtons.slice(actionButtons.indexOf("Print"), actionButtons.indexOf("Print") + 3),
		["Print", "Supplier Ledger", "General Ledger"]);
	assert.ok(root.byText("Supplier Ledger", "button"));
	assert.ok(root.byText("General Ledger", "button"));
	root.byText("Supplier Ledger", "button").click();
	await flush();
	assert.match(document.body.textContent, /Supplier Ledger Summary/);
	assert.match(document.body.textContent, /Supplier Group/);
	assert.match(document.body.textContent, /Dr\/Cr/);
	assert.ok(!document.body.querySelectorAll("th").some((header) => header.textContent === "Currency"));
	assert.ok(fetch.calls.some((c) => c.method === API + "get_payment_ledger_page" && c.params.report_type === "supplier"
		&& c.params.refresh === "1"));
	assert.ok(document.body.querySelectorAll("a").some((a) => a.getAttribute("href").includes("party=SUP-1")));
	assert.ok(document.body.querySelectorAll("a").some((a) => a.textContent === "Open SaarthiERP report"));
	assert.ok(document.body.querySelectorAll("button").some((b) => b.textContent === "Download CSV"));
	document.body.querySelectorAll("button").find((b) => b.textContent === "Download CSV").click();
	await flush();
	assert.equal(downloads.length, 1);
	assert.equal(downloads[0].type, "text/csv;charset=utf-8");
	assert.match(await downloads[0].text(), /Supplier Group/);
	document.body.querySelectorAll("button").find((b) => b.textContent === "Close").click();
	root.byText("General Ledger", "button").click();
	await flush();
	assert.ok(document.body.querySelectorAll("a").some((a) => a.textContent === "Open SaarthiERP report"));
	assert.match(document.body.textContent, /Voucher Subtype/);
	assert.match(document.body.textContent, /Against Account/);
	assert.match(document.body.textContent, /Supplier Invoice No/);
	assert.match(document.body.textContent, /Payment Entry.*PE-1/);
	assert.doesNotMatch(document.body.textContent, /Payment Entry PE-51/);
	assert.doesNotMatch(document.body.textContent, /GL-1/);
	assert.match(document.body.textContent, /1–50 of 51 ledger rows/);
	document.body.querySelectorAll("button").find((b) => b.textContent === "Next").click();
	await flush();
	assert.ok(fetch.calls.some((c) => c.method === API + "get_payment_ledger_page"
		&& c.params.report_type === "general" && c.params.start === "50" && c.params.refresh === "0"));
	assert.match(document.body.textContent, /Payment Entry.*PE-51/);
	assert.match(document.body.textContent, /51–51 of 51 ledger rows/);
	const beforeDownload = fetch.calls.length;
	document.body.querySelectorAll("button").find((b) => b.textContent === "Download CSV").click();
	await flush();
	await flush();
	assert.deepEqual(fetch.calls.slice(beforeDownload).map((c) => c.params.start), ["0", "50"]);
	assert.equal(downloads.length, 2);
});

test("retry posting is visibly disabled while financial writes are off", async () => {
	const { document } = setup(() => WORKSPACE({ stage: "Accounting Submission Failed", allowed_actions: ["retry_submission"], submission_error: { what: "Bank reference missing." } }));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	const b = root.byText("Retry posting to accounts", "button");
	assert.equal(b.disabled, true);
	assert.match(b.getAttribute("data-tip"), /disabled/);
	assert.match(root.textContent, /Bank reference missing/);
});

test("not found and inaccessible payments look the same", async () => {
	const { document } = setup(() => ({ status: 404, body: { message: { ok: false, error: { code: "NOT_FOUND", what: "Not found" } } } }));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-404");
	assert.match(root.textContent, /does not exist or you do not have access/);
});

test("actions send expected version + fresh key; a lost response shows 'Result not confirmed'", async () => {
	let reply = "throw";
	const { document, fetch } = setup((m) => (m === ACT + "reject" ? reply : null));
	const { app } = fakeApp(document);
	const confirm = async () => ({ reason: "Duplicate payment", comment: null });
	const outcome = await pay.runAction(app, "reject", "PE-1", { version: 7 }, { confirm });
	assert.equal(outcome, "unknown");
	const call = fetch.calls.at(-1);
	assert.equal(call.body.expected_version, 7);
	assert.equal(call.body.reason, "Duplicate payment");
	assert.match(call.body.idempotency_key, /^[A-Za-z0-9_-]{16,64}$/);
	assert.match(document.body.textContent, /Result not confirmed/);
	document.body.byText("OK", "button").click();
	reply = ok({});
	assert.equal(await pay.runAction(app, "reject", "PE-1", { version: 7 }, { confirm }), "done");
	assert.notEqual(fetch.calls.at(-1).body.idempotency_key, call.body.idempotency_key);
	reply = { status: 409, body: { message: { ok: false, error: { code: "ALREADY_ACTED", what: "Someone else acted first." } } } };
	assert.equal(await pay.runAction(app, "reject", "PE-1", { version: 7 }, { confirm }), "failed");
	assert.match(document.body.textContent, /Someone else acted first/);
	assert.equal(await pay.runAction(app, "reject", "PE-1", { version: 7 }, { confirm: async () => null }), null); // cancelled: nothing sent
});

test("creator submission sends the editable checkpoint values with its action", async () => {
	const { document, fetch } = setup((m) => (m === ACT + "submit_for_verification" ? ok({}) : null));
	const { app } = fakeApp(document);
	const checkpoints = { quality_check: true, quantity_check: false, price_check: true };
	const outcome = await pay.runAction(app, "submit_for_verification", "PE-1", { version: 3 }, {
		confirm: async () => ({}), checkpoints,
	});
	assert.equal(outcome, "done");
	assert.deepEqual(fetch.calls.at(-1).body.checkpoints, checkpoints);
});

test("creator edits only price and attachment checkpoints before submitting", async () => {
	const workflow = { stage: "Draft", version: 0, allowed_actions: ["submit_for_verification"] };
	const { document, fetch } = setup((m) => m === API + "get_payment_workspace" ? WORKSPACE(workflow)
		: m === ACT + "submit_for_verification" ? ok({}) : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");

	const submit = root.byText("Submit for verification", "button");
	assert.equal(submit.disabled, true);
	root.byText("Review checklist", "button").click();
	assert.match(root.textContent, /Set Price Check and Attachment Check before submitting/);
	for (const label of ["Price Check", "Attachment Check"]) {
		const checkbox = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === label);
		assert.ok(checkbox, `${label} is shown`);
		assert.equal(checkbox.disabled, false);
		checkbox.checked = true;
		checkbox.dispatch("change");
	}
	for (const label of ["Quality Check", "Quantity Check", "Ledger Check", "No Debit Note Applied"]) {
		const checkbox = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === label);
		assert.ok(checkbox, `${label} is shown`);
		assert.equal(checkbox.disabled, true);
	}
	assert.equal(submit.disabled, false);
	submit.click();
	document.body.querySelectorAll("button").filter((button) => button.textContent === "Submit for verification").at(-1).click();
	await flush();
	const request = fetch.calls.find((call) => call.method === ACT + "submit_for_verification");
	assert.deepEqual(request.body.checkpoints, { price_check: true, attachment_check: true });
});

test("verifier edits remaining checkpoints while creator-set checkpoints stay read-only", async () => {
	const workflow = { stage: "Pending Verification", version: 4, allowed_actions: ["verify"],
		quality_check: false, quantity_check: false, price_check: true, ledger_check: false, no_debit_note_applied: false,
		attachment_check: true };
	const workspace = WORKSPACE(workflow);
	const { document, fetch } = setup((m) => m === API + "get_payment_workspace" ? workspace
		: m === ACT + "verify" ? ok({}) : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	root.byText("Review checklist", "button").click();
	assert.match(root.textContent, /Price Check and Attachment Check were set by the creator and are read-only/);
	for (const label of ["Price Check", "Attachment Check"]) {
		const checkbox = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === label);
		assert.ok(checkbox, `${label} is shown`);
		assert.equal(checkbox.checked, true);
		assert.equal(checkbox.disabled, true);
	}
	for (const label of ["Quality Check", "Quantity Check", "Ledger Check", "No Debit Note Applied"]) {
		const checkbox = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === label);
		assert.ok(checkbox, `${label} is shown`);
		assert.equal(checkbox.disabled, false);
		checkbox.checked = true;
		checkbox.dispatch("change");
	}
	root.byText("Verify and forward", "button").click();
	document.body.querySelectorAll("button").filter((button) => button.textContent === "Verify and forward").at(-1).click();
	await flush();
	const request = fetch.calls.find((call) => call.method === ACT + "verify");
	assert.deepEqual(request.body.checkpoints, {
		quality_check: true, quantity_check: true, price_check: true, ledger_check: true,
		no_debit_note_applied: true,
	});
});

test("PO verifier sends checked creator checkpoints as read-only confirmations", async () => {
	const workflow = { stage: "Pending Verification", version: 2, allowed_actions: ["verify"],
		price_check: true, attachment_check: true, costing_check: false };
	const workspace = WORKSPACE(workflow);
	workspace.body.message.payment.references = [
		{ reference_doctype: "Purchase Order", reference_name: "PO-1" },
	];
	const { document, fetch } = setup((m) => m === API + "get_payment_workspace" ? workspace
		: m === ACT + "verify" ? ok({}) : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	root.byText("Review checklist", "button").click();
	assert.equal(root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === "Price Check").disabled, true);
	assert.equal(root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === "Attachment Check").disabled, true);
	const costing = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === "Costing Check");
	assert.ok(costing);
	assert.equal(costing.disabled, false);
	costing.checked = true;
	costing.dispatch("change");
	root.byText("Verify and forward", "button").click();
	document.body.querySelectorAll("button").filter((button) => button.textContent === "Verify and forward").at(-1).click();
	await flush();
	const request = fetch.calls.find((call) => call.method === ACT + "verify");
	assert.deepEqual(request.body.checkpoints, {
		price_check: true, costing_check: true, attachment_check: true,
	});
});

test("approver sees verified checkpoints read-only and approves without changing them", async () => {
	const workflow = { stage: "Pending Approval", version: 5, allowed_actions: ["approve"],
		price_check: true, costing_check: true, attachment_check: true };
	const workspace = WORKSPACE(workflow);
	workspace.body.message.payment.references = [{ reference_doctype: "Purchase Order", reference_name: "PO-1" }];
	const { document, fetch } = setup((m) => m === API + "get_payment_workspace" ? workspace
		: m === ACT + "approve" ? ok({}) : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	const approve = root.byText("Approve", "button");
	assert.equal(approve.disabled, false);
	root.byText("Review checklist", "button").click();
	assert.match(root.textContent, /All checkpoints are read-only during approval/);
	for (const label of ["Price Check", "Costing Check", "Attachment Check"]) {
		const checkbox = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === label);
		assert.ok(checkbox, `${label} is shown`);
		assert.equal(checkbox.checked, true);
		assert.equal(checkbox.disabled, true);
	}
	approve.click();
	document.body.querySelectorAll("button").filter((button) => button.textContent === "Approve").at(-1).click();
	await flush();
	const request = fetch.calls.find((call) => call.method === ACT + "approve");
	assert.equal(Object.hasOwn(request.body, "checkpoints"), false);
});

test("Administrator can change any review checkpoint and submits only the changed value", async () => {
	const workflow = { stage: "Pending Approval", version: 7, allowed_actions: ["update_checkpoints", "approve"],
		quality_check: true, quantity_check: true, price_check: true, ledger_check: true,
		no_debit_note_applied: true, attachment_check: false };
	const workspace = WORKSPACE(workflow);
	const { document, fetch } = setup((m) => m === API + "get_payment_workspace" ? workspace
		: m === ACT + "update_checkpoints" ? ok({}) : ok({}));
	const { app, root } = fakeApp(document);
	await pay.paymentPage(app, root, "PE-1");
	root.byText("Review checklist", "button").click();
	assert.match(root.textContent, /Administrator can change any applicable checkpoint/);
	const attachment = root.querySelectorAll("input").find((input) => input.getAttribute("aria-label") === "Attachment Check");
	assert.ok(attachment);
	assert.equal(attachment.disabled, false);
	const save = root.byText("Save checkpoint changes", "button");
	assert.equal(save.disabled, true);
	attachment.checked = true;
	attachment.dispatch("change");
	assert.equal(save.disabled, false);
	save.click();
	document.body.querySelectorAll("button").filter((button) => button.textContent === "Save checkpoint changes").at(-1).click();
	await flush();
	const request = fetch.calls.find((call) => call.method === ACT + "update_checkpoints");
	assert.deepEqual(request.body.checkpoints, { attachment_check: true });
});

test("draft validation and allocation totals", () => {
	const st = { company: "A", supplier: "S", mode_of_payment: "NEFT", posting_date: "2026-11-19", kind: "invoice", paid_amount: "1000",
		rows: [{ name: "PI-1", selected: true, allocated: "600", outstanding_amount: 600 }, { name: "PI-2", selected: true, allocated: "300", outstanding_amount: 400 }] };
	assert.deepEqual(pay.validateDraft(st), {});
	assert.equal(pay.allocationTotals(st.rows), 900);
	assert.match(pay.validateDraft({ ...st, rows: [{ ...st.rows[0], allocated: "700" }] }).allocations, /exceeds the outstanding/);
	assert.match(pay.validateDraft({ ...st, paid_amount: "500" }).allocations, /exceeds the payment amount/);
	assert.ok(pay.validateDraft({ ...st, rows: [] }).allocations);
	assert.deepEqual(pay.validateDraft({ ...st, kind: "advance", rows: [] }), {});
	assert.ok(pay.validateDraft({ ...st, paid_amount: "-1" }).paid_amount);
});

// ------------------------------------------------------------------ application shell
function bootDoc(document, boot) {
	const root = document.createElement("div");
	root.setAttribute("id", "sx-root");
	document.body.appendChild(root);
	const b = document.createElement("script");
	b.setAttribute("id", "sx-boot");
	b.appendChild(document.createTextNode(JSON.stringify(boot)));
	document.body.appendChild(b);
	return root;
}

test("guest: branded sign-in through Frappe's login API, then into the application", async () => {
	let reply = { status: 401, body: { message: "Invalid Login. Try again." } };
	const { document, window, fetch } = setup((m) => (m === "login" ? reply : m === API + "get_app_session" ? ok(SESSION) : null),
		{ pathname: "/payment-management/approval" });
	const root = bootDoc(document, { is_guest: true });
	const app = new appMod.App(root, appMod.readBoot(document));
	await app.start();
	assert.match(root.textContent, /Sign in/);
	assert.doesNotMatch(root.textContent, /Desk/);
	const [usr, pwd] = root.querySelectorAll("input");
	usr.value = "v@x.com";
	pwd.value = "wrong";
	root.querySelector("form").dispatch("submit");
	await flush();
	await flush();
	assert.deepEqual(fetch.calls.at(-1).body, { usr: "v@x.com", pwd: "wrong" });
	assert.match(root.textContent, /Incorrect username or password/);
	assert.equal(pwd.value, "");
	reply = { status: 200, body: { message: "Logged In", home_page: "/desk" } };
	pwd.value = "right";
	root.querySelector("form").dispatch("submit");
	await flush();
	await flush();
	assert.deepEqual(window.assigned, ["/payment-management/approval"]); // back to the requested application page, never the Desk
	assert.ok(fetch.calls.some((call) => call.url.includes(API + "get_app_session")));
});

test("guest without a SaarthiERP role is sent to Desk after signing in from the app", async () => {
	const { document, window } = setup((m) => m === "login"
		? { status: 200, body: { message: "Logged In", home_page: "/desk" } }
		: { status: 403, body: { message: { ok: false, error: { code: "ACCESS_DENIED", what: "No access." } } } },
	{ pathname: "/payment-management/overview" });
	const root = bootDoc(document, { is_guest: true });
	await new appMod.App(root, appMod.readBoot(document)).start();
	const [usr, pwd] = root.querySelectorAll("input");
	usr.value = "staff@example.invalid";
	pwd.value = "secret";
	root.querySelector("form").dispatch("submit");
	await flush();
	await flush();
	assert.deepEqual(window.assigned, ["/desk"]);
});

test("website users follow Frappe's normal landing page after signing in", async () => {
	const { document, window } = setup((m) => m === "login"
		? { status: 200, body: { message: "No App", home_page: "/my-portal" } }
		: null, { pathname: "/payment-management/overview" });
	const root = bootDoc(document, { is_guest: true });
	await new appMod.App(root, appMod.readBoot(document)).start();
	const [usr, pwd] = root.querySelectorAll("input");
	usr.value = "portal@example.invalid";
	pwd.value = "secret";
	root.querySelector("form").dispatch("submit");
	await flush();
	await flush();
	assert.deepEqual(window.assigned, ["/my-portal"]);
});

test("shell: server navigation only, route protection, not-found, and logout", async () => {
	const { document, window, fetch } = setup((m) => {
		if (m === API + "get_app_session") return ok(SESSION);
		if (m === API + "get_overview") return ok({ metrics: { count: 0, stage_counts: {}, stage_amounts: {}, totals: [], waiting_over_threshold: 0, waiting_days: 3, trend: [], primary_currency: null }, queues: [], recent: [], activity: [], people: {} });
		if (m === "logout") return ok({});
		return { status: 404, body: {} };
	});
	const root = bootDoc(document, { is_guest: false, theme: "dark" });
	const app = new appMod.App(root, appMod.readBoot(document));
	await app.start();
	const nav = root.querySelector("nav");
	assert.deepEqual(nav.querySelectorAll("a").map((a) => a.textContent), ["Overview", "Payments", "Verification Centre", "Audit Centre"]);
	assert.equal(document.documentElement.getAttribute("data-theme"), "dark");
	assert.match(root.textContent, /No volume in this period/);
	app.go("/payment-management/approval"); // not in this verifier's navigation
	await flush();
	assert.match(root.textContent, /You do not have access to this area/);
	app.go("/payment-management/no-such-page");
	await flush();
	assert.match(root.textContent, /Page not found/);
	assert.equal(window.location.pathname, "/payment-management/no-such-page");
	await app.logout();
	assert.equal(fetch.calls.at(-1).method, "logout");
	assert.equal(fetch.calls.at(-1).opts.method, "POST");
	assert.deepEqual(window.assigned.at(-1), "/payment-management");
});

test("dedicated login route signs in to overview for guest and offers switch account when signed in", async () => {
	const { document, window } = setup((m) => m === "login" ? { status: 200, body: { message: "Logged In" } }
		: m === API + "get_app_session" ? ok(SESSION) : null,
		{ pathname: "/payment-management" });
	const root = bootDoc(document, { is_guest: true });
	const app = new appMod.App(root, appMod.readBoot(document));
	await app.start();
	const [usr, pwd] = root.querySelectorAll("input");
	usr.value = "v@x.com";
	pwd.value = "secret";
	root.querySelector("form").dispatch("submit");
	await flush();
	await flush();
	assert.deepEqual(window.assigned, ["/payment-management/overview"]);

	const d2 = setup((m) => (m === API + "get_app_session" ? ok(SESSION) : { status: 404, body: {} }),
		{ pathname: "/payment-management/login" });
	const root2 = bootDoc(d2.document, { is_guest: false });
	const app2 = new appMod.App(root2, appMod.readBoot(d2.document));
	await app2.start();
	assert.match(root2.textContent, /Active Session/);
	assert.ok(root2.byText("Continue to Payment Platform", "a"));
	assert.ok(root2.byText("Sign out & switch account", "button"));
});

test("shell: a user without a SaarthiERP role sees a no-access screen; expired sessions return to sign-in", async () => {
	let mode = "denied";
	const { document } = setup((m) => mode === "denied" ? { status: 403, body: { message: { ok: false, error: { code: "ACCESS_DENIED", what: "You do not have access to SaarthiERP Payment Management." } } } } : { status: 401, body: {} });
	let root = bootDoc(document, { is_guest: false });
	await new appMod.App(root, appMod.readBoot(document)).start();
	assert.match(root.textContent, /No access to SaarthiERP/);
	mode = "expired";
	const d2 = setup(() => ({ status: 401, body: {} })).document;
	root = bootDoc(d2, { is_guest: false });
	await new appMod.App(root, appMod.readBoot(d2)).start();
	assert.match(root.textContent, /Your session has ended/);
});

test("in-app links are routed client-side; modified clicks keep browser behaviour", async () => {
	const { document, window } = setup((m) => (m === API + "get_app_session" ? ok(SESSION) : ok({ items: [], has_more: false, start: 0, limit: 20, matching: 0, metrics: { count: 0, stage_counts: {}, stage_amounts: {}, totals: [], trend: [], waiting_days: 3, waiting_over_threshold: 0 }, queues: [], recent: [], activity: [], people: {} })));
	const root = bootDoc(document, { is_guest: false });
	const app = new appMod.App(root, appMod.readBoot(document));
	await app.start();
	const link = root.querySelector("nav").querySelectorAll("a")[1];
	const e = link.dispatch("click");
	for (const fn of document.listeners.click || []) fn(e);
	await flush();
	assert.equal(window.location.pathname, "/payment-management/payments");
	const e2 = link.dispatch("click", { ctrlKey: true });
	const before = window.pushed.length;
	for (const fn of document.listeners.click || []) fn(e2);
	assert.equal(window.pushed.length, before);
});

test("bank modes need a reference; organisation-required fields are collected and validated", () => {
	const base = { company: "A", supplier: "S", mode_of_payment: "NEFT", posting_date: "2026-11-19", kind: "advance", paid_amount: "10", rows: [], extra: {} };
	const modes = [{ name: "NEFT", type: "Cash", reference_required: { A: true } }, { name: "Cash", type: "Cash", reference_required: { A: false } }];
	const specs = [{ fieldname: "brand", label: "Brand", fieldtype: "Select", options: ["A"] }];
	const e1 = pay.validateDraft(base, specs, modes);
	assert.ok(e1.reference_no && e1.reference_date);
	assert.ok(e1["extra:brand"]);
	assert.deepEqual(pay.validateDraft({ ...base, mode_of_payment: "Cash", extra: { brand: "A" } }, specs, modes), {});
});

test("new payment form renders the site's required fields and sends them", async () => {
	const ctx = ok({ companies: [{ name: "Acme Ltd", default_currency: "INR" }], modes_of_payment: [{ name: "Cash", type: "Cash" }], today: "2026-11-19",
		extra_fields: [{ fieldname: "brand", label: "Brand", fieldtype: "Select", options: ["Amba", "Other"] }], unsupported_fields: [], financial_writes_enabled: false });
	const { document, fetch } = setup((m) => (m === API + "get_creation_context" ? ctx : m === API + "create_payment" ? ok({ payment_entry: "PE-NEW" }) : ok({ items: [], invoices: [], advances: [] })));
	const { app, root } = fakeApp(document);
	await pay.newPaymentPage(app, root);
	assert.match(root.textContent, /Additional details required by your organisation/);
	assert.match(root.textContent, /Posting to accounts is disabled/);
	root.byText("Create draft payment", "button").click();
	await flush();
	assert.equal(fetch.calls.filter((c) => c.method === API + "create_payment").length, 0, "client validation stops an incomplete draft");
	assert.match(root.textContent, /Required by your organisation/);
});

test("unsupported organisation fields send the user to SaarthiERP instead of a broken form", async () => {
	const { document } = setup(() => ok({ companies: [{ name: "A" }], modes_of_payment: [], today: "2026-11-19", extra_fields: [], unsupported_fields: ["Signature"] }));
	const { app, root } = fakeApp(document);
	await pay.newPaymentPage(app, root);
	assert.match(root.textContent, /Create this payment in SaarthiERP/);
	assert.match(root.textContent, /Signature/);
});

test("no write is sent without a CSRF token", async () => {
	const { window, fetch } = setup(() => ok({}));
	window.frappe.csrf_token = "None";
	const r = await core.apiPost("x", {});
	assert.equal(r.ok, false);
	assert.equal(r.session_ended, true);
	assert.equal(fetch.calls.length, 0);
});

test("rc.3 CSP: CSRF token read from the meta tag; inline styles applied through the CSS object model", async () => {
	const { document, window, fetch } = setup(() => ok({}));
	window.frappe.csrf_token = undefined;
	const meta = document.createElement("meta");
	meta.setAttribute("id", "sx-csrf");
	meta.setAttribute("content", "META-TOKEN");
	document.documentElement.appendChild(meta);
	await core.apiPost("x", {});
	assert.equal(fetch.calls[0].opts.headers["X-Frappe-CSRF-Token"], "META-TOKEN");
	const el = core.h("div", { style: "width:10px" });
	assert.equal(el.style.cssText, "width:10px");
	assert.equal(el.getAttribute("style"), null, "no style attribute (blocked by a strict CSP)");
});


test("rc.4 D-2: the reference requirement follows the server's per-company account type, not the mode's label", () => {
	const modes = [{ name: "Bank", type: "Cash", reference_required: { A: true, B: false }, account_configured: { A: true, B: true } },
		{ name: "Petty", type: "Cash", reference_required: { A: false }, account_configured: { A: false } }];
	assert.equal(pay.referenceRequired(modes, "Bank", "A"), true);
	assert.equal(pay.referenceRequired(modes, "Bank", "B"), false);
	assert.equal(pay.referenceRequired(modes, "Bank", ""), false);
	const base = { company: "A", supplier: "S", mode_of_payment: "Bank", posting_date: "2026-11-19", kind: "advance", paid_amount: "5", rows: [], extra: {} };
	assert.ok(pay.validateDraft(base, [], modes).reference_no);
	assert.deepEqual(pay.validateDraft({ ...base, reference_no: "UTR1", reference_date: "2026-11-19" }, [], modes), {});
	assert.deepEqual(pay.validateDraft({ ...base, company: "B" }, [], modes), {});
	assert.match(pay.validateDraft({ ...base, mode_of_payment: "Petty" }, [], modes).mode_of_payment, /no default account/);
});

test("rc.4 D-2: the form marks the reference fields required when the mode changes", async () => {
	const ctx = ok({ companies: [{ name: "A", default_currency: "INR" }], today: "2026-11-19", extra_fields: [], unsupported_fields: [],
		modes_of_payment: [{ name: "Bank", type: "Cash", reference_required: { A: true }, account_configured: { A: true } },
			{ name: "Cash", type: "Cash", reference_required: { A: false }, account_configured: { A: true } }] });
	const { document } = setup((m) => (m === API + "get_creation_context" ? ctx : ok({ items: [], invoices: [], advances: [] })));
	const { app, root } = fakeApp(document);
	await pay.newPaymentPage(app, root);
	const sel = root.querySelectorAll("select").find((s) => s.querySelectorAll("option").some((o) => o.textContent === "Bank"));
	sel.value = "Bank";
	sel.dispatch("change");
	assert.match(root.textContent, /Required: this mode pays from a bank account\./);
	const refInput = root.querySelectorAll("input").find((i) => i.getAttribute("placeholder") === "Cheque / UTR number");
	assert.equal(refInput.getAttribute("aria-required"), "true");
	sel.value = "Cash";
	sel.dispatch("change");
	assert.match(root.textContent, /Not required for this mode of payment\./);
	assert.equal(refInput.getAttribute("aria-required"), null);
});

test("creator sees My drafts tab (calling list_drafts) and Edit in SaarthiERP on a draft payment", async () => {
	const creatorSession = { ...SESSION, user: "c@x.com", full_name: "Cara Creator", roles: ["SaarthiERP Payment Creator"],
		nav: [{ id: "overview", label: "Overview", section: "workspace" }, { id: "payments", label: "Payments", section: "workspace" }, { id: "new", label: "New payment", section: "workspace" }] };
	const { document, fetch } = setup((m) => {
		if (m === API + "list_payments") return ok({ items: [], has_more: false, start: 0, limit: 20, matching: 0, people: {} });
		if (m === API + "list_drafts") return ok({ items: [{ payment_entry: "PE-DRAFT-1", stage: "Draft", display_status: "Draft", version: 0,
			payment: { name: "PE-DRAFT-1", party: "SUP-1", party_name: "Supplier One", paid_amount: 500, paid_from_account_currency: "INR",
				posting_date: "2026-12-03", company: "Acme Ltd", owner: "c@x.com", modified: "2026-12-03 10:00:00" } }], has_more: false, start: 0, limit: 20 });
		return ok({});
	});
	const { app, root } = fakeApp(document, { session: creatorSession });
	await pages.listPage(app, root, "payments");
	const draftsTab = root.byText("My drafts", "button");
	assert.ok(draftsTab, "My drafts tab visible to Creator");
	draftsTab.click();
	await flush();
	assert.ok(fetch.calls.some((c) => c.method === API + "list_drafts"));
	assert.match(root.textContent, /PE-DRAFT-1/);

	const { document: d2 } = setup(() => ok({
		payment: { name: "PE-DRAFT-1", party: "SUP-1", party_name: "Supplier One", company: "Acme Ltd", posting_date: "2026-12-03",
			paid_amount: 500, paid_from_account_currency: "INR", docstatus: 0, owner: "c@x.com", references: [], deductions: [] },
		workflow: { stage: "Draft", display_status: "Draft", version: 0, cycle: 0, allowed_actions: ["submit_for_verification"] },
		events: [], supplier: null, supplier_history: [], open_items: { invoices: [], advances: [] }, procurement: [], attachments: [],
		people: {}, financial_writes_enabled: false, desk_url: "/desk/payment-entry/PE-DRAFT-1",
	}));
	const { app: app2, root: root2 } = fakeApp(d2, { session: creatorSession });
	await pay.paymentPage(app2, root2, "PE-DRAFT-1");
	assert.ok(root2.byText("Edit in SaarthiERP", "a"), "Edit in SaarthiERP shown on creator's draft");
});

test("extra Link field with has_more uses searchable combobox via search_extra_link", async () => {
	const ctx = ok({ companies: [{ name: "Acme Ltd", default_currency: "INR" }], modes_of_payment: [{ name: "Cash", type: "Cash" }], today: "2026-12-03",
		extra_fields: [{ fieldname: "brand", label: "Brand", fieldtype: "Link", link_doctype: "Brand", choices: ["Brand A"], has_more: true }],
		unsupported_fields: [], financial_writes_enabled: false });
	const { document, fetch } = setup((m) => (m === API + "get_creation_context" ? ctx : m === API + "search_extra_link" ? ok({ items: ["Zebra Brand"] }) : ok({ items: [], invoices: [], advances: [] })));
	const { app, root } = fakeApp(document);
	await pay.newPaymentPage(app, root);
	const brandIn = root.querySelectorAll("input").find((i) => i.getAttribute("placeholder") === "Search Brand…");
	assert.ok(brandIn, "searchable Link input rendered when has_more is true");
	brandIn.value = "Zebra";
	brandIn.dispatch("input");
	await new Promise((r) => setTimeout(r, 300));
	assert.ok(fetch.calls.some((c) => c.method === API + "search_extra_link" && c.params.fieldname === "brand" && c.params.query === "Zebra"));
	const opt = root.byText("Zebra Brand", "button");
	assert.ok(opt);
	opt.click();
	assert.equal(brandIn.value, "Zebra Brand");
});

test("payment print and ledger actions are available only after approval", async () => {
	const base1 = WORKSPACE({ stage: "Pending Verification", allowed_actions: ["verify"] });
	base1.body.message.can_print = false;
	base1.body.message.default_print_format = "SARASWAT";
	const { document: d1 } = setup(() => base1);
	const { app: a1, root: r1 } = fakeApp(d1);
	await pay.paymentPage(a1, r1, "PE-1");
	assert.equal(r1.byText("Print", "button"), null);

	const base2 = WORKSPACE({ stage: "Pending Approval", allowed_actions: ["approve"] });
	base2.body.message.can_print = true;
	base2.body.message.default_print_format = "SARASWAT CO-OPERATIVE BANK";
	base2.body.message.print_formats = ["Standard", "SARASWAT CO-OPERATIVE BANK"];
	const { document: d2 } = setup(() => base2);
	const { app: a2, root: r2 } = fakeApp(d2);
	await pay.paymentPage(a2, r2, "PE-1");
	assert.equal(r2.byText("Print", "button"), null, "approval-pending payments cannot be printed");
	assert.equal(r2.byText("Supplier Ledger", "button"), null);
	assert.equal(r2.byText("General Ledger", "button"), null);

	const base3 = WORKSPACE({ stage: "Approved", allowed_actions: [] });
	base3.body.message.can_print = true;
	base3.body.message.default_print_format = "SARASWAT CO-OPERATIVE BANK";
	base3.body.message.print_formats = ["Standard", "SARASWAT CO-OPERATIVE BANK"];
	const { document: d3 } = setup(() => base3);
	const { app: a3, root: r3 } = fakeApp(d3);
	await pay.paymentPage(a3, r3, "PE-1");
	const printBtn = r3.byText("Print", "button");
	assert.ok(printBtn, "Print button shown after payment approval");
	printBtn.click();
	const frame = d3.body.querySelector("iframe");
	assert.ok(frame, "print preview iframe opened inside panel modal");
	assert.match(frame.getAttribute("src"), /\/printview\?/);
	assert.match(frame.getAttribute("src"), /SARASWAT\+CO-OPERATIVE\+BANK|SARASWAT%20CO-OPERATIVE%20BANK/);
});

test("new payment page shows debit notes and paged purchase orders for advances", async () => {
	const ctx = ok({ companies: [{ name: "Acme Ltd", default_currency: "INR" }], modes_of_payment: [{ name: "Cash", type: "Cash" }], today: "2026-12-07",
		extra_fields: [], unsupported_fields: [], favouring_name: { fieldname: "favouring_name", label: "Favouring Name", required: false },
		financial_writes_enabled: false });
	const openItems = ok({
		invoices: [], advances: [],
		debit_notes: [{ name: "DN-001", posting_date: "2026-11-25", grand_total: -50, outstanding_amount: -25, currency: "INR", return_against: "PI-000" }],
		paid_invoices: [
			{ name: "PI-001", bill_no: "INV-99", invoice_date: "2026-11-01", paid_date: "2026-11-20", payment_entry: "PE-009", grand_total: 12000, currency: "INR", aging_days: 19 },
		],
	});
	const { document, fetch } = setup((m, o, p) => (m === API + "get_creation_context" ? ctx
		: m === API + "create_payment" ? ok({ payment_entry: "PE-PO-001" })
		: m === API + "search_suppliers" ? ok({ items: [{ name: "SUP-1", supplier_name: "Alpha Sup" }] })
			: m === API + "get_supplier_open_items" ? ok({ ...openItems.body.message,
				purchase_orders: p.include_purchase_orders ? (p.purchase_order_start === "0" ? [{ name: "PO-001", transaction_date: "2026-11-20", grand_total: 500, outstanding_amount: 500, currency: "INR", status: "To Receive and Bill" }] : [{ name: "PO-002", transaction_date: "2026-11-21", grand_total: 250, outstanding_amount: 250, currency: "INR", status: "To Receive" }]) : [],
				purchase_orders_has_more: p.include_purchase_orders === "1" && p.purchase_order_start === "0",
				purchase_orders_available: p.include_purchase_orders === "1" })
				: ok({})));
	const { app, root } = fakeApp(document);
	await pay.newPaymentPage(app, root);
	const supInput = root.querySelectorAll("input").find((i) => i.getAttribute("placeholder") === "Search supplier by name or ID");
	supInput.dispatch("focus");
	await new Promise((r) => setTimeout(r, 350));
	root.querySelectorAll("button").find((b) => b.textContent.includes("Alpha Sup")).click();
	await flush();
	const favouringName = root.querySelectorAll("input").find((i) => i.getAttribute("placeholder") === "Favouring Name");
	assert.ok(favouringName);
	assert.equal(favouringName.value, "Alpha Sup");
	favouringName.value = "Alpha Payee";
	favouringName.dispatch("input");
	assert.match(root.textContent, /Previous 5 paid invoices & aging/);
	assert.match(root.textContent, /PI-001/);
	assert.match(root.textContent, /19 days/);
	assert.match(root.textContent, /DN-001/);
	assert.match(root.textContent, /-₹50\.00/);
	assert.match(root.textContent, /not selectable as payment allocations/);
	root.byText("Advance / deposit", "button").click();
	await flush();
	assert.match(root.textContent, /PO-001/);
	assert.ok(fetch.calls.some((c) => c.method === API + "get_supplier_open_items" && c.params.include_purchase_orders === "1"));
	root.byText("Load more purchase orders", "button").click();
	await flush();
	assert.match(root.textContent, /PO-002/);
	assert.equal(root.byText("Load more purchase orders", "button"), null);
	for (const name of ["PO-001", "PO-002"]) {
		const checkbox = root.querySelectorAll("input").find((i) => i.getAttribute("aria-label") === "Advance against " + name);
		assert.ok(checkbox, `${name} can be selected`);
		checkbox.checked = true;
		checkbox.dispatch("change");
	}
	const mode = root.querySelectorAll("select")[1];
	mode.value = "Cash";
	mode.dispatch("change");
	const amount = root.querySelectorAll("input").find((i) => i.getAttribute("placeholder") === "0.00");
	amount.value = "750";
	amount.dispatch("input");
	root.byText("Create draft payment", "button").click();
	await flush();
	const createCall = fetch.calls.find((c) => c.method === API + "create_payment");
	assert.equal(createCall.body.data.favouring_name, "Alpha Payee");
	assert.deepEqual(createCall.body.data.purchase_order_allocations, [
		{ purchase_order: "PO-001", allocated_amount: 500 },
		{ purchase_order: "PO-002", allocated_amount: 250 },
	]);
});

test("settings page lets Administrator set default print format", async () => {
	const { document, fetch } = setup((m) => {
		if (m === API + "get_settings") return ok({ settings: [{ label: "Default print format", value: "Standard" }], print_config: { default_print_format: "Standard", print_formats: ["Standard", "Payment entry"], can_edit: true } });
		if (m === API + "set_default_print_format") return ok({ default_print_format: "Payment entry", print_formats: ["Standard", "Payment entry"] });
		return ok({});
	});
	const { app, root } = fakeApp(document);
	await pages.settingsPage(app, root);
	const sel = root.querySelector("select");
	assert.ok(sel);
	sel.value = "Payment entry";
	root.byText("Save print format", "button").click();
	await flush();
	assert.ok(fetch.calls.some((c) => c.method === API + "set_default_print_format" && c.body.print_format === "Payment entry"));
});
