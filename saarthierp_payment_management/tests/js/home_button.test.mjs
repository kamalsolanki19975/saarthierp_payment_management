// Node test of the Desk home "Payment Management" button bundle against a minimal stub Desk DOM.
// Simulated (no browser, no Frappe): proves the script's own logic only. Real browser check: IT-44b (pending).
// Run: node --test saarthierp_payment_management/tests/js/home_button.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const BUNDLE = fileURLToPath(new URL("../../public/js/saarthierp_payment_management_home.bundle.js", import.meta.url));
const SOURCE = readFileSync(BUNDLE, "utf8");

class El {
	constructor(tag, doc) {
		this.tag = tag;
		this.doc = doc;
		this.attrs = {};
		this.children = [];
		this.listeners = {};
		this.parent = null;
		this.className = "";
		this.textContent = "";
		this.id = "";
	}
	setAttribute(k, v) {
		this.attrs[k] = String(v);
		if (k === "id") this.id = String(v);
	}
	getAttribute(k) {
		return this.attrs[k];
	}
	appendChild(c) {
		c.parent = this;
		this.children.push(c);
		if (c.id) this.doc.ids[c.id] = c;
		return c;
	}
	insertBefore(c, ref) {
		c.parent = this;
		const i = ref ? this.children.indexOf(ref) : -1;
		if (i < 0) this.children.push(c);
		else this.children.splice(i, 0, c);
		return c;
	}
	get firstChild() {
		return this.children[0] || null;
	}
	addEventListener(ev, fn) {
		(this.listeners[ev] = this.listeners[ev] || []).push(fn);
	}
	remove() {
		if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this);
		if (this.id) delete this.doc.ids[this.id];
	}
	all() {
		return [this, ...this.children.flatMap((c) => (c.all ? c.all() : [c]))];
	}
}

function world({ boot, route = [], slot = true, home_page = "home" } = {}) {
	const doc = { ids: {}, readyState: "complete" };
	doc.head = new El("head", doc);
	doc.body = new El("body", doc);
	doc.createElement = (t) => new El(t, doc);
	doc.createElementNS = (ns, t) => new El(t, doc);
	doc.getElementById = (id) => doc.ids[id] || null;
	doc.addEventListener = () => {};
	const actions = new El("div", doc);
	const page = new El("div", doc);
	page.querySelector = (sel) => {
		if (sel === "[data-sepm-home]") return page.buttons()[0] || null;
		if (sel === ".page-head .page-actions") return slot ? actions : null;
		return null;
	};
	page.buttons = () => actions.all().concat(doc.body.all()).filter((e) => e.attrs && e.attrs["data-sepm-home"]);
	const routes = [];
	const frappe = {
		boot: { home_page, ...(boot ? { saarthierp_payment_management: boot } : {}) },
		get_route: () => route,
		container: { page },
		set_route: (...a) => routes.push(a),
		router: { on: () => {} },
	};
	const assigned = [];
	const sandbox = { window: { location: { assign: (u) => assigned.push(u) } }, document: doc, setTimeout: () => 0, clearTimeout: () => {}, console };
	sandbox.window.frappe = frappe;
	sandbox.frappe = frappe;
	vm.createContext(sandbox);
	vm.runInContext(SOURCE, sandbox);
	return { api: sandbox.window.saarthierp_payment_management_home, page, actions, doc, routes, frappe, assigned };
}

const ENTRY = { route: "/payment-management", page: "payment-management", label: "SaarthiERP Payments" };

test("no boot flag: no button", () => {
	const w = world({});
	assert.equal(w.page.buttons().length, 0);
});

test("authorised user on Desk home: exactly one button, in the page actions", () => {
	const w = world({ boot: ENTRY });
	assert.equal(w.page.buttons().length, 1);
	const btn = w.page.buttons()[0];
	assert.equal(btn.href, "/payment-management");
	assert.equal(btn.children.find((c) => c.tag === "span").textContent, "SaarthiERP Payments");
	w.api.sync();
	w.api.sync();
	assert.equal(w.page.buttons().length, 1, "repeated route changes never duplicate the button");
});

test("not on the home page: no button", () => {
	const w = world({ boot: ENTRY, route: ["List", "Payment Entry"] });
	assert.equal(w.page.buttons().length, 0);
});

test("tampered boot entry pointing elsewhere is ignored", () => {
	const w = world({ boot: { ...ENTRY, route: "https://evil.example/" } });
	assert.equal(w.page.buttons().length, 0);
});

test("click opens the independent SaarthiERP application in the same tab", () => {
	const w = world({ boot: ENTRY });
	const btn = w.page.buttons()[0];
	let prevented = false;
	btn.listeners.click[0]({ button: 0, preventDefault: () => (prevented = true) });
	assert.equal(prevented, true);
	assert.deepEqual(w.assigned, ["/payment-management"]);
	assert.deepEqual(w.routes, [], "the Desk router is not used");
});

test("ctrl/cmd click keeps the browser's own new-tab behaviour", () => {
	const w = world({ boot: ENTRY });
	const btn = w.page.buttons()[0];
	let prevented = false;
	btn.listeners.click[0]({ button: 0, ctrlKey: true, preventDefault: () => (prevented = true) });
	assert.equal(prevented, false);
	assert.deepEqual(w.routes, []);
});

test("label is inserted as text, never HTML", () => {
	const w = world({ boot: { ...ENTRY, label: "<img src=x onerror=alert(1)>" } });
	const span = w.page.buttons()[0].children.find((c) => c.tag === "span");
	assert.equal(span.textContent, "<img src=x onerror=alert(1)>");
	assert.ok(!SOURCE.includes("innerHTML"));
});
