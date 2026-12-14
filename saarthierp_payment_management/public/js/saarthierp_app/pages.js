// SaarthiERP application pages (lists, overview, audit, suppliers, notifications, administration, profile).
import { APP_API, apiGet, apiPost, debounce, env, fmtDate, fmtDateTime, h, icon, money, mount, path, relTime, stageMeta, STAGES, EVENT_LABELS } from "./core.js";
import {
	alertBox, areaChart, avatar, badge, button, drawer, emptyState, errorState, field, input, pageHead, pager, panel, personName,
	select, skeletonBlock, skeletonRows, stackBar, stageBadge, table, tabs, timeline, trendPoints, segment, toast,
} from "./components.js";

// ------------------------------------------------------------------ URL state helpers
export function readQuery(search) {
	const q = {};
	const sp = new URLSearchParams(search || "");
	for (const [k, v] of sp.entries()) if (v) q[k] = v;
	return q;
}

export function writeQuery(state) {
	const sp = new URLSearchParams();
	for (const [k, v] of Object.entries(state)) if (v !== null && v !== undefined && v !== "" && v !== 0) sp.set(k, String(v));
	const qs = sp.toString();
	const url = env.window.location.pathname + (qs ? "?" + qs : "");
	env.window.history.replaceState(null, "", url);
}

export const FILTER_KEYS = ["company", "stage", "supplier", "from_date", "to_date", "min_amount", "max_amount", "search"];

export function filtersFromQuery(q) {
	const f = {};
	for (const k of FILTER_KEYS) if (q[k]) f[k] = q[k];
	if (q.q && !f.search) f.search = q.q;
	return f;
}

function people(res) {
	return (res && res.people) || {};
}

// ------------------------------------------------------------------ list workspaces
const LIST_CONFIG = {
	payments: { title: "Payments", sub: "Every supplier payment you can see, newest submission first.", views: [["all", "All"], ["drafts", "My drafts", "Payment Creator"], ["verification", "Pending verification", "Payment Verifier"], ["approval", "Pending approval", "Payment Approver"], ["returned", "Returned"], ["approved", "Approved"], ["failed", "Posting failed"]] },
	history: { title: "Payment History", sub: "The complete lifecycle of every payment in your scope.", views: [["history", "All stages"]], stageFilter: true },
	verification: { title: "Verification Centre", sub: "Check payments before they go to an approver.", views: [["verification", "Pending verification"], ["returned", "Returned for correction"], ["all", "All payments"]] },
	approval: { title: "Approval Centre", sub: "Approve or reject verified payments. You cannot approve a payment you created, verified or edited.", views: [["approval", "Pending approval"], ["approved", "Approved"], ["failed", "Posting failed"], ["rejected", "Rejected"]] },
	rejected: { title: "Rejected Payments", sub: "Payments rejected by an approver. A rejected Payment Entry cannot be resubmitted.", views: [["rejected", "Rejected"]], rejected: true },
};

export function listColumns(ctx, opts = {}) {
	const cols = [
		{ key: "payment", label: "Payment", sortable: false, render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.payment.name), h("div", { class: "sx-cell-sub" }, r.payment.mode_of_payment || r.payment.reference_no || "")) },
		{ key: "supplier", label: "Supplier", sortable: true, render: (r) => h("div", {},
			h("div", {}, r.payment.party_name || r.payment.party || "—"),
			h("div", { class: "sx-cell-sub" }, [r.payment.party, r.payment.favouring_name ? `Favouring Name: ${r.payment.favouring_name}` : null].filter(Boolean).join(" · "))) },
		{ key: "company", label: "Company", render: (r) => r.payment.company || "—" },
		{ key: "posting_date", label: "Payment date", sortable: true, render: (r) => fmtDate(r.payment.posting_date) },
		{ key: "amount", label: "Amount", num: true, sortable: true, render: (r) => h("span", { class: "sx-num" }, money(r.payment.paid_amount, r.payment.currency)) },
		{ key: "stage", label: "Status", render: (r) => stageBadge(r.stage, r.display_status) },
	];
	if (opts.rejected) {
		cols.push({ key: "reason", label: "Rejection reason", render: (r) => h("span", { title: r.rejection_reason || "" }, (r.rejection_reason || "—").slice(0, 80)) });
		cols.push({ key: "rejected_by", label: "Rejected by", render: (r) => h("div", {}, personName(ctx.people, r.rejected_by), h("div", { class: "sx-cell-sub" }, fmtDateTime(r.rejected_on))) });
	} else {
		cols.push({ key: "creator", label: "Creator", render: (r) => personName(ctx.people, r.creator || (r.payment && r.payment.owner)) });
	}
	cols.push({ key: "submitted", label: opts.drafts ? "Updated" : "Submitted", sortable: !opts.drafts, render: (r) => { const dt = r.last_submitted_on || (opts.drafts && r.payment && r.payment.modified); return h("span", { title: fmtDateTime(dt) }, relTime(dt)); } });
	cols.push({ key: "open", label: "", render: (r) => h("a", { href: path("payment", r.payment_entry), class: "sx-btn sm ghost", "data-link": "1" }, "Open") });
	return cols;
}

export async function listPage(app, root, name) {
	const cfg = LIST_CONFIG[name];
	const roles = new Set(app.session.roles);
	const views = cfg.views.filter((v) => !v[2] || roles.has("SaarthiERP " + v[2]));
	const q = readQuery(env.window.location.search);
	const state = {
		view: views.some((v) => v[0] === q.view) ? q.view : views[0][0],
		start: Number(q.start) || 0, sort_by: q.sort_by || "submitted", sort_order: q.sort_order || "desc",
		filters: filtersFromQuery(q),
	};
	app.crumbs([cfg.title]);
	const results = h("div", {});
	const chips = h("div", { class: "sx-actions" });
	const search = input({ placeholder: "Search payment, supplier, reference…", value: state.filters.search || "", type: "search" });
	search.setAttribute("aria-label", "Search payments");
	const tabBar = h("div", {});
	const filterBtn = button("Filters", { icon: "filter", onClick: () => openFilters() });

	const sync = () => writeQuery({ view: state.view !== views[0][0] ? state.view : null, start: state.start, sort_by: state.sort_by !== "submitted" ? state.sort_by : null, sort_order: state.sort_order !== "desc" ? state.sort_order : null, ...state.filters });

	const renderChips = () => {
		const labels = { company: "Company", stage: "Status", supplier: "Supplier", from_date: "From", to_date: "To", min_amount: "Min", max_amount: "Max" };
		mount(chips, Object.entries(state.filters).filter(([k]) => k !== "search").map(([k, v]) =>
			h("button", { type: "button", class: "sx-chip", "aria-label": `Remove filter ${labels[k]}`, on: { click: () => { delete state.filters[k]; state.start = 0; load(); } } },
				`${labels[k]}: ${k === "stage" ? stageMeta(v).label : v}`, icon("x"))));
	};

	const renderTabs = () => {
		mount(tabBar, views.length > 1 ? tabs(views.map((v) => [v[0], v[1]]), state.view, (id) => { state.view = id; state.start = 0; load(); }) : null);
	};

	const toolbar = h("div", { class: "sx-toolbar" }, search, filterBtn, chips);

	async function load() {
		const isDrafts = state.view === "drafts";
		toolbar.style.display = isDrafts ? "none" : "";
		sync();
		renderTabs();
		renderChips();
		mount(results, skeletonRows(8, 7));
		const res = isDrafts
			? await apiGet(APP_API + "list_drafts", { start: state.start, limit: 20 })
			: await apiGet(APP_API + "list_payments", { view: state.view, start: state.start, limit: 20, sort_by: state.sort_by, sort_order: state.sort_order, filters: state.filters });
		if (app.handleAuth(res)) return;
		if (!res.ok) return mount(results, errorState(res, load));
		const ctx = { people: res.people || { [app.session.user]: { name: app.session.user, full_name: app.session.full_name } } };
		if (!res.items.length) {
			const filtered = !isDrafts && Object.keys(state.filters).length > 0;
			return mount(results, emptyState(isDrafts ? "No draft supplier payments" : filtered ? "No payments match these filters" : "Nothing here yet",
				isDrafts ? "Create a new draft payment here or in SaarthiERP, then submit it for verification." : filtered ? "Try removing a filter or widening the date range." : "Payments appear here once they enter the review workflow.",
				filtered ? button("Clear filters", { onClick: () => { state.filters = {}; search.value = ""; load(); } }) : (roles.has("SaarthiERP Payment Creator") ? h("a", { class: "sx-btn primary", href: path("new"), "data-link": "1" }, icon("new"), "New payment") : null)));
		}
		mount(results,
			table(listColumns(ctx, { rejected: cfg.rejected || state.view === "rejected", drafts: isDrafts }), res.items, {
				sortBy: isDrafts ? null : state.sort_by, sortOrder: state.sort_order,
				onSort: isDrafts ? null : (key) => { state.sort_order = state.sort_by === key && state.sort_order === "desc" ? "asc" : "desc"; state.sort_by = key; state.start = 0; load(); },
				onRow: (r) => app.go(path("payment", r.payment_entry)),
			}),
			pager({ start: res.start, limit: res.limit, count: res.items.length, has_more: res.has_more, matching: res.matching }, (start) => { state.start = start; load(); }, "payments"));
	}

	function openFilters() {
		const companies = app.session.companies || [];
		const comp = select([["", "All companies"], ...companies.map((c) => [c, c])], state.filters.company || "");
		const stage = select([["", "Any status"], ...Object.keys(STAGES).filter((s) => s !== "Draft").map((s) => [s, STAGES[s].label])], state.filters.stage || "");
		const sup = input({ placeholder: "Supplier name or ID", value: state.filters.supplier || "" });
		const from = input({ type: "date", value: state.filters.from_date || "" });
		const to = input({ type: "date", value: state.filters.to_date || "" });
		const min = input({ num: true, placeholder: "0.00", value: state.filters.min_amount || "" });
		const max = input({ num: true, placeholder: "Any", value: state.filters.max_amount || "" });
		const amountField = field("Maximum amount", max);
		const body = [
			companies.length > 1 ? field("Company", comp) : null,
			cfg.stageFilter || state.view === "all" || state.view === "history" ? field("Status", stage) : null,
			field("Supplier", sup),
			h("div", { class: "sx-form-grid" }, field("Payment date from", from), field("Payment date to", to)),
			h("div", { class: "sx-form-grid" }, field("Minimum amount", min), amountField),
			alertBox("", null, "Branch filtering is not available: SaarthiERP branches are not linked to companies or payments."),
		];
		drawer({
			title: "Filter payments", body,
			footer: (close) => [
				button("Reset", { variant: "ghost", onClick: () => { state.filters = state.filters.search ? { search: state.filters.search } : {}; state.start = 0; close(); load(); } }),
				button("Apply filters", { variant: "primary", onClick: () => {
					if (min.value && max.value && Number(min.value) > Number(max.value)) { amountField.setError("Must be at least the minimum amount."); return; }
					const f = { search: state.filters.search, company: comp.value, stage: stage.value, supplier: sup.value.trim(), from_date: from.value, to_date: to.value, min_amount: min.value.trim(), max_amount: max.value.trim() };
					state.filters = Object.fromEntries(Object.entries(f).filter(([, v]) => v));
					state.start = 0; close(); load();
				} }),
			],
		});
	}

	search.addEventListener("input", debounce(() => {
		const v = search.value.trim();
		if (v) state.filters.search = v; else delete state.filters.search;
		state.start = 0; load();
	}, 350));

	const head = pageHead(cfg.title, cfg.sub, roles.has("SaarthiERP Payment Creator") && name === "payments" ? h("a", { class: "sx-btn primary", href: path("new"), "data-link": "1" }, icon("new"), "New payment") : null);
	mount(root, head, tabBar, toolbar, h("section", { class: "sx-panel" }, results));
	await load();
}

// ------------------------------------------------------------------ overview
const RANGES = [["30", "30 days"], ["90", "90 days"], ["365", "12 months"], ["all", "All time"]];

export function rangeDates(range, today) {
	if (range === "all" || !range) return { from_date: null, to_date: null };
	const t = today || new Date();
	const from = new Date(t.getTime() - Number(range) * 86400000);
	const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
	return { from_date: iso(from), to_date: iso(t) };
}

export async function overviewPage(app, root) {
	app.crumbs(["Overview"]);
	const q = readQuery(env.window.location.search);
	const state = { range: RANGES.some((r) => r[0] === q.range) ? q.range : "90", company: q.company || "" };
	const body = h("div", {});
	const controls = h("div", { class: "sx-actions" });

	async function load() {
		writeQuery({ range: state.range !== "90" ? state.range : null, company: state.company || null });
		const companies = app.session.companies || [];
		const canCreate = (app.session.roles || []).includes("SaarthiERP Payment Creator");
		mount(controls,
			companies.length > 1 ? select([["", "All companies"], ...companies.map((c) => [c, c])], state.company, { on: { change: (e) => { state.company = e.target.value; load(); } } }) : null,
			segment(RANGES, state.range, (id) => { state.range = id; load(); }),
			canCreate ? h("a", { class: "sx-btn accent", href: path("new"), "data-link": "1" }, icon("new"), "New payment") : null);
		mount(body, h("div", { class: "sx-kpis" }, [1, 2, 3, 4, 5].map(() => h("div", { class: "sx-kpi" }, h("div", { class: "sx-skel", style: "width:60%" }), h("div", { class: "sx-skel", style: "width:40%;height:22px;margin-top:10px" })))), h("div", { style: "height:16px" }), panel(null, skeletonBlock(6)));
		const res = await apiGet(APP_API + "get_overview", { ...rangeDates(state.range), company: state.company || null });
		if (app.handleAuth(res)) return;
		if (!res.ok) return mount(body, errorState(res, load));
		mount(body, overviewContent(app, res, state));
	}

	mount(root, pageHead(`Good ${greeting()}, ${(app.session.full_name || "").split(" ")[0] || "there"}`, "Real-time supplier payout pipeline and treasury controls.", controls), body);
	await load();
}

function greeting() {
	const hr = new Date().getHours();
	return hr < 12 ? "morning" : hr < 17 ? "afternoon" : "evening";
}

export function overviewContent(app, res, state) {
	const m = res.metrics;
	const cur = m.primary_currency;
	const sc = m.stage_counts || {};
	const amt = (stage) => ((m.stage_amounts || {})[stage] || {})[cur] || 0;
	const go = (name, extra) => () => app.go(path(name) + (extra ? "?" + new URLSearchParams(extra).toString() : ""));
	const totalVol = (m.totals || []).find((t) => t.currency === cur);
	const kpis = h("div", { class: "sx-kpis" },
		h("div", { class: "sx-kpi sx-kpi-hero" },
			h("div", { class: "sx-kpi-label" }, icon("trending"), "Total payment volume"),
			h("div", { class: "sx-kpi-value display sx-num" }, cur ? money(totalVol ? totalVol.amount : 0, cur) : "—"),
			h("div", { class: "sx-kpi-foot" }, `${m.count} payments in range` + ((m.totals || []).length > 1 ? ` · ${(m.totals || []).length - 1} other currenc${(m.totals || []).length > 2 ? "ies" : "y"}` : ""))),
		kpi("Pending verification", sc["Pending Verification"] || 0, amt("Pending Verification"), cur, go("payments", { view: "verification" }), "info"),
		kpi("Pending approval", sc["Pending Approval"] || 0, amt("Pending Approval"), cur, go("payments", { view: "approval" }), "accent"),
		kpi("Approved", sc.Approved || 0, amt("Approved"), cur, go("payments", { view: "approved" }), "success"),
		kpi("Posted to accounts", sc.Submitted || 0, amt("Submitted"), cur, go("history", { stage: "Submitted" }), "success"),
		kpi("Rejected", sc["Rejected by Approver"] || 0, amt("Rejected by Approver"), cur, go("rejected"), "danger"),
		h("div", { class: ["sx-kpi", m.waiting_over_threshold ? "tone-warning" : null], "data-tip": `Pending verification or approval for more than ${m.waiting_days} days since entering the stage.` },
			h("div", { class: "sx-kpi-label" }, icon("clock"), `Waiting > ${m.waiting_days} days`),
			h("div", { class: ["sx-kpi-value", "sx-num"], style: m.waiting_over_threshold ? "color:var(--sx-warning)" : null }, String(m.waiting_over_threshold)),
			h("div", { class: "sx-kpi-foot" }, "SLA attention")));

	const dist = [
		{ label: "Pending verification", value: sc["Pending Verification"] || 0, color: "var(--sx-chart-1)" },
		{ label: "Pending approval", value: sc["Pending Approval"] || 0, color: "var(--sx-chart-4)" },
		{ label: "Returned", value: sc["Returned by Verifier"] || 0, color: "var(--sx-chart-3)" },
		{ label: "Approved / posted", value: (sc.Approved || 0) + (sc.Submitted || 0), color: "var(--sx-chart-2)" },
		{ label: "Failed / rejected", value: (sc["Accounting Submission Failed"] || 0) + (sc["Rejected by Approver"] || 0), color: "var(--sx-danger)" },
	];
	const points = cur ? trendPoints(m.trend, cur) : [];
	const hasTrend = points.some((p) => p.value > 0);
	const queues = (res.queues || []).map((qq) => h("li", {},
		h("a", { href: qq.key === "returned" ? path("payments") + "?view=returned" : path("payments") + "?view=" + qq.key, "data-link": "1" }, qq.label),
		h("strong", { class: "sx-num" }, String(qq.count))));
	const recent = res.recent || [];
	return h("div", { style: "display:grid;gap:16px" },
		kpis,
		h("div", { class: "sx-grid main-side" },
			panel("Payment volume by month", hasTrend
				? h("div", {}, areaChart(points, cur, { label: "Monthly payment volume" }), h("div", { class: "sx-muted", style: "font-size:12px;margin-top:6px" }, `By payment date, ${cur}. Rejected, cancelled and closed payments excluded.`))
				: emptyState("No volume in this period", "Payments with a payment date in the selected range will be charted here.", null, "overview")),
			h("div", { style: "display:grid;gap:16px" },
				panel("Your work", queues.length ? h("ul", { class: "sx-list-plain" }, queues) : h("p", { class: "sx-muted", style: "margin:0" }, "No queues for your roles.")),
				panel("Workflow status", stackBar(dist)))),
		h("div", { class: "sx-grid main-side" },
			panel("Recent payments", recent.length ? table([
				{ key: "p", label: "Payment", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.payment.party_name || r.payment.party), h("div", { class: "sx-cell-sub" }, r.payment.name)) },
				{ key: "d", label: "Date", render: (r) => fmtDate(r.payment.posting_date) },
				{ key: "a", label: "Amount", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.payment.paid_amount, r.payment.currency)) },
				{ key: "s", label: "Status", render: (r) => stageBadge(r.stage, r.display_status) },
			], recent, { onRow: (r) => app.go(path("payment", r.payment_entry)) }) : emptyState("No payments yet", "Payments entering the workflow appear here."), { flush: true, actions: h("a", { href: path("payments"), "data-link": "1", class: "sx-btn sm ghost" }, "View all") }),
			panel("Recent activity", timeline(res.activity || [], res.people || {}, { showPayment: true }), { actions: h("a", { href: path("audit"), "data-link": "1", class: "sx-btn sm ghost" }, "Audit Centre") })));
}

function kpi(label, count, amount, cur, onClick, tone) {
	return h("button", { type: "button", class: ["sx-kpi", tone ? "tone-" + tone : null], on: { click: onClick }, "aria-label": `${label}: ${count}` },
		h("div", { class: "sx-kpi-label" }, label),
		h("div", { class: "sx-kpi-value sx-num" }, String(count)),
		h("div", { class: "sx-kpi-foot sx-num" }, cur ? money(amount, cur) : ""));
}

// ------------------------------------------------------------------ audit centre
export async function auditPage(app, root) {
	app.crumbs(["Audit Centre"]);
	const q = readQuery(env.window.location.search);
	const state = { event_type: q.event_type || "", payment_entry: q.payment_entry || "", events: [], start: 0, people: {} };
	const list = h("div", {});
	const more = h("div", { style: "padding:0 18px 18px" });
	const type = select([["", "All events"], ...Object.entries(EVENT_LABELS).map(([k, v]) => [k, v])], state.event_type, { on: { change: (e) => { state.event_type = e.target.value; reset(); } } });
	type.setAttribute("aria-label", "Event type");
	const pe = input({ placeholder: "Payment Entry (exact)", value: state.payment_entry });
	pe.setAttribute("aria-label", "Payment Entry");
	pe.addEventListener("change", () => { state.payment_entry = pe.value.trim(); reset(); });

	function reset() {
		state.events = []; state.start = 0; state.people = {};
		writeQuery({ event_type: state.event_type || null, payment_entry: state.payment_entry || null });
		mount(list, skeletonBlock(8));
		page();
	}

	async function page() {
		const res = await apiGet(APP_API + "get_audit_feed", { start: state.start, limit: 25, event_type: state.event_type || null, payment_entry: state.payment_entry || null });
		if (app.handleAuth(res)) return;
		if (!res.ok) return mount(list, errorState(res, reset));
		state.events = state.events.concat(res.events);
		Object.assign(state.people, res.people || {});
		state.start += res.events.length;
		mount(list, timeline(state.events, state.people, { showPayment: true, paymentLink: (name) => h("a", { href: path("payment", name), "data-link": "1", style: "font-size:12px" }, "Open payment") }));
		mount(more, res.has_more ? button("Load older events", { onClick: (e) => { e.currentTarget.disabled = true; page(); } }) : (state.events.length ? h("p", { class: "sx-muted", style: "margin:0" }, "Beginning of the audit trail in your scope.") : null));
	}

	mount(root, pageHead("Audit Centre", "Append-only history of every workflow event you are allowed to see. Each event is shown under the company it belonged to when it was recorded."),
		h("div", { class: "sx-toolbar" }, type, pe),
		h("section", { class: "sx-panel" }, h("div", { class: "sx-panel-body" }, list), more));
	reset();
}

// ------------------------------------------------------------------ suppliers
export async function suppliersPage(app, root) {
	app.crumbs(["Suppliers"]);
	const q = readQuery(env.window.location.search);
	const state = { search: q.search || "", start: Number(q.start) || 0 };
	const results = h("div", {});
	const search = input({ type: "search", placeholder: "Search suppliers", value: state.search });
	search.setAttribute("aria-label", "Search suppliers");
	async function load() {
		writeQuery({ search: state.search || null, start: state.start });
		mount(results, skeletonRows(8, 5));
		const res = await apiGet(APP_API + "list_suppliers", { search: state.search || null, start: state.start, limit: 20 });
		if (app.handleAuth(res)) return;
		if (!res.ok) return mount(results, errorState(res, load));
		if (!res.items.length) return mount(results, emptyState(state.search ? "No matching suppliers" : "No suppliers yet", "Suppliers appear once you can see a payment to them.", null, "suppliers"));
		mount(results, table([
			{ key: "s", label: "Supplier", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.supplier_name), h("div", { class: "sx-cell-sub" }, r.supplier)) },
			{ key: "p", label: "Payments", num: true, render: (r) => h("span", { class: "sx-num" }, String(r.payments)) },
			{ key: "o", label: "Open", num: true, render: (r) => r.open ? badge(String(r.open), "info") : h("span", { class: "sx-muted" }, "0") },
			{ key: "t", label: "Total paid / in review", num: true, render: (r) => h("div", {}, Object.entries(r.totals).map(([c, a]) => h("div", { class: "sx-num" }, money(a, c)))) },
			{ key: "l", label: "Last payment", render: (r) => fmtDate(r.last_payment_date) },
		], res.items, { onRow: (r) => app.go(path("supplier", r.supplier)) }),
		pager({ start: res.start, limit: res.limit, count: res.items.length, has_more: res.has_more, matching: res.matching }, (s) => { state.start = s; load(); }, "suppliers"));
	}
	search.addEventListener("input", debounce(() => { state.search = search.value.trim(); state.start = 0; load(); }, 350));
	mount(root, pageHead("Suppliers", "Suppliers you have paid or are paying, from the payments in your scope."), h("div", { class: "sx-toolbar" }, search), h("section", { class: "sx-panel" }, results));
	await load();
}

export function paidInvoicesTable(rows) {
	const list = rows || [];
	if (!list.length) return h("p", { class: "sx-muted", style: "margin:0" }, "No previous paid invoices found for this supplier in this company.");
	return table([
		{ key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, r.bill_no ? "Bill " + r.bill_no : "")) },
		{ key: "id", label: "Invoice date", render: (r) => fmtDate(r.invoice_date || r.posting_date) },
		{ key: "pd", label: "Payment date", render: (r) => h("div", {}, h("div", {}, r.paid_date ? fmtDate(r.paid_date) : "—"), r.payment_entry ? h("div", { class: "sx-cell-sub" }, r.payment_entry) : null) },
		{ key: "g", label: "Amount", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.grand_total, r.currency)) },
		{ key: "ag", label: "Aging", num: true, render: (r) => {
			if (r.aging_days === null || r.aging_days === undefined) return h("span", { class: "sx-muted" }, "—");
			const d = Number(r.aging_days);
			const tone = d > 45 ? "warning" : d >= 0 ? "success" : "info";
			return badge(`${d} day${Math.abs(d) === 1 ? "" : "s"}`, tone, true);
		} },
	], list, { cards: false });
}

export function openItemsTables(open) {
	const inv = open.invoices || [];
	const adv = open.advances || [];
	const paid = open.paid_invoices || [];
	return {
		invoices: inv.length ? table([
			{ key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, r.bill_no ? "Bill " + r.bill_no : "")) },
			{ key: "d", label: "Invoice date", render: (r) => fmtDate(r.posting_date) },
			{ key: "due", label: "Due", render: (r) => fmtDate(r.due_date) },
			{ key: "g", label: "Total", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.grand_total, r.currency)) },
			{ key: "o", label: "Outstanding", num: true, render: (r) => h("strong", { class: "sx-num" }, money(r.outstanding_amount, r.currency)) },
		], inv) : emptyState("No outstanding invoices", "Submitted purchase invoices with an outstanding balance appear here.", null, "file"),
		advances: adv.length ? table([
			{ key: "n", label: "Advance payment", render: (r) => h("a", { href: path("payment", r.name), "data-link": "1" }, r.name) },
			{ key: "d", label: "Date", render: (r) => fmtDate(r.posting_date) },
			{ key: "p", label: "Paid", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.paid_amount, r.paid_from_account_currency)) },
			{ key: "u", label: "Unallocated", num: true, render: (r) => h("strong", { class: "sx-num" }, money(r.unallocated_amount, r.paid_from_account_currency)) },
		], adv) : emptyState("No open advances", "Submitted advances with an unallocated balance appear here.", null, "payments"),
		paid_invoices: paidInvoicesTable(paid),
	};
}

export async function supplierPage(app, root, name) {
	app.crumbs([["Suppliers", path("suppliers")], name]);
	mount(root, skeletonBlock(10));
	const res = await apiGet(APP_API + "get_supplier", { supplier: name });
	if (app.handleAuth(res)) return;
	if (!res.ok) return mount(root, errorState(res, () => supplierPage(app, root, name)));
	const sup = res.supplier || {};
	const sum = res.summary || { payments: 0, open: 0, totals: {} };
	const open = openItemsTables(res.open_items || {});
	let tab = "payments";
	const content = h("div", {});
	const tabBar = h("div", {});
	const render = () => {
		mount(tabBar, tabs([["payments", "Payments", (res.payments || []).length], ["invoices", "Outstanding invoices", (res.open_items.invoices || []).length], ["advances", "Advances", (res.open_items.advances || []).length]], tab, (id) => { tab = id; render(); }));
		if (tab === "payments") mount(content, (res.payments || []).length ? h("div", {}, table(listColumns({ people: {} }).filter((c) => c.key !== "supplier" && c.key !== "creator"), res.payments, { onRow: (r) => app.go(path("payment", r.payment_entry)) }),
			res.has_more_payments ? h("p", { class: "sx-muted", style: "margin:12px 0 0" }, `Showing the latest ${res.payments.length} of ${res.payments_matching}. `, h("a", { href: path("payments") + "?supplier=" + encodeURIComponent(name), "data-link": "1" }, "See all in Payments")) : null) : emptyState("No payments in your scope", null, null, "payments"));
		else mount(content, open[tab]);
	};
	mount(root,
		h("div", { class: "sx-detail-hero" },
			h("div", {}, h("div", { class: "sx-muted" }, "Supplier"), h("h1", { style: "margin:2px 0 6px;font-size:24px;letter-spacing:-0.02em" }, sup.supplier_name || name),
				h("div", { class: "sx-actions" }, badge(sup.name || name, "", true), sup.supplier_group ? badge(sup.supplier_group, "", true) : null, sup.on_hold ? badge("On hold", "warning") : null, sup.disabled ? badge("Disabled", "danger") : null))),
		h("div", { class: "sx-kpis", style: "margin-bottom:16px" },
			h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Payments in your scope"), h("div", { class: "sx-kpi-value sx-num" }, String(sum.payments))),
			h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Open in workflow"), h("div", { class: "sx-kpi-value sx-num" }, String(sum.open))),
			h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Paid / in review"), h("div", { class: "sx-kpi-value sx-num" }, Object.entries(sum.totals || {}).map(([c, a]) => money(a, c)).join(" · ") || "—")),
			h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Last payment"), h("div", { class: "sx-kpi-value" }, fmtDate(sum.last_payment_date)))),
		h("div", { class: "sx-grid main-side" },
			h("section", { class: "sx-panel" }, h("div", { class: "sx-panel-body" }, tabBar, content)),
			panel("Details", h("dl", { class: "sx-dl" },
				h("dt", {}, "Supplier ID"), h("dd", {}, sup.name || name),
				h("dt", {}, "Type"), h("dd", {}, sup.supplier_type || "—"),
				h("dt", {}, "Group"), h("dd", {}, sup.supplier_group || "—"),
				h("dt", {}, "Country"), h("dd", {}, sup.country || "—"),
				h("dt", {}, "Tax ID"), h("dd", {}, sup.tax_id || "—"),
				h("dt", {}, "Currency"), h("dd", {}, sup.default_currency || "—")))));
	render();
}

// ------------------------------------------------------------------ notifications
export async function notificationsPage(app, root) {
	app.crumbs(["Notifications"]);
	const list = h("div", {});
	const state = { start: 0, items: [], unreadOnly: false };
	const markAll = button("Mark all as read", { icon: "check", onClick: async () => {
		const r = await apiPost(APP_API + "mark_notifications_read", { all: 1 });
		if (app.handleAuth(r)) return;
		if (r.ok) { toast(`${r.marked} marked as read`); app.refreshUnread(); reset(); } else toast((r.error || {}).what || "Could not update notifications.", "danger");
	} });
	const filter = h("div", {});
	function reset() { state.start = 0; state.items = []; renderFilter(); page(); }
	function renderFilter() { mount(filter, segment([["all", "All"], ["unread", "Unread"]], state.unreadOnly ? "unread" : "all", (id) => { state.unreadOnly = id === "unread"; reset(); })); }
	async function page() {
		if (!state.items.length) mount(list, skeletonBlock(6));
		const res = await apiGet(APP_API + "get_notifications", { start: state.start, limit: 20, unread_only: state.unreadOnly ? 1 : 0 });
		if (app.handleAuth(res)) return;
		if (!res.ok) return mount(list, errorState(res, reset));
		state.items = state.items.concat(res.items);
		state.start += res.items.length;
		if (!state.items.length) return mount(list, emptyState("You're all caught up", "Workflow notifications about your payments appear here. They are in-app only.", null, "bell"));
		mount(list, h("ul", { class: "sx-list-plain", style: "padding:0 18px" }, state.items.map((n) => notificationRow(app, n, res.people))),
			res.has_more ? h("div", { style: "padding:12px 18px" }, button("Load more", { onClick: page })) : null);
	}
	mount(root, pageHead("Notifications", "In-app only. No e-mail or messaging is sent.", markAll), h("div", { class: "sx-toolbar" }, filter), h("section", { class: "sx-panel" }, list));
	reset();
}

export function notificationRow(app, n, ppl) {
	const open = async () => {
		if (!n.read) { apiPost(APP_API + "mark_notifications_read", { names: [n.name] }).then(() => app.refreshUnread()); }
		app.go(path("payment", n.document_name));
	};
	return h("li", { style: "align-items:flex-start" },
		h("button", { type: "button", class: "sx-menu-item", style: "padding:6px 0;align-items:flex-start", on: { click: open } },
			avatar((ppl || {})[n.from_user] || { name: n.from_user }, "sm"),
			h("span", { style: "display:grid;gap:2px" }, h("span", { style: n.read ? "color:var(--sx-text-2)" : "font-weight:600" }, n.subject),
				h("span", { class: "sx-muted", style: "font-size:12px" }, `${personName(ppl, n.from_user)} · ${relTime(n.creation)}`))),
		n.read ? null : badge("New", "accent"));
}

// ------------------------------------------------------------------ administration
export async function rolesPage(app, root) {
	app.crumbs(["Administration", "Users & Roles"]);
	mount(root, skeletonBlock(8));
	const res = await apiGet(APP_API + "get_roles_overview");
	if (app.handleAuth(res)) return;
	if (!res.ok) return mount(root, errorState(res, () => rolesPage(app, root)));
	mount(root,
		pageHead("Users & Roles", "Who holds each SaarthiERP role. Administrator and active Platform Super Admins may grant or remove these roles."),
		alertBox("info", "Role changes are made on the standard user record,", "where SaarthiERP's role-authority rules are enforced (Administrator or an active Platform Super Admin may grant or remove these roles; the last named Super Admin cannot be removed). The link opens SaarthiERP user administration in a new tab."),
		h("div", { style: "height:14px" }),
		h("div", { class: "sx-grid cols-2" }, (res.roles || []).map((r) => panel(r.role.replace("SaarthiERP ", ""), r.users.length
			? h("ul", { class: "sx-list-plain" }, r.users.map((u) => h("li", {}, h("span", { style: "display:flex;gap:10px;align-items:center" }, avatar({ name: u.name, full_name: u.full_name }, "sm"), h("span", {}, u.full_name || u.name)), h("span", { class: "sx-muted" }, u.name))))
			: h("p", { class: "sx-muted", style: "margin:0" }, "No enabled users hold this role."), { actions: badge(String(r.users.length), "", true) }))),
		h("div", { style: "margin-top:16px" }, h("a", { class: "sx-btn", href: "/desk/user", target: "_blank", rel: "noopener" }, icon("external"), "Open user administration (SaarthiERP)")));
}

export async function settingsPage(app, root) {
	app.crumbs(["Administration", "System Settings"]);
	mount(root, skeletonBlock(6));
	const res = await apiGet(APP_API + "get_settings");
	if (app.handleAuth(res)) return;
	if (!res.ok) return mount(root, errorState(res, () => settingsPage(app, root)));
	const pc = res.print_config || null;
	let printPanel = null;
	if (pc) {
		if (pc.can_edit) {
			const sel = select((pc.print_formats || ["Standard"]).map((n) => [n, n]), pc.default_print_format || "Standard");
			const saveBtn = button("Save print format", { variant: "primary", onClick: async () => {
				saveBtn.disabled = true;
				const r = await apiPost(APP_API + "set_default_print_format", { print_format: sel.value });
				saveBtn.disabled = false;
				if (app.handleAuth(r)) return;
				if (!r.ok) {
					const e = r.error || {};
					toast([e.what, e.why, e.action].filter(Boolean).join(" ") || "Could not save print format.", "danger");
					return;
				}
				toast("Default print format updated to " + r.default_print_format + ".", "success");
				await settingsPage(app, root);
			} });
			printPanel = panel("Default Print Format", h("div", { style: "display:grid;gap:12px;max-width:460px" },
				field("Payment Entry print format", sel, { hint: "Used automatically when users print verified payments from the panel." }),
				h("div", { class: "sx-actions" }, saveBtn)));
		} else {
			printPanel = panel("Default Print Format", alertBox("info", "Default print format: " + (pc.default_print_format || "Standard") + ".", "Only Administrator can change the default print format."));
		}
	}
	mount(root, pageHead("System Settings", "Site settings and Administrator print configuration."),
		h("div", { style: "display:grid;gap:16px" },
			panel(null, h("ul", { class: "sx-list-plain" }, res.settings.map((s) => h("li", { style: "display:grid;grid-template-columns:240px 1fr;gap:12px" },
				h("strong", {}, s.label), h("div", {}, h("div", {}, s.value), s.note ? h("div", { class: "sx-muted", style: "font-size:12px" }, s.note) : null))))),
			printPanel));
}

export function profilePage(app, root) {
	app.crumbs(["Profile"]);
	const sess = app.session;
	mount(root, pageHead("Profile", "Your workspace identity comes from your SaarthiERP user account."),
		h("div", { class: "sx-grid cols-2" },
			panel("Account", h("div", { style: "display:grid;gap:14px" },
				h("div", { style: "display:flex;gap:12px;align-items:center" }, avatar({ name: sess.user, full_name: sess.full_name, image: sess.user_image }), h("div", {}, h("strong", {}, sess.full_name), h("div", { class: "sx-muted" }, sess.user))),
				h("dl", { class: "sx-dl" }, h("dt", {}, "Roles"), h("dd", {}, sess.roles.map((r) => r.replace("SaarthiERP ", "")).join(", ")),
					h("dt", {}, "Companies"), h("dd", {}, (sess.companies || []).join(", ") || "None assigned"),
					h("dt", {}, "Application"), h("dd", {}, "SaarthiERP " + sess.version)))),
			panel("Appearance", h("div", { style: "display:grid;gap:10px" }, h("div", { class: "sx-muted" }, "Theme preference is saved to your account."),
				segment([["light", "Light"], ["dark", "Dark"], ["system", "System"]], sess.theme || "system", (id) => { app.setTheme(id); profilePage(app, root); })))));
}

export function notFoundPage(app, root) {
	app.crumbs(["Not found"]);
	mount(root, emptyState("Page not found", "This address does not exist in SaarthiERP.", h("a", { class: "sx-btn primary", href: path("overview"), "data-link": "1" }, "Go to overview"), "search"));
}
