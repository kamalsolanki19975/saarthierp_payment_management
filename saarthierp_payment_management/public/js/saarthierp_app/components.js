// Reusable SaarthiERP components. Every colour comes from CSS tokens; every text is inserted as text.
import { append, clear, compactMoney, env, eventMeta, fmtDateTime, h, icon, initials, mount, monthLabel, relTime, s, stageMeta, STAGES } from "./core.js";

// ------------------------------------------------------------------ primitives
export function button(label, opts = {}) {
	const b = h("button", {
		type: opts.type || "button",
		class: ["sx-btn", opts.variant, opts.size],
		disabled: opts.disabled,
		"aria-disabled": opts.disabled ? "true" : null,
		"data-tip": opts.tip || null,
		title: opts.disabled && opts.tip ? opts.tip : null,
		"aria-label": opts.ariaLabel || null,
		on: opts.onClick ? { click: (e) => { if (!b.disabled) opts.onClick(e); } } : null,
	}, opts.icon ? icon(opts.icon) : null, label);
	return b;
}

export function setLoading(btn, on) {
	btn.disabled = Boolean(on);
	const cls = btn.getAttribute("class") || "";
	btn.setAttribute("class", on ? cls + " loading" : cls.replace(/\s*loading/g, ""));
}

export function iconButton(name, label, onClick, extra) {
	return h("button", { type: "button", class: "sx-icon-btn", "aria-label": label, title: label, on: { click: onClick } }, icon(name), extra || null);
}

export function badge(text, tone, plain) {
	return h("span", { class: ["sx-badge", tone, plain ? "plain" : null] }, text);
}

export function stageBadge(stage, display) {
	// The short stage label is shown; a longer server display status (e.g. "Approved - Submission Blocked ...") is kept
	// as the tooltip/title instead of stretching the badge (found by the real-browser mobile run).
	const m = stageMeta(stage);
	const known = display && display !== stage && STAGES[display];
	const el = badge(known ? stageMeta(display).label : m.label, m.tone);
	if (display && display !== stage && !known) el.setAttribute("title", display);
	return el;
}

export function avatar(person, size) {
	const name = (person && (person.full_name || person.name)) || "?";
	const img = person && person.image;
	return h("span", { class: ["sx-avatar", size], title: name, "aria-hidden": "true" },
		img && /^\/(files|private\/files)\//.test(img) ? h("img", { src: img, alt: "" }) : initials(name));
}

export function personName(people, id) {
	if (!id) return "—";
	const p = people && people[id];
	return (p && p.full_name) || id;
}

export function alertBox(tone, title, text, ic) {
	return h("div", { class: ["sx-alert", tone], role: tone === "danger" ? "alert" : "status" },
		icon(ic || (tone === "danger" || tone === "warning" ? "alert" : "info")),
		h("div", {}, title ? h("strong", {}, title) : null, title && text ? " " : null, text || null));
}

export function skeletonRows(n = 6, cols = 5) {
	const rows = [];
	for (let i = 0; i < n; i++) {
		const tds = [];
		for (let c = 0; c < cols; c++) tds.push(h("td", {}, h("div", { class: "sx-skel", style: `width:${40 + ((i * 7 + c * 13) % 50)}%` })));
		rows.push(h("tr", {}, tds));
	}
	return h("div", { class: "sx-table-wrap", "aria-busy": "true" }, h("table", { class: "sx-table" }, h("tbody", {}, rows)));
}

export function skeletonBlock(lines = 4) {
	const out = [];
	for (let i = 0; i < lines; i++) out.push(h("div", { class: "sx-skel", style: `width:${55 + ((i * 17) % 40)}%;margin:10px 0` }));
	return h("div", { "aria-busy": "true" }, out);
}

export function emptyState(title, text, action, ic) {
	return h("div", { class: "sx-empty" }, h("div", { class: "sx-empty-icon" }, icon(ic || "inbox")), h("h3", {}, title), text ? h("p", {}, text) : null, action || null);
}

export function errorState(err, onRetry) {
	const e = (err && err.error) || err || {};
	const text = [e.why, e.action].filter(Boolean).join(" ");
	return h("div", { class: "sx-empty", role: "alert" },
		h("div", { class: "sx-empty-icon" }, icon("alert")),
		h("h3", {}, e.what || "Something went wrong."),
		text ? h("p", {}, text) : null,
		onRetry ? button("Try again", { icon: "refresh", onClick: onRetry }) : null);
}

export function panel(title, body, opts = {}) {
	return h("section", { class: ["sx-panel", opts.class] },
		title || opts.actions ? h("div", { class: "sx-panel-head" }, title ? h("h2", { class: "sx-h2" }, title) : h("span"), opts.actions || null) : null,
		h("div", { class: "sx-panel-body", style: opts.flush ? "padding:0" : null }, body));
}

export function pageHead(title, subtitle, actions) {
	return h("div", { class: "sx-page-head" }, h("div", {}, h("h1", {}, title), subtitle ? h("p", {}, subtitle) : null), actions ? h("div", { class: "sx-actions" }, actions) : null);
}

// ------------------------------------------------------------------ table
// columns: [{key, label, num, sortable, render(row)}]
export function table(columns, rows, opts = {}) {
	const head = h("tr", {}, columns.map((c) => {
		const label = c.sortable && opts.onSort
			? h("button", { type: "button", on: { click: () => opts.onSort(c.key) }, "aria-label": "Sort by " + c.label },
				c.label, opts.sortBy === c.key ? (opts.sortOrder === "asc" ? " ↑" : " ↓") : "")
			: c.label;
		return h("th", { class: c.num ? "num" : null, scope: "col", "aria-sort": opts.sortBy === c.key ? (opts.sortOrder === "asc" ? "ascending" : "descending") : null }, label);
	}));
	const body = h("tbody", {}, rows.map((row) => {
		const tr = h("tr", { class: opts.onRow ? "clickable" : null, tabindex: opts.onRow ? "0" : null },
			columns.map((c) => h("td", { class: c.num ? "num" : null, "data-label": c.label }, c.render ? c.render(row) : row[c.key] ?? "—")));
		if (opts.onRow) {
			tr.addEventListener("click", (e) => { if (!(e.target && e.target.closest && e.target.closest("button,a"))) opts.onRow(row); });
			tr.addEventListener("keydown", (e) => { if (e.key === "Enter") opts.onRow(row); });
		}
		return tr;
	}));
	return h("div", { class: "sx-table-wrap" }, h("table", { class: ["sx-table", opts.cards === false ? null : "cards"] }, h("thead", {}, head), body));
}

export function pager(state, onPage, label) {
	const start = state.start || 0;
	const count = state.count || 0;
	return h("div", { class: "sx-pager" },
		h("span", {}, count ? `${start + 1}–${start + count}${state.matching !== undefined ? " of " + state.matching : ""}${label ? " " + label : ""}` : "No results"),
		h("div", { class: "sx-actions" },
			button("Previous", { size: "sm", disabled: start <= 0, onClick: () => onPage(Math.max(0, start - state.limit)) }),
			button("Next", { size: "sm", disabled: !state.has_more, onClick: () => onPage(start + state.limit) })));
}

// ------------------------------------------------------------------ form fields
let fieldSeq = 0;
export function field(label, control, opts = {}) {
	// The label must point at the focusable element itself (accessibility; found by the real-browser run): when the
	// control is a wrapper (e.g. the supplier search box), use the first input inside it.
	const tag = (control.tagName || "").toLowerCase();
	const target = ["input", "select", "textarea"].includes(tag) ? control : (control.querySelector && control.querySelector("input,select,textarea")) || control;
	const id = target.getAttribute("id") || "sx-f-" + ++fieldSeq;
	target.setAttribute("id", id);
	const err = h("div", { class: "sx-error-text", role: "alert" });
	const star = h("span", { class: "sx-required-mark" }, opts.required ? " *" : "");
	const hint = h("div", { class: "sx-hint" }, opts.hint || "");
	const wrap = h("div", { class: ["sx-field", opts.full ? "full" : null] }, h("label", { for: id }, label, star), control, hint, err);
	// 0.2.0-rc.4 (D-2): requirements that depend on other inputs (e.g. the selected account) are updated in place.
	wrap.setRequired = (on, hintText) => {
		mount(star, on ? " *" : "");
		if (on) target.setAttribute("aria-required", "true");
		else target.removeAttribute("aria-required");
		if (hintText !== undefined) mount(hint, hintText || "");
	};
	wrap.setError = (msg) => {
		mount(err, msg || "");
		const cls = (control.getAttribute("class") || "").replace(/\s*invalid/g, "");
		control.setAttribute("class", msg ? cls + " invalid" : cls);
		if (msg) control.setAttribute("aria-invalid", "true");
		else control.removeAttribute("aria-invalid");
	};
	return wrap;
}

export function input(opts = {}) {
	return h("input", { class: ["sx-input", opts.num ? "num" : null], type: opts.type || "text", placeholder: opts.placeholder, value: opts.value ?? null,
		name: opts.name, inputmode: opts.num ? "decimal" : null, autocomplete: opts.autocomplete || "off", maxlength: opts.maxlength || null,
		on: opts.on || null });
}

export function select(options, value, opts = {}) {
	const el = h("select", { class: "sx-select", name: opts.name, on: opts.on || null },
		options.map(([v, label]) => h("option", { value: v, selected: v === value }, label)));
	if (value !== undefined && value !== null) el.value = value;
	return el;
}

export function textarea(opts = {}) {
	return h("textarea", { class: "sx-textarea", placeholder: opts.placeholder, maxlength: opts.maxlength || 1000, name: opts.name });
}

// ------------------------------------------------------------------ overlays
let lastFocus = null;

function trapFocus(container, onEscape) {
	container.addEventListener("keydown", (e) => {
		if (e.key === "Escape") onEscape();
		if (e.key !== "Tab" || !container.querySelectorAll) return;
		const items = Array.from(container.querySelectorAll("button,input,select,textarea,a[href]")).filter((x) => !x.disabled);
		if (!items.length) return;
		const first = items[0];
		const last = items[items.length - 1];
		if (e.shiftKey && env.document.activeElement === first) { last.focus(); e.preventDefault(); }
		else if (!e.shiftKey && env.document.activeElement === last) { first.focus(); e.preventDefault(); }
	});
}

function overlayRoot() {
	return env.document.body;
}

export function modal({ title, body, actions, onClose, wide }) {
	lastFocus = env.document.activeElement;
	const close = () => {
		if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
		if (onClose) onClose();
		if (lastFocus && lastFocus.focus) lastFocus.focus();
	};
	const box = h("div", { class: ["sx-modal", wide ? "wide" : null], role: "dialog", "aria-modal": "true", "aria-label": title },
		h("div", { class: "sx-modal-head" }, h("h2", {}, title)),
		h("div", { class: "sx-modal-body" }, body),
		h("div", { class: "sx-modal-foot" }, actions(close)));
	const wrap = h("div", { class: "sx-overlay", on: { click: (e) => { if (e.target === wrap) close(); } } }, box);
	trapFocus(wrap, close);
	overlayRoot().appendChild(wrap);
	const first = box.querySelector && box.querySelector("textarea,input,button.primary,button.danger,button");
	if (first && first.focus) first.focus();
	return { close, el: wrap };
}

// Confirmation dialog; when `reason` is set a mandatory reason is collected. Resolves to {reason, comment} or null.
export function confirmDialog({ title, text, confirmLabel, danger, reason, comment }) {
	return new Promise((resolve) => {
		let done = false;
		const reasonBox = reason ? textarea({ placeholder: "Explain the reason (required)", name: "reason" }) : null;
		const commentBox = comment ? textarea({ placeholder: "Optional comment", name: "comment" }) : null;
		const reasonField = reasonBox ? field("Reason", reasonBox, { required: true }) : null;
		const body = h("div", { style: "display:grid;gap:12px" }, text ? h("p", { style: "margin:0" }, text) : null, reasonField, commentBox ? field("Comment", commentBox, { hint: "Visible in the audit history." }) : null);
		const m = modal({
			title, body,
			onClose: () => { if (!done) resolve(null); },
			actions: (close) => [
				button("Cancel", { onClick: close }),
				button(confirmLabel || "Confirm", { variant: danger ? "danger" : "primary", onClick: () => {
					const r = reasonBox ? reasonBox.value.trim() : null;
					if (reasonBox && r.length < 3) { reasonField.setError("Enter a reason of at least 3 characters."); return; }
					done = true;
					resolve({ reason: r, comment: commentBox ? commentBox.value.trim() : null });
					close();
				} }),
			],
		});
		return m;
	});
}

export function drawer({ title, body, footer }) {
	lastFocus = env.document.activeElement;
	const close = () => { if (wrap.parentNode) wrap.parentNode.removeChild(wrap); if (lastFocus && lastFocus.focus) lastFocus.focus(); };
	const panelEl = h("aside", { class: "sx-drawer", role: "dialog", "aria-modal": "true", "aria-label": title },
		h("div", { class: "sx-drawer-head" }, h("h2", {}, title), iconButton("x", "Close", close)),
		h("div", { class: "sx-drawer-body" }, body),
		footer ? h("div", { class: "sx-drawer-foot" }, footer(close)) : null);
	const wrap = h("div", { class: "sx-drawer-wrap", on: { click: (e) => { if (e.target === wrap) close(); } } }, panelEl);
	trapFocus(wrap, close);
	overlayRoot().appendChild(wrap);
	return { close, el: wrap };
}

// Dropdown menu anchored to `anchor` (a .sx-rel container). items: [{label, icon, onClick}] or elements.
export function dropdown(anchor, items, head) {
	const existing = anchor.querySelector && anchor.querySelector(".sx-menu");
	if (existing) { existing.parentNode.removeChild(existing); return null; }
	const menu = h("div", { class: "sx-menu", role: "menu" }, head ? h("div", { class: "sx-menu-head" }, head) : null,
		items.map((it) => it.nodeType ? it : h(it.href ? "a" : "button", { class: "sx-menu-item", role: "menuitem", href: it.href || null, type: it.href ? null : "button",
			on: it.onClick ? { click: () => { close(); it.onClick(); } } : null }, it.icon ? icon(it.icon) : null, it.label)));
	const close = () => {
		if (menu.parentNode) menu.parentNode.removeChild(menu);
		env.document.removeEventListener("click", outside, true);
		env.document.removeEventListener("keydown", onKey);
	};
	const outside = (e) => { if (!(e.target && anchor.contains && anchor.contains(e.target))) close(); };
	const onKey = (e) => { if (e.key === "Escape") close(); };
	anchor.appendChild(menu);
	setTimeout(() => { env.document.addEventListener("click", outside, true); env.document.addEventListener("keydown", onKey); }, 0);
	return { close, el: menu };
}

let toastHost = null;
export function toast(text, tone = "success", ms = 4200) {
	if (!toastHost || !toastHost.parentNode || toastHost.ownerDocument !== env.document) {
		toastHost = h("div", { class: "sx-toasts", role: "status", "aria-live": "polite" });
		env.document.body.appendChild(toastHost);
	}
	const iconName = tone === "success" ? "check" : tone === "danger" ? "alert" : "info";
	const t = h("div", { class: ["sx-toast", tone] },
		h("span", { class: ["sx-toast-icon", tone] }, icon(iconName)),
		h("div", { class: "sx-toast-message" }, text));
	toastHost.appendChild(t);
	setTimeout(() => { if (t.parentNode) t.parentNode.removeChild(t); }, ms);
	return t;
}

export function tabs(items, active, onChange) {
	return h("div", { class: "sx-tabs", role: "tablist" }, items.map(([id, label, count]) =>
		h("button", { type: "button", role: "tab", class: ["sx-tab", id === active ? "active" : null], "aria-selected": id === active ? "true" : "false",
			on: { click: () => onChange(id) } }, label, count !== undefined && count !== null ? h("span", { class: "sx-muted" }, " " + count) : null)));
}

export function segment(items, active, onChange) {
	return h("div", { class: "sx-segment", role: "group" }, items.map(([id, label]) =>
		h("button", { type: "button", class: id === active ? "active" : null, "aria-pressed": id === active ? "true" : "false", on: { click: () => onChange(id) } }, label)));
}

// ------------------------------------------------------------------ charts (SVG, no dependencies)
export function niceMax(v) {
	if (!(v > 0)) return 1;
	const p = 10 ** Math.floor(Math.log10(v));
	const n = v / p;
	return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
}

// points: [{label, value}] -> area/line chart with y grid. Returns an SVG element.
export function areaChart(points, currency, opts = {}) {
	const W = opts.width || 640;
	const H = opts.height || 220;
	const pad = { l: 56, r: 12, t: 12, b: 28 };
	const max = niceMax(Math.max(0, ...points.map((p) => p.value)));
	const iw = W - pad.l - pad.r;
	const ih = H - pad.t - pad.b;
	const x = (i) => pad.l + (points.length <= 1 ? iw / 2 : (i * iw) / (points.length - 1));
	const y = (v) => pad.t + ih - (v / max) * ih;
	const grid = [];
	for (let i = 0; i <= 4; i++) {
		const v = (max * i) / 4;
		grid.push(s("line", { class: "grid", x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v) }));
		grid.push(s("text", { class: "axis", x: pad.l - 8, y: y(v) + 3, "text-anchor": "end" }, compactMoney(v, currency)));
	}
	const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
	const area = points.length ? `${line} L${x(points.length - 1).toFixed(1)},${y(0)} L${x(0).toFixed(1)},${y(0)} Z` : "";
	return s("svg", { class: "sx-chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.label || "Trend chart" },
		grid,
		area ? s("path", { class: "area", d: area }) : null,
		line ? s("path", { class: "line", d: line }) : null,
		points.map((p, i) => s("g", {}, s("circle", { class: "pt", cx: x(i), cy: y(p.value), r: 3.5 }, s("title", {}, `${p.label}: ${compactMoney(p.value, currency)}`)),
			s("text", { class: "axis", x: x(i), y: H - 8, "text-anchor": "middle" }, p.label))));
}

// segments: [{label, value, color}] -> horizontal stacked bar + legend.
export function stackBar(segments) {
	const total = segments.reduce((a, b) => a + b.value, 0);
	return h("div", { style: "display:grid;gap:12px" },
		h("div", { class: "sx-stackbar", role: "img", "aria-label": segments.map((x) => `${x.label} ${x.value}`).join(", ") },
			total ? segments.filter((x) => x.value).map((x) => h("div", { style: `width:${(x.value / total) * 100}%;background:${x.color}`, title: `${x.label}: ${x.value}` })) : null),
		h("div", { class: "sx-legend" }, segments.map((x) => h("span", {}, h("i", { class: "sx-swatch", style: `background:${x.color}` }), `${x.label} `, h("strong", { class: "sx-num" }, String(x.value))))));
}

export function trendPoints(trend, currency) {
	return (trend || []).map((t) => ({ label: monthLabel(t.month), value: Number((t.amounts || {})[currency] || 0) }));
}

// ------------------------------------------------------------------ timeline
export function timeline(events, people, opts = {}) {
	if (!events.length) return emptyState("No history yet", "Workflow events will appear here.", null, "history");
	return h("ol", { class: "sx-timeline" }, events.map((ev) => {
		const m = eventMeta(ev.event_type);
		const ic = m.tone === "success" ? "check" : m.tone === "danger" ? "x" : m.tone === "warning" ? "return" : "clock";
		const transition = ev.from_state && ev.to_state && ev.from_state !== ev.to_state ? `${stageMeta(ev.from_state).label} → ${stageMeta(ev.to_state).label}` : null;
		const note = ev.reason || ev.comment;
		return h("li", {},
			h("span", { class: ["sx-tl-dot", m.tone] }, icon(ic)),
			h("div", { style: "min-width:0" },
				h("div", { class: "sx-tl-title" }, m.label, opts.showPayment && ev.payment_entry ? h("span", { class: "sx-muted" }, " · " + ev.payment_entry) : null),
				h("div", { class: "sx-tl-meta" }, personName(people, ev.actor), " · ", h("time", { datetime: ev.event_time, title: fmtDateTime(ev.event_time) }, relTime(ev.event_time)), transition ? " · " + transition : "",
					ev.cycle ? ` · review ${ev.cycle}` : ""),
				note ? h("div", { class: "sx-tl-note" }, (ev.reason ? "Reason: " : "Comment: ") + note) : null,
				opts.paymentLink && ev.payment_entry ? opts.paymentLink(ev.payment_entry) : null));
	}));
}

export { append, clear, mount };
