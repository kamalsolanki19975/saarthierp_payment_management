// SaarthiERP application core: DOM builder (text nodes only, no HTML strings), API client, router, formatting, theme.
// Security: this code decides nothing. Every read and action is authorised on the server; hiding a control here is
// presentation only. Server text is always inserted with text nodes.

export const env = { document: null, window: null, fetch: null, storage: null };

export function setEnv(e) {
	Object.assign(env, e);
}

// ------------------------------------------------------------------ DOM
export function h(tag, props, ...children) {
	const el = env.document.createElement(tag);
	applyProps(el, props);
	append(el, children);
	return el;
}

const SVG_NS = "http://www.w3.org/2000/svg";
export function s(tag, attrs, ...children) {
	const el = env.document.createElementNS(SVG_NS, tag);
	for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined && v !== false) el.setAttribute(k, String(v));
	append(el, children);
	return el;
}

function applyProps(el, props) {
	if (!props) return;
	for (const [k, v] of Object.entries(props)) {
		if (v === null || v === undefined || v === false) continue;
		if (k === "class") el.setAttribute("class", Array.isArray(v) ? v.filter(Boolean).join(" ") : v);
		else if (k === "on") for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
		else if (k === "text") el.appendChild(env.document.createTextNode(String(v)));
		else if (k === "style") el.style.cssText = v; // CSSOM: permitted by the page's strict CSP (style attributes are not)
		else if (k === "value") el.value = v;
		else if (k === "checked" || k === "disabled" || k === "selected") {
			el[k] = Boolean(v);
			if (v) el.setAttribute(k, "");
		} else el.setAttribute(k, v === true ? "" : String(v));
	}
}

export function append(el, children) {
	for (const c of children.flat(Infinity)) {
		if (c === null || c === undefined || c === false) continue;
		el.appendChild(typeof c === "object" ? c : env.document.createTextNode(String(c)));
	}
	return el;
}

export function clear(el) {
	while (el.firstChild) el.removeChild(el.firstChild);
	return el;
}

export function mount(el, ...children) {
	clear(el);
	return append(el, children);
}

// Icons: simple stroked paths (24x24 viewBox), drawn with SVG elements (no markup strings).
const ICONS = {
	overview: ["M3 13h8V3H3z", "M13 21h8V11h-8z", "M3 21h8v-6H3z", "M13 3v6h8V3z"],
	payments: ["M3 6h18v12H3z", "M3 10h18", "M7 15h4"],
	history: ["M3 12a9 9 0 1 0 3-6.7", "M3 4v5h5", "M12 7v5l3 2"],
	verification: ["M9 12l2 2 4-4", "M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z"],
	approval: ["M20 6L9 17l-5-5"],
	rejected: ["M18 6L6 18", "M6 6l12 12"],
	audit: ["M8 6h13", "M8 12h13", "M8 18h13", "M3 6h.01", "M3 12h.01", "M3 18h.01"],
	suppliers: ["M3 21h18", "M5 21V7l7-4 7 4v14", "M9 21v-6h6v6"],
	roles: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M22 21v-2a4 4 0 0 0-3-3.9", "M16 3.1a4 4 0 0 1 0 7.8"],
	settings: ["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"],
	new: ["M12 5v14", "M5 12h14"],
	bell: ["M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9", "M13.7 21a2 2 0 0 1-3.4 0"],
	search: ["M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z", "M21 21l-4.3-4.3"],
	menu: ["M3 6h18", "M3 12h18", "M3 18h18"],
	sun: ["M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z", "M12 1v2", "M12 21v2", "M4.2 4.2l1.4 1.4", "M18.4 18.4l1.4 1.4", "M1 12h2", "M21 12h2", "M4.2 19.8l1.4-1.4", "M18.4 5.6l1.4-1.4"],
	moon: ["M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"],
	logout: ["M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "M16 17l5-5-5-5", "M21 12H9"],
	chevron: ["M9 18l6-6-6-6"],
	chevronDown: ["M6 9l6 6 6-6"],
	collapse: ["M11 17l-5-5 5-5", "M18 17l-5-5 5-5"],
	filter: ["M22 3H2l8 9.5V19l4 2v-8.5z"],
	file: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z", "M14 2v6h6"],
	alert: ["M12 9v4", "M12 17h.01", "M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"],
	info: ["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M12 16v-4", "M12 8h.01"],
	check: ["M20 6L9 17l-5-5"],
	x: ["M18 6L6 18", "M6 6l12 12"],
	refresh: ["M23 4v6h-6", "M1 20v-6h6", "M3.5 9a9 9 0 0 1 14.8-3.4L23 10", "M1 14l4.7 4.4A9 9 0 0 0 20.5 15"],
	external: ["M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6", "M15 3h6v6", "M10 14L21 3"],
	clock: ["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M12 6v6l4 2"],
	send: ["M22 2L11 13", "M22 2l-7 20-4-9-9-4z"],
	return: ["M9 14L4 9l5-5", "M4 9h10.5a5.5 5.5 0 0 1 0 11H11"],
	user: ["M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2", "M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"],
	inbox: ["M22 12h-6l-2 3h-4l-2-3H2", "M5.5 5.1L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1z"],
	lock: ["M5 11h14v10H5z", "M8 11V7a4 4 0 0 1 8 0v4"],
	eye: ["M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"],
	eyeOff: ["M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94", "M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19", "M1 1l22 22"],
	brand: ["M12 2l7 4v6c0 5-3 8.5-7 10-4-1.5-7-5-7-10V6l7-4z", "M9 12l2 2 4-4"],
	building: ["M3 21h18", "M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16", "M9 7h2", "M13 7h2", "M9 11h2", "M13 11h2", "M9 21v-4h6v4"],
	trending: ["M23 6l-9.5 9.5-5-5L1 18", "M17 6h6v6"],
	print: ["M6 9V2h12v7", "M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2", "M6 14h12v8H6z"],
};

export function icon(name) {
	const paths = ICONS[name] || ICONS.info;
	return s("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 1.8,
		"stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" }, ...paths.map((d) => s("path", { d })));
}

// ------------------------------------------------------------------ keys
// Idempotency key: [A-Za-z0-9_-]{16,64} (server rule). crypto.getRandomValues exists on plain HTTP too.
export function newKey() {
	const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-";
	const bytes = new Uint8Array(32);
	const c = env.window && env.window.crypto;
	if (c && typeof c.getRandomValues === "function") c.getRandomValues(bytes);
	else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
	let out = "";
	for (const b of bytes) out += alphabet[b & 63];
	return out;
}

// ------------------------------------------------------------------ API client
export const APP_API = "saarthierp_payment_management.saas_api.";
export const ACTION_API = "saarthierp_payment_management.api.";

const inflight = new Map();

export function csrfToken() {
	// 0.2.0-rc.3: delivered in <meta id="sx-csrf"> (the page allows no inline script); window.frappe as a fallback.
	const meta = env.document && env.document.getElementById && env.document.getElementById("sx-csrf");
	const fromMeta = meta && meta.getAttribute("content");
	if (fromMeta) return fromMeta;
	const w = env.window;
	return (w && w.frappe && w.frappe.csrf_token) || "";
}

function query(params) {
	const out = [];
	for (const [k, v] of Object.entries(params || {})) {
		if (v === null || v === undefined || v === "") continue;
		const value = typeof v === "object" ? JSON.stringify(v) : String(v);
		out.push(encodeURIComponent(k) + "=" + encodeURIComponent(value));
	}
	return out.join("&");
}

async function parse(resp) {
	let body = null;
	try {
		body = await resp.json();
	} catch (e) {
		body = null;
	}
	return body && typeof body === "object" ? body : {};
}

function structured(body) {
	const msg = body && body.message;
	return msg && typeof msg === "object" && "ok" in msg ? msg : null;
}

export async function apiGet(method, params) {
	const url = "/api/method/" + method + (params && Object.keys(params).length ? "?" + query(params) : "");
	if (inflight.has(url)) return inflight.get(url); // request de-duplication
	const p = (async () => {
		let resp;
		try {
			resp = await env.fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } });
		} catch (e) {
			return { ok: false, network: true, error: { code: "NETWORK", what: "The server could not be reached.", action: "Check your connection and try again." } };
		}
		const body = await parse(resp);
		const msg = structured(body);
		if (msg) return Object.assign({ status: resp.status }, msg);
		return unstructured(resp, body, false);
	})();
	inflight.set(url, p);
	try {
		return await p;
	} finally {
		inflight.delete(url);
	}
}

export async function apiPost(method, data) {
	const token = csrfToken();
	if (!token || token === "None") {
		// No CSRF token in this page (e.g. an old cached shell): never send an unprotected write.
		return { ok: false, session_ended: true, error: { code: "SESSION", what: "Your session needs to be refreshed. Sign in again." } };
	}
	let resp;
	try {
		resp = await env.fetch("/api/method/" + method, {
			method: "POST",
			credentials: "same-origin",
			headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": csrfToken() },
			body: JSON.stringify(data || {}),
		});
	} catch (e) {
		// The request may have reached the server before the connection failed: the outcome is unknown.
		return { ok: false, network: true, outcome_unknown: true, error: { code: "NETWORK", what: "The server could not be reached.", action: "Check your connection and try again." } };
	}
	const body = await parse(resp);
	const msg = structured(body);
	if (msg) return Object.assign({ status: resp.status }, msg);
	return unstructured(resp, body, true);
}

function unstructured(resp, body, post) {
	if (resp.status === 401 || resp.status === 403) {
		const sessionExpired = body && (body.session_expired || body.exc_type === "SessionExpired");
		return { ok: false, status: resp.status, session_ended: Boolean(sessionExpired) || resp.status === 401, auth_problem: true,
			error: { code: "ACCESS_DENIED", what: "You do not have permission for this, or your session has ended." } };
	}
	if (resp.status === 417 && body && body.exc_type === "CSRFTokenError") {
		return { ok: false, status: resp.status, session_ended: true, error: { code: "SESSION", what: "Your session has changed. Sign in again." } };
	}
	return {
		ok: false,
		status: resp.status,
		outcome_unknown: Boolean(post),
		error: { code: "SERVER", what: "The request could not be completed.", action: "Reload and try again." },
	};
}

// ------------------------------------------------------------------ router
export const BASE = "/payment-management";

export const ROUTES = [
	["overview", /^\/?$/],
	["login", /^\/login\/?$/],
	["overview", /^\/overview\/?$/],
	["new", /^\/payments\/new\/?$/],
	["payment", /^\/payments\/([^/]+)\/?$/],
	["payments", /^\/payments\/?$/],
	["history", /^\/history\/?$/],
	["verification", /^\/verification\/?$/],
	["approval", /^\/approval\/?$/],
	["rejected", /^\/rejected\/?$/],
	["audit", /^\/audit\/?$/],
	["supplier", /^\/suppliers\/([^/]+)\/?$/],
	["suppliers", /^\/suppliers\/?$/],
	["notifications", /^\/notifications\/?$/],
	["roles", /^\/admin\/roles\/?$/],
	["settings", /^\/admin\/settings\/?$/],
	["profile", /^\/profile\/?$/],
];

export function parseRoute(pathname) {
	let p = String(pathname || "");
	if (p.startsWith(BASE)) p = p.slice(BASE.length);
	for (const [name, re] of ROUTES) {
		const m = p.match(re);
		if (m) {
			let param = null;
			if (m[1] !== undefined) {
				try {
					param = decodeURIComponent(m[1]);
				} catch (e) {
					return { name: "notfound", param: null };
				}
			}
			return { name, param };
		}
	}
	return { name: "notfound", param: null };
}

export function path(name, param) {
	const map = {
		login: "/login", overview: "/overview", payments: "/payments", new: "/payments/new", history: "/history", verification: "/verification",
		approval: "/approval", rejected: "/rejected", audit: "/audit", suppliers: "/suppliers", notifications: "/notifications",
		roles: "/admin/roles", settings: "/admin/settings", profile: "/profile",
	};
	if (name === "payment") return BASE + "/payments/" + encodeURIComponent(param);
	if (name === "supplier") return BASE + "/suppliers/" + encodeURIComponent(param);
	return BASE + (map[name] || "/overview");
}

// Only same-origin application paths are navigated to; anything else falls back to the overview.
export function safeAppPath(target) {
	if (typeof target !== "string") return path("overview");
	if (!target.startsWith(BASE + "/") && target !== BASE) return path("overview");
	if (target.includes("//") || target.includes("\\") || /[\u0000-\u001f]/.test(target)) return path("overview");
	return target;
}

// ------------------------------------------------------------------ formatting
export function money(amount, currency) {
	const n = Number(amount || 0);
	if (!Number.isFinite(n)) return "—";
	try {
		if (currency) return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 2 }).format(n);
	} catch (e) {
		/* unknown currency code: plain number below */
	}
	return (currency ? currency + " " : "") + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 }).format(n);
}

export function compactMoney(amount, currency) {
	const n = Number(amount || 0);
	try {
		return new Intl.NumberFormat("en-IN", { style: currency ? "currency" : "decimal", currency: currency || undefined, notation: "compact", maximumFractionDigits: 1 }).format(n);
	} catch (e) {
		return money(n, currency);
	}
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function toDate(v) {
	if (!v) return null;
	const str = String(v);
	const d = new Date(str.length <= 10 ? str + "T00:00:00" : str.replace(" ", "T"));
	return Number.isNaN(d.getTime()) ? null : d;
}

export function fmtDate(v) {
	const d = toDate(v);
	return d ? `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}` : "—";
}

export function fmtDateTime(v) {
	const d = toDate(v);
	if (!d) return "—";
	const hh = String(d.getHours()).padStart(2, "0");
	const mm = String(d.getMinutes()).padStart(2, "0");
	return `${fmtDate(v)}, ${hh}:${mm}`;
}

export function relTime(v, now) {
	const d = toDate(v);
	if (!d) return "—";
	const diff = ((now || new Date()).getTime() - d.getTime()) / 1000;
	if (diff < 60) return "just now";
	if (diff < 3600) return Math.floor(diff / 60) + "m ago";
	if (diff < 86400) return Math.floor(diff / 3600) + "h ago";
	if (diff < 86400 * 7) return Math.floor(diff / 86400) + "d ago";
	return fmtDate(v);
}

export function monthLabel(key) {
	const [y, m] = String(key).split("-");
	return MONTHS[Number(m) - 1] + " " + String(y).slice(2);
}

export function initials(name) {
	const parts = String(name || "?").replace(/@.*/, "").split(/[\s._-]+/).filter(Boolean);
	return ((parts[0] || "?")[0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
}

// Workflow stage -> label and tone (presentation only).
export const STAGES = {
	Draft: { label: "Draft", tone: "" },
	"Pending Verification": { label: "Pending verification", tone: "info" },
	"Verification Completed": { label: "Verified", tone: "accent" },
	"Returned by Verifier": { label: "Returned for correction", tone: "warning" },
	"Pending Approval": { label: "Pending approval", tone: "accent" },
	Approved: { label: "Approved", tone: "success" },
	"Rejected by Approver": { label: "Rejected", tone: "danger" },
	"Accounting Submission Failed": { label: "Posting failed", tone: "danger" },
	Submitted: { label: "Posted to accounts", tone: "success" },
	Cancelled: { label: "Cancelled", tone: "" },
	"Closed - Not Eligible": { label: "Closed (not eligible)", tone: "" },
};

export function stageMeta(stage) {
	return STAGES[stage] || { label: stage || "Unknown", tone: "" };
}

export const EVENT_LABELS = {
	submit_for_verification: "Submitted for verification",
	verify: "Verified",
	routed_to_approval: "Routed to approval",
	return: "Returned to creator",
	approve: "Approved",
	reject: "Rejected",
	retry_submission: "Posting retried",
	submission_blocked: "Posting blocked (financial writes off)",
	submission_failed: "Posting to accounts failed",
	submission_succeeded: "Posted to accounts",
	payment_edited: "Payment edited",
	workflow_reset: "Review restarted",
	submitted_outside_workflow: "Submitted outside the workflow",
	cancelled: "Cancelled",
	company_changed: "Company changed",
	workflow_closed: "Review closed (not eligible)",
	submission_correction: "Bank reference completed after failed posting",
	admin_checkpoint_update: "Checkpoints updated by Administrator",
};

export function eventMeta(type) {
	const tone = { approve: "success", submission_succeeded: "success", verify: "info", routed_to_approval: "info",
		reject: "danger", submission_failed: "danger", return: "warning", workflow_reset: "warning",
		submission_correction: "warning", workflow_closed: "warning", submission_blocked: "warning" }[type] || "";
	return { label: EVENT_LABELS[type] || type, tone };
}

// ------------------------------------------------------------------ theme
export function resolveTheme(pref, prefersDark) {
	if (pref === "light" || pref === "dark") return pref;
	return prefersDark ? "dark" : "light";
}

export function storedTheme() {
	try {
		return (env.storage && env.storage.getItem("saarthierp.theme")) || null;
	} catch (e) {
		return null;
	}
}

export function applyTheme(pref) {
	const w = env.window;
	const prefersDark = Boolean(w && w.matchMedia && w.matchMedia("(prefers-color-scheme: dark)").matches);
	const theme = resolveTheme(pref, prefersDark);
	env.document.documentElement.setAttribute("data-theme", theme);
	try {
		if (env.storage) env.storage.setItem("saarthierp.theme", pref);
	} catch (e) {
		/* storage unavailable: preference still saved on the server */
	}
	return theme;
}

export function debounce(fn, ms) {
	let t = null;
	return (...args) => {
		if (t) clearTimeout(t);
		t = setTimeout(() => fn(...args), ms);
	};
}
