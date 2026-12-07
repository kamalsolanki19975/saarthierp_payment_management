// Minimal DOM for SaarthiERP application tests (Node, no browser). Supports what the application uses: elements,
// text nodes, attributes, classes via the class attribute, events with bubbling, simple selectors.
// This SIMULATES a browser; it is not a browser test.

export class Node_ {
	constructor() {
		this.parentNode = null;
		this.childNodes = [];
	}
	get firstChild() {
		return this.childNodes[0] || null;
	}
	get children() {
		return this.childNodes.filter((c) => c instanceof El);
	}
	appendChild(c) {
		if (c.parentNode) c.parentNode.removeChild(c);
		c.parentNode = this;
		this.childNodes.push(c);
		return c;
	}
	removeChild(c) {
		const i = this.childNodes.indexOf(c);
		if (i >= 0) this.childNodes.splice(i, 1);
		c.parentNode = null;
		return c;
	}
	replaceChild(n, old) {
		const i = this.childNodes.indexOf(old);
		if (n.parentNode) n.parentNode.removeChild(n);
		this.childNodes[i] = n;
		n.parentNode = this;
		old.parentNode = null;
		return old;
	}
	insertBefore(n, ref) {
		if (n.parentNode) n.parentNode.removeChild(n);
		const i = ref ? this.childNodes.indexOf(ref) : -1;
		n.parentNode = this;
		if (i < 0) this.childNodes.push(n);
		else this.childNodes.splice(i, 0, n);
		return n;
	}
	contains(n) {
		for (let x = n; x; x = x.parentNode) if (x === this) return true;
		return false;
	}
	get textContent() {
		return this.childNodes.map((c) => c.textContent).join("");
	}
}

export class Text_ extends Node_ {
	constructor(t) {
		super();
		this.data = String(t);
		this.nodeType = 3;
	}
	get textContent() {
		return this.data;
	}
}

export class El extends Node_ {
	constructor(tag, doc) {
		super();
		this.tagName = tag.toUpperCase();
		this.tag = tag.toLowerCase();
		this.nodeType = 1;
		this.attrs = {};
		this.listeners = {};
		this.style = {};
		this.ownerDocument = doc;
		this.value = "";
		this.disabled = false;
		this.checked = false;
	}
	setAttribute(k, v) {
		this.attrs[k] = String(v);
		if (k === "disabled") this.disabled = true;
	}
	getAttribute(k) {
		return k in this.attrs ? this.attrs[k] : null;
	}
	removeAttribute(k) {
		delete this.attrs[k];
	}
	hasAttribute(k) {
		return k in this.attrs;
	}
	get className() {
		return this.attrs.class || "";
	}
	get classes() {
		return (this.attrs.class || "").split(/\s+/).filter(Boolean);
	}
	addEventListener(ev, fn) {
		(this.listeners[ev] = this.listeners[ev] || []).push(fn);
	}
	removeEventListener(ev, fn) {
		this.listeners[ev] = (this.listeners[ev] || []).filter((f) => f !== fn);
	}
	dispatch(ev, extra = {}) {
		const e = { type: ev, target: this, currentTarget: this, button: 0, defaultPrevented: false, key: extra.key,
			preventDefault() { this.defaultPrevented = true; }, stopPropagation() {}, ...extra };
		for (let n = this; n; n = n.parentNode) {
			e.currentTarget = n;
			for (const fn of (n.listeners && n.listeners[ev]) || []) fn(e);
		}
		return e;
	}
	click() {
		if (this.disabled) return null;
		return this.dispatch("click");
	}
	focus() {
		if (this.ownerDocument) this.ownerDocument.activeElement = this;
	}
	matches(sel) {
		return sel.split(",").some((s) => matchOne(this, s.trim()));
	}
	closest(sel) {
		for (let n = this; n; n = n.parentNode) if (n instanceof El && n.matches(sel)) return n;
		return null;
	}
	all() {
		const out = [];
		const walk = (n) => {
			for (const c of n.childNodes) if (c instanceof El) { out.push(c); walk(c); }
		};
		walk(this);
		return out;
	}
	querySelectorAll(sel) {
		return this.all().filter((e) => e.matches(sel));
	}
	querySelector(sel) {
		return this.querySelectorAll(sel)[0] || null;
	}
	find(pred) {
		return this.all().filter(typeof pred === "string" ? (e) => e.tag === pred : pred);
	}
	byText(text, tag) {
		return this.all().find((e) => (!tag || e.tag === tag) && e.textContent.trim() === text) || null;
	}
}

function matchOne(el, sel) {
	const m = sel.match(/^([a-z0-9]*)((?:\.[\w-]+)*)((?:\[[\w-]+(?:="[^"]*")?\])*)$/i);
	if (!m) return false;
	const [, tag, classes, attrs] = m;
	if (tag && el.tag !== tag.toLowerCase()) return false;
	for (const c of classes.split(".").filter(Boolean)) if (!el.classes.includes(c)) return false;
	for (const a of attrs.match(/\[[^\]]+\]/g) || []) {
		const [, name, val] = a.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/);
		if (!(name in el.attrs)) return false;
		if (val !== undefined && el.attrs[name] !== val) return false;
	}
	return true;
}

export function makeDocument() {
	const doc = {
		activeElement: null,
		title: "",
		listeners: {},
		createElement: (t) => new El(t, doc),
		createElementNS: (_ns, t) => new El(t, doc),
		createTextNode: (t) => new Text_(t),
		getElementById: (id) => [doc.documentElement, ...doc.documentElement.all()].find((e) => e.attrs.id === id) || null,
		addEventListener(ev, fn) { (doc.listeners[ev] = doc.listeners[ev] || []).push(fn); },
		removeEventListener(ev, fn) { doc.listeners[ev] = (doc.listeners[ev] || []).filter((f) => f !== fn); },
	};
	doc.documentElement = new El("html", doc);
	doc.body = new El("body", doc);
	doc.documentElement.appendChild(doc.body);
	return doc;
}

export function makeWindow(pathname = "/payment-management/overview", search = "") {
	const pushed = [];
	const assigned = [];
	const w = {
		location: { pathname, search, assign: (u) => assigned.push(u), reload: () => assigned.push("reload") },
		history: {
			length: 1,
			pushState: (_s, _t, url) => { pushed.push(url); const [p, q] = url.split("?"); w.location.pathname = p; w.location.search = q ? "?" + q : ""; },
			replaceState: (_s, _t, url) => { const [p, q] = url.split("?"); w.location.pathname = p; w.location.search = q ? "?" + q : ""; },
		},
		matchMedia: () => ({ matches: false }),
		frappe: { csrf_token: "CSRF-1" },
		crypto: globalThis.crypto,
		listeners: {},
		addEventListener(ev, fn) { (w.listeners[ev] = w.listeners[ev] || []).push(fn); },
		console: { error() {} },
	};
	w.pushed = pushed;
	w.assigned = assigned;
	return w;
}

export function memoryStorage() {
	const m = new Map();
	return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k) };
}

// fetch double: routes "/api/method/<method>" to handler(method, opts, params) -> {status, body} | "throw" | {html:true}
export function makeFetch(handler) {
	const calls = [];
	async function fetch(url, opts = {}) {
		const [p, q] = String(url).split("?");
		const method = p.replace("/api/method/", "");
		const params = Object.fromEntries(new URLSearchParams(q || ""));
		const body = opts.body ? JSON.parse(opts.body) : null;
		calls.push({ url, method, params, opts, body });
		const r = await handler(method, opts, params, body);
		if (r === "throw") throw new TypeError("Failed to fetch");
		const status = (r && r.status) || 200;
		return { status, ok: status < 400, json: async () => { if (r && r.html) throw new SyntaxError("Unexpected token <"); return r ? r.body : undefined; } };
	}
	fetch.calls = calls;
	return fetch;
}

export const flush = () => new Promise((r) => setTimeout(r, 0));
