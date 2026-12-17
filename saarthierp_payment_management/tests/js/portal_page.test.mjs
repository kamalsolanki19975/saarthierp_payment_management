// Node behavioural tests of the Payment Management portal page script against a stub Desk + DOM.
// SIMULATED: no browser, no Frappe. Proves the script's own rendering / request logic only (Phase 2.0, P20-F1/F2).
// Run: node --test saarthierp_payment_management/tests/js/portal_page.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const PAGE = fileURLToPath(
	new URL("../../saarthierp_payment_management/page/payment_management/payment_management.js", import.meta.url)
);
const SOURCE = readFileSync(PAGE, "utf8");

class Node_ {
	constructor() {
		this.parent = null;
	}
}
class Text_ extends Node_ {
	constructor(text) {
		super();
		this.data = String(text);
	}
	get textContent() {
		return this.data;
	}
}
class El extends Node_ {
	constructor(tag) {
		super();
		this.tag = tag;
		this.attrs = {};
		this.children = [];
		this.listeners = {};
	}
	setAttribute(k, v) {
		this.attrs[k] = String(v);
	}
	append(...nodes) {
		for (const n of nodes) this.appendChild(n instanceof Node_ ? n : new Text_(n));
	}
	appendChild(n) {
		n.parent = this;
		this.children.push(n);
		return n;
	}
	removeChild(n) {
		this.children = this.children.filter((c) => c !== n);
	}
	insertBefore(n, ref) {
		n.parent = this;
		const i = this.children.indexOf(ref);
		if (i < 0) this.children.push(n);
		else this.children.splice(i, 0, n);
		return n;
	}
	remove() {
		if (this.parent) this.parent.removeChild(this);
	}
	get firstChild() {
		return this.children[0] || null;
	}
	addEventListener(ev, fn) {
		(this.listeners[ev] = this.listeners[ev] || []).push(fn);
	}
	get textContent() {
		return this.children.map((c) => c.textContent).join("");
	}
	all() {
		return [this, ...this.children.filter((c) => c instanceof El).flatMap((c) => c.all())];
	}
	find(tag) {
		return this.all().filter((e) => e.tag === tag);
	}
}

function world(responses, { route = ["payment-management"], crypto = globalThis.crypto } = {}) {
	const requests = [];
	const assigned = [];
	const prompts = [];
	const document = { createElement: (t) => new El(t), createTextNode: (t) => new Text_(t) };
	const page = {
		body: new El("div"),
		secondary: null,
		set_secondary_action(label, fn) {
			this.secondary = { label, fn };
		},
		wrapper: { find: () => ({ addClass() {} }) },
	};
	const frappe = {
		pages: { "payment-management": {} },
		ui: { make_app_page: () => page },
		get_route: () => route,
		set_route: (...parts) => {
			route = parts;
		},
		csrf_token: "CSRF-TOKEN-1",
		datetime: { str_to_user: (v) => `D(${v})` },
		utils: { escape_html: (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`) },
		msgprint: (m) => prompts.push(["msgprint", m]),
		show_alert: (m) => prompts.push(["alert", m]),
		prompt: (fields, cb, title) => prompts.push(["prompt", fields, cb, title]),
		confirm: (msg, cb) => prompts.push(["confirm", msg, cb]),
	};
	async function fetch(url, opts = {}) {
		requests.push({ url, opts });
		const path = url.split("?")[0].replace("/api/method/", "");
		const r = typeof responses === "function" ? responses(path, opts) : responses[path];
		if (r === undefined) return { status: 404, ok: false, json: async () => ({}) };
		const json = r.html ? async () => { throw new SyntaxError("Unexpected token '<'"); } : async () => r.body;
		return { status: r.status || 200, ok: (r.status || 200) < 400, json };
	}
	const $ = (el) => ({
		empty() {
			el.children = [];
			return this;
		},
		append(x) {
			el.appendChild(x);
			return this;
		},
	});
	const sandbox = {
		frappe,
		__: (s) => s,
		format_currency: (a, c) => `${c} ${a}`,
		document,
		Node: Node_,
		$,
		fetch,
		URLSearchParams,
		encodeURIComponent,
		console,
		crypto,
		window: { location: { assign: (u) => assigned.push(u), pathname: "/desk/payment-management" }, crypto },
	};
	vm.createContext(sandbox);
	vm.runInContext(SOURCE, sandbox);
	const wrapper = {};
	frappe.pages["payment-management"].on_page_load(wrapper);
	return { portal: wrapper.sepm, page, requests, assigned, prompts, text: () => page.body.textContent };
}

const ok = (body) => ({ body: { message: { ok: true, ...body } } });
const CONTEXT = ok({
	views: [
		{ id: "dashboard", label: "Dashboard" },
		{ id: "verification", label: "Verification" },
	],
	payment_access: true,
	financial_writes_enabled: false,
	new_payment_route: "/desk/payment-entry/new",
});
const API = "saarthierp_payment_management.portal.";

test("Back to Home is registered and returns to /desk in this tab", () => {
	const w = world({});
	assert.equal(w.page.secondary.label, "Back to Home");
	w.page.secondary.fn();
	assert.deepEqual(w.assigned, ["/desk"]);
});

test("access denied renders the safe message, no navigation, a Back to Home button", async () => {
	const w = world({
		[API + "get_portal_context"]: {
			status: 403,
			body: { message: { ok: false, error: { code: "ACCESS_DENIED", what: "You do not have access." } } },
		},
	});
	await w.portal.show_from_route();
	assert.match(w.text(), /Access denied/);
	assert.equal(w.portal.nav.children.length, 0);
	assert.ok(w.page.body.find("button").some((b) => b.textContent === "Back to Home"));
});

test("session ended: sign-in link with redirect, nothing else rendered", async () => {
	const w = world((path) =>
		path === "frappe.auth.get_logged_user" ? { status: 403, body: {} } : { status: 403, body: { exc_type: "PermissionError" } }
	);
	await w.portal.show_from_route();
	assert.match(w.text(), /Your session has ended/);
	const link = w.page.body.find("a")[0];
	assert.equal(link.attrs.href, "/login?redirect-to=%2Fdesk%2Fpayment-management");
});

test("malformed successful context (no views) renders an error instead of throwing", async () => {
	const w = world({ [API + "get_portal_context"]: ok({}) });
	await w.portal.show_from_route();
	assert.match(w.text(), /unexpected response/);
});

test("malformed list / dashboard / payment / roles responses render an error instead of throwing", async () => {
	for (const [path, body, call] of [
		["list_payments", ok({}), (p) => p.show_list("verification", 0)],
		["get_dashboard", ok({ sections: [{ title: "x" }] }), (p) => p.show_dashboard()],
		["get_payment", ok({ payment: { name: "PE-1" } }), (p) => p.show_payment("verification", "PE-1")],
		["get_role_overview", ok({ roles: [{ role: "R" }] }), (p) => p.show_roles()],
		["list_my_payments", ok({ items: "nope" }), (p) => p.show_create()],
	]) {
		const w = world({ [API + "get_portal_context"]: CONTEXT, [API + path]: body });
		await w.portal.show_from_route();
		await call(w.portal);
		assert.match(w.text(), /unexpected response/, path);
	}
});

test("server text is rendered as text only (no element is created from payload strings)", async () => {
	const evil = '<img src=x onerror="alert(1)">';
	const w = world({
		[API + "get_portal_context"]: CONTEXT,
		[API + "get_dashboard"]: ok({
			sections: [
				{
					key: "verification",
					title: "Waiting",
					has_more: false,
					items: [{ payment_entry: evil, display_status: evil, payment: { party_name: evil, paid_amount: 1 } }],
				},
			],
		}),
	});
	await w.portal.show_from_route();
	assert.ok(w.text().includes(evil));
	assert.equal(w.page.body.find("img").length, 0);
});

test("only same-origin /desk/ paths become link targets", async () => {
	const payment = (desk_url) =>
		ok({
			payment: { name: "PE-1", references: [], deductions: [] },
			workflow: { stage: "Pending Verification", version: 3, allowed_actions: [] },
			events: [],
			supplier: null,
			desk_url,
		});
	for (const [url, allowed] of [
		["/desk/payment-entry/PE-1", true],
		["javascript:alert(1)", false],
		["https://evil.example/", false],
		["//evil.example/x", false],
		[undefined, false],
	]) {
		const w = world({ [API + "get_portal_context"]: CONTEXT, [API + "get_payment"]: payment(url) });
		await w.portal.show_from_route();
		await w.portal.show_payment("verification", "PE-1");
		const hrefs = w.page.body.find("a").map((a) => a.attrs.href);
		assert.equal(hrefs.includes(url), allowed, String(url));
		for (const h of hrefs) assert.ok(h.startsWith("/desk/") && !h.startsWith("//"), h);
	}
});

test("actions POST to the real endpoints with CSRF token, expected version and an idempotency key", async () => {
	const w = world({
		[API + "get_portal_context"]: CONTEXT,
		[API + "get_payment"]: ok({
			payment: { name: "PE-1", references: [], deductions: [] },
			workflow: { stage: "Pending Verification", version: 3, allowed_actions: ["verify", "return"] },
			events: [],
			supplier: null,
			desk_url: "/desk/payment-entry/PE-1",
		}),
		"saarthierp_payment_management.api.return_to_creator": ok({}),
	});
	await w.portal.show_from_route();
	await w.portal.show_payment("verification", "PE-1");
	const ret = w.page.body.find("button").find((b) => b.textContent === "Return to creator");
	ret.listeners.click[0]({ currentTarget: ret });
	const [, fields, callback] = w.prompts.find((p) => p[0] === "prompt");
	assert.equal(fields[0].fieldname, "reason");
	await callback({ reason: "Wrong supplier bank account" });
	const post = w.requests.find((r) => r.opts.method === "POST");
	assert.equal(post.url, "/api/method/saarthierp_payment_management.api.return_to_creator");
	assert.equal(post.opts.headers["X-Frappe-CSRF-Token"], "CSRF-TOKEN-1");
	const body = JSON.parse(post.opts.body);
	assert.equal(body.expected_version, 3);
	assert.equal(body.reason, "Wrong supplier bank account");
	assert.match(body.idempotency_key, /^[A-Za-z0-9_-]{16,64}$/);
});

test("creator sets only price and attachment checkpoints for invoice and order payments", async () => {
	const w = world({
		[API + "get_portal_context"]: CONTEXT,
		[API + "get_payment"]: ok({
			payment: {
				name: "PE-1",
				references: [
					{ reference_doctype: "Purchase Invoice", reference_name: "PI-1" },
					{ reference_doctype: "Purchase Order", reference_name: "PO-1" },
				],
				deductions: [],
			},
			workflow: { stage: "Draft", version: 0, allowed_actions: ["submit_for_verification"] },
			events: [],
			supplier: null,
			desk_url: "/desk/payment-entry/PE-1",
		}),
		"saarthierp_payment_management.api.submit_for_verification": ok({}),
	});
	await w.portal.show_from_route();
	await w.portal.show_payment("create", "PE-1");
	const submit = w.page.body.find("button").find((b) => b.textContent === "Submit for verification");
	submit.listeners.click[0]({ currentTarget: submit });
	const [, fields, callback] = w.prompts.find((p) => p[0] === "prompt");
	assert.deepEqual(Array.from(fields, (f) => f.fieldname), ["price_check", "attachment_check"]);
	await callback(Object.fromEntries(fields.map((f) => [f.fieldname, true])));
	const post = w.requests.find((r) => r.opts.method === "POST");
	assert.equal(post.url, "/api/method/saarthierp_payment_management.api.submit_for_verification");
	assert.deepEqual(JSON.parse(post.opts.body).checkpoints, { price_check: true, attachment_check: true });
});

test("verifier is prompted only for remaining invoice and order checkpoints", async () => {
	const w = world({
		[API + "get_portal_context"]: CONTEXT,
		[API + "get_payment"]: ok({
			payment: {
				name: "PE-1",
				references: [
					{ reference_doctype: "Purchase Invoice", reference_name: "PI-1" },
					{ reference_doctype: "Purchase Order", reference_name: "PO-1" },
				],
				deductions: [],
			},
			workflow: { stage: "Pending Verification", version: 1, allowed_actions: ["verify"],
				price_check: true, attachment_check: true },
			events: [],
			supplier: null,
			desk_url: "/desk/payment-entry/PE-1",
		}),
		"saarthierp_payment_management.api.verify": ok({}),
	});
	await w.portal.show_from_route();
	await w.portal.show_payment("verification", "PE-1");
	const btn = w.page.body.find("button").find((b) => b.textContent === "Verify");
	btn.listeners.click[0]({ currentTarget: btn });
	const [, fields, callback] = w.prompts.find((p) => p[0] === "prompt");
	assert.deepEqual(Array.from(fields, (f) => f.fieldname), [
		"comment", "quality_check", "quantity_check", "ledger_check", "no_debit_note_applied", "costing_check",
	]);
	await callback(Object.fromEntries(fields.map((f) => [f.fieldname, f.fieldname === "comment" ? "Verified" : true])));
	const post = w.requests.find((r) => r.opts.method === "POST");
	assert.equal(post.url, "/api/method/saarthierp_payment_management.api.verify");
	assert.deepEqual(JSON.parse(post.opts.body).checkpoints, {
		price_check: true, attachment_check: true,
		quality_check: true, quantity_check: true, ledger_check: true, no_debit_note_applied: true, costing_check: true,
	});
});

// Final review F-01 (Medium): crypto.randomUUID exists only in secure contexts (HTTPS / localhost). On a plain-HTTP site
// the old fallback (Date.now() + Math.random()) produced a key containing "." that the server rejects, so every action
// failed. Every generated key must match the server's format [A-Za-z0-9_-]{16,64} (rules.check_idempotency_key).
test("idempotency keys are valid without crypto.randomUUID (non-secure context) and are unique", async () => {
	const KEY = /^[A-Za-z0-9_-]{16,64}$/;
	const webCrypto = globalThis.crypto ?? (await import("node:crypto")).webcrypto;
	const nonSecure = { getRandomValues: (a) => webCrypto.getRandomValues(a) }; // no randomUUID
	for (const [label, c] of [["secure", webCrypto], ["non-secure", nonSecure], ["no crypto", undefined]]) {
		const w = world(
			{
				[API + "get_portal_context"]: CONTEXT,
				[API + "get_payment"]: ok({
					payment: { name: "PE-1", references: [], deductions: [] },
					workflow: { stage: "Pending Verification", version: 1, allowed_actions: ["verify"] },
					events: [],
					supplier: null,
					desk_url: "/desk/payment-entry/PE-1",
				}),
				"saarthierp_payment_management.api.verify": ok({}),
			},
			{ crypto: c }
		);
		const keys = [];
		for (let i = 0; i < 3; i++) {
			await w.portal.show_payment("verification", "PE-1");
			const btn = w.page.body.find("button").find((b) => b.textContent === "Verify");
			btn.listeners.click[0]({ currentTarget: btn });
			const prompt = w.prompts.filter((p) => p[0] === "prompt").pop();
			await prompt[2]({});
			const post = w.requests.filter((r) => r.opts.method === "POST").pop();
			keys.push(JSON.parse(post.opts.body).idempotency_key);
		}
		for (const k of keys) assert.match(k, KEY, `${label}: ${k}`);
		assert.equal(new Set(keys).size, keys.length, `${label}: keys must be unique`);
	}
});

// Final review F-03: long audit histories are paged; "Show more history" loads later events through the existing GET
// endpoint (event-time company visibility enforced there) and disappears when the last page is reached.
test("audit history loads further pages and stops at the end", async () => {
	const first = Array.from({ length: 200 }, (_, i) => ({ event_type: "verify", actor: `u${i}`, event_time: i }));
	const second = [{ event_type: "approve", actor: "latest@x", event_time: 999 }];
	const w = world((path, opts) => {
		if (path === API + "get_portal_context") return CONTEXT;
		if (path === API + "get_payment")
			return ok({
				payment: { name: "PE-1", references: [], deductions: [] },
				workflow: { stage: "Approved", version: 4, allowed_actions: [] },
				events: first,
				events_has_more: true,
				events_next_start: 200,
				supplier: null,
				desk_url: "/desk/payment-entry/PE-1",
			});
		if (path === "saarthierp_payment_management.api.get_audit_history") return ok({ events: second });
	});
	await w.portal.show_from_route();
	await w.portal.show_payment("verification", "PE-1");
	assert.ok(!w.text().includes("latest@x"));
	const more = w.page.body.find("button").find((b) => b.textContent === "Show more history");
	assert.ok(more, "load-more button shown");
	await more.listeners.click[0]();
	const get = w.requests.find((r) => r.url.includes("api.get_audit_history"));
	assert.match(get.url, /start=200/);
	assert.match(get.url, /payment_entry=PE-1/);
	assert.ok(w.text().includes("latest@x"), "newest event now visible");
	assert.ok(!w.page.body.find("button").some((b) => b.textContent === "Show more history"), "button removed at the end");
});

test("no load-more button when the server reports no further events", async () => {
	const w = world({
		[API + "get_portal_context"]: CONTEXT,
		[API + "get_payment"]: ok({
			payment: { name: "PE-1", references: [], deductions: [] },
			workflow: { stage: "Approved", version: 4, allowed_actions: [] },
			events: [{ event_type: "verify", actor: "u1" }],
			events_has_more: false,
			events_next_start: null,
			supplier: null,
			desk_url: "/desk/payment-entry/PE-1",
		}),
	});
	await w.portal.show_from_route();
	await w.portal.show_payment("verification", "PE-1");
	assert.ok(!w.page.body.find("button").some((b) => b.textContent === "Show more history"));
});


// Final closure F-05: when an action's response is lost or is not a structured workflow answer (network failure, a
// proxy or server error after the action was committed), the page must not say "Not done": it says the result is
// not confirmed and reloads the payment so the current status is shown. Refusals with a structured answer still
// say "Not done".
for (const [label, failure] of [
	["network failure", "throw"],
	["HTTP 500 without a workflow answer", { status: 500, body: { exc_type: "ConnectionError" } }],
	["HTTP 502 from a proxy (HTML, not JSON)", { status: 502, html: true }],
	["HTTP 500 with a JSON null body", { status: 500, body: null }],
]) {
	test(`unknown action outcome (${label}) is reported as not confirmed and the payment is reloaded`, async () => {
		let loads = 0;
		const w = world((path) => {
			if (path === API + "get_portal_context") return CONTEXT;
			if (path === API + "get_payment") {
				loads += 1;
				return ok({
					payment: { name: "PE-1", references: [], deductions: [] },
					workflow: { stage: "Pending Approval", version: 5, allowed_actions: ["approve"] },
					events: [], supplier: null, desk_url: "/desk/payment-entry/PE-1",
				});
			}
			if (path === "saarthierp_payment_management.api.approve") {
				if (failure === "throw") throw new TypeError("Failed to fetch");
				return failure;
			}
			return undefined;
		});
		await w.portal.show_from_route();
		await w.portal.show_payment("approval", "PE-1");
		const before = loads;
		const btn = w.page.body.find("button").find((b) => b.textContent === "Approve");
		btn.listeners.click[0]({ currentTarget: btn });
		const [, , callback] = w.prompts.find((p) => p[0] === "prompt");
		await callback({});
		const msg = w.prompts.filter((p) => p[0] === "msgprint").map((p) => p[1]);
		assert.equal(msg.length, 1);
		assert.equal(msg[0].title, "Result not confirmed");
		assert.notEqual(msg[0].title, "Not done");
		assert.ok(!w.prompts.some((p) => p[0] === "alert"));  // no "Done" either
		assert.ok(loads > before, "payment reloaded to show the current status");
	});
}

test("a structured refusal is still reported as not done", async () => {
	const w = world({
		[API + "get_portal_context"]: CONTEXT,
		[API + "get_payment"]: ok({
			payment: { name: "PE-1", references: [], deductions: [] },
			workflow: { stage: "Pending Approval", version: 5, allowed_actions: ["approve"] },
			events: [], supplier: null, desk_url: "/desk/payment-entry/PE-1",
		}),
		"saarthierp_payment_management.api.approve": { status: 409, body: { message: { ok: false, error: { code: "VERSION_CONFLICT", what: "This payment changed after you opened it." } } } },
	});
	await w.portal.show_from_route();
	await w.portal.show_payment("approval", "PE-1");
	const btn = w.page.body.find("button").find((b) => b.textContent === "Approve");
	btn.listeners.click[0]({ currentTarget: btn });
	const [, , callback] = w.prompts.find((p) => p[0] === "prompt");
	await callback({});
	const msg = w.prompts.filter((p) => p[0] === "msgprint").map((p) => p[1]);
	assert.equal(msg[0].title, "Not done");
});
