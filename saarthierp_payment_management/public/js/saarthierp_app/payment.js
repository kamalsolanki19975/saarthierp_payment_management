// Payment detail workspace and draft payment creation.
import { ACTION_API, APP_API, apiGet, apiPost, debounce, env, fmtDate, fmtDateTime, h, icon, money, mount, newKey, path, relTime } from "./core.js";
import {
	alertBox, badge, button, confirmDialog, emptyState, errorState, field, input, modal, panel, personName, segment,
	select, setLoading, skeletonBlock, stageBadge, table, tabs, textarea, timeline, toast,
} from "./components.js";
import { openItemsTables, paidInvoicesTable } from "./pages.js";

const VERIFIED_PRINT_STAGES = new Set(["Pending Approval", "Approved", "Submitted", "Accounting Submission Failed"]);

function printViewUrl(name, format, triggerPrint) {
	const q = new URLSearchParams({ doctype: "Payment Entry", name, format: format || "Standard", no_letterhead: "0" });
	if (triggerPrint) q.set("trigger_print", "1");
	return "/printview?" + q.toString();
}

function downloadPdfUrl(name, format) {
	const q = new URLSearchParams({ doctype: "Payment Entry", name, format: format || "Standard", no_letterhead: "0" });
	return "/api/method/frappe.utils.print_format.download_pdf?" + q.toString();
}

export function openPrintPreview(p, res) {
	const formats = (res.print_formats && res.print_formats.length) ? res.print_formats : [res.default_print_format || "Standard"];
	let fmt = res.default_print_format && formats.includes(res.default_print_format) ? res.default_print_format : formats[0];
	const frame = h("iframe", { class: "sx-print-frame", title: "Print preview for " + p.name, src: printViewUrl(p.name, fmt, false) });
	const pdfLink = h("a", { class: "sx-btn", href: downloadPdfUrl(p.name, fmt), target: "_blank", rel: "noopener" }, icon("file"), "Download PDF");
	const fullLink = h("a", { class: "sx-btn ghost", href: printViewUrl(p.name, fmt, true), target: "_blank", rel: "noopener" }, icon("external"), "Open full view");
	const sel = select(formats.map((f) => [f, f]), fmt, { on: { change: (e) => {
		fmt = e.target.value;
		frame.setAttribute("src", printViewUrl(p.name, fmt, false));
		pdfLink.setAttribute("href", downloadPdfUrl(p.name, fmt));
		fullLink.setAttribute("href", printViewUrl(p.name, fmt, true));
	} } });
	const body = h("div", { style: "display:grid;gap:12px" },
		h("div", { style: "display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap" },
			h("div", { style: "display:flex;align-items:center;gap:8px;min-width:240px" },
				h("span", { class: "sx-muted", style: "white-space:nowrap" }, "Print format:"), sel),
			h("span", { class: "sx-muted", style: "font-size:12px" }, "Default: " + (res.default_print_format || "Standard"))),
		frame);
	return modal({
		title: "Print payment: " + p.name, wide: true, body,
		actions: (close) => [
			button("Close", { onClick: close }),
			fullLink,
			pdfLink,
			button("Print", { variant: "primary", icon: "print", onClick: () => {
				try {
					if (frame.contentWindow && frame.contentWindow.print) {
						frame.contentWindow.focus();
						frame.contentWindow.print();
						return;
					}
				} catch (e) { /* fallback below */ }
				if (env.window && env.window.open) env.window.open(printViewUrl(p.name, fmt, true), "_blank", "noopener");
			} }),
		],
	});
}

// action id -> presentation and endpoint. The server decides which actions are allowed (workflow.allowed_actions).
export const ACTIONS = {
	submit_for_verification: { label: "Submit for verification", endpoint: "submit_for_verification", variant: "primary", icon: "send",
		confirm: "Send this payment to a verifier? It is locked against unreviewed changes: any later edit restarts the review." },
	verify: { label: "Verify and forward", endpoint: "verify", variant: "primary", icon: "verification", comment: true,
		confirm: "Confirm that you have checked this payment. It goes to an approver next." },
	return: { label: "Return for correction", endpoint: "return_to_creator", variant: "danger", icon: "return", reason: true,
		confirm: "The payment goes back to its creator with your reason." },
	approve: { label: "Approve", endpoint: "approve", variant: "primary", icon: "approval", comment: true,
		confirm: "Approve this payment. Approval and posting to accounts are recorded as separate events." },
	reject: { label: "Reject", endpoint: "reject", variant: "danger", icon: "rejected", reason: true,
		confirm: "Rejection is final for this Payment Entry. A new Payment Entry is needed to pay again." },
	retry_submission: { label: "Retry posting to accounts", endpoint: "retry_submission", variant: "primary", icon: "refresh",
		confirm: "Try posting this approved payment to accounts again. It can never be posted twice." },
};

// Result handling shared by every action. Returns "done" | "unknown" | "failed" | "auth".
export function actionOutcome(r) {
	if (r && r.ok) return "done";
	if (r && (r.session_ended || r.auth_problem)) return "auth";
	if (r && r.outcome_unknown) return "unknown";
	return "failed";
}

export async function runAction(app, actionId, payment, wf, opts = {}) {
	const spec = ACTIONS[actionId];
	if (!spec) return null;
	const answer = await (opts.confirm || confirmDialog)({ title: spec.label + ": " + payment, text: spec.confirm, confirmLabel: spec.label,
		danger: spec.variant === "danger", reason: spec.reason, comment: spec.comment });
	if (!answer) return null;
	const args = { payment_entry: payment, expected_version: wf.version || 0, idempotency_key: newKey() };
	if (spec.reason) args.reason = answer.reason;
	if (spec.comment && answer.comment) args.comment = answer.comment;
	const r = await apiPost(ACTION_API + spec.endpoint, args);
	const outcome = actionOutcome(r);
	if (outcome === "auth") app.handleAuth(r);
	else if (outcome === "done") toast(spec.label + ": done", "success");
	else if (outcome === "unknown") {
		// Never report a possibly-committed action as failed: the payment is reloaded so its true state is shown.
		modal({ title: "Result not confirmed", body: h("p", { style: "margin:0" }, "The server did not confirm the result. The action may already have been saved. The payment has been reloaded: check its current status before trying again. A repeated click cannot act twice."),
			actions: (close) => [button("OK", { variant: "primary", onClick: close })] });
	} else {
		const e = r.error || {};
		toast([e.what, e.why, e.action].filter(Boolean).join(" ") || "The action was not done.", "danger", 7000);
	}
	return outcome;
}

const STEPS = [["Submitted", ["Pending Verification", "Verification Completed", "Returned by Verifier", "Pending Approval", "Approved", "Rejected by Approver", "Accounting Submission Failed", "Submitted"]],
	["Verified", ["Pending Approval", "Approved", "Rejected by Approver", "Accounting Submission Failed", "Submitted"]],
	["Approved", ["Approved", "Accounting Submission Failed", "Submitted"]],
	["Posted", ["Submitted"]]];

export function progress(stage) {
	const failedAt = stage === "Rejected by Approver" ? 2 : stage === "Accounting Submission Failed" ? 3 : stage === "Returned by Verifier" ? 1 : -1;
	return h("div", { class: "sx-steps", "aria-label": "Workflow progress" }, STEPS.map(([label, done], i) => {
		const isDone = done.includes(stage) && i !== failedAt;
		const isCurrent = !isDone && (i === failedAt || (i > 0 && STEPS[i - 1][1].includes(stage)) || (i === 0 && stage === "Draft"));
		const cls = i === failedAt ? "failed" : isDone ? "done" : isCurrent ? "current" : null;
		return h("div", { class: ["sx-step", cls] }, h("div", { class: "sx-step-bar" }), label);
	}));
}

export async function paymentPage(app, root, name) {
	const back = env.window.history.length > 1 ? null : path("payments");
	app.crumbs([["Payments", back || path("payments")], name]);
	mount(root, skeletonBlock(12));
	const res = await apiGet(APP_API + "get_payment_workspace", { payment_entry: name });
	if (app.handleAuth(res)) return;
	if (!res.ok) {
		const nf = res.error && (res.error.code === "NOT_FOUND" || res.status === 404);
		return mount(root, nf ? emptyState("Payment not found", "It does not exist or you do not have access to it.", h("a", { class: "sx-btn", href: path("payments"), "data-link": "1" }, "Back to payments"), "search") : errorState(res, () => paymentPage(app, root, name)));
	}
	renderPayment(app, root, res);
}

export function renderPayment(app, root, res) {
	const p = res.payment;
	const wf = res.workflow;
	const ppl = res.people || {};
	const cur = p.paid_from_account_currency;
	const reload = () => paymentPage(app, root, p.name);
	const actionBar = h("div", { class: "sx-actions" });
	const allowed = (wf.allowed_actions || []).filter((a) => ACTIONS[a]);
	for (const a of allowed) {
		const spec = ACTIONS[a];
		const disabled = a === "retry_submission" && !res.financial_writes_enabled;
		const b = button(spec.label, { variant: spec.variant, icon: spec.icon, disabled, tip: disabled ? "Posting to accounts is disabled on this site." : null,
			onClick: async () => {
				setLoading(b, true);
				const outcome = await runAction(app, a, p.name, wf);
				setLoading(b, false);
				if (outcome && outcome !== "auth") reload();
			} });
		actionBar.appendChild(b);
	}
	const canPrint = res.can_print === true || (res.can_print === undefined && VERIFIED_PRINT_STAGES.has(wf.stage));
	if (canPrint) {
		actionBar.appendChild(button("Print", { icon: "print", variant: "ghost", onClick: () => openPrintPreview(p, res) }));
	}
	const canEditInErp = p.docstatus === 0 && (wf.stage === "Draft" || wf.stage === "Returned by Verifier");
	if (canEditInErp && (wf.creator ? wf.creator === app.session.user : p.owner === app.session.user)) {
		actionBar.appendChild(h("a", { class: "sx-btn ghost", href: res.desk_url, target: "_blank", rel: "noopener", "data-tip": "Payment details are edited on the SaarthiERP Payment Entry. Any edit restarts the review." }, icon("external"), "Edit in SaarthiERP"));
	}

	const hero = h("div", { class: "sx-detail-hero" },
		h("div", { style: "min-width:0" },
			h("div", { class: "sx-actions", style: "margin-bottom:6px" }, h("span", { class: "sx-muted" }, p.name), stageBadge(wf.stage, wf.display_status), p.docstatus === 1 ? badge("Posted", "success", true) : p.docstatus === 2 ? badge("Cancelled", "", true) : badge("Not posted", "", true)),
			h("div", { class: "sx-amount-xl sx-num" }, money(p.paid_amount, cur)),
			h("div", { class: "sx-sub", style: "margin-top:2px" }, "to ", h("a", { href: path("supplier", p.party), "data-link": "1" }, p.party_name || p.party), ` · ${p.company} · ${fmtDate(p.posting_date)}`)),
		actionBar);

	const banners = [];
	if (wf.stage === "Approved" && !res.financial_writes_enabled) banners.push(alertBox("info", "Approved, not posted.", "Posting to accounts is disabled on this site, so the approval is recorded but nothing is posted to the ledger."));
	if (wf.stage === "Accounting Submission Failed" && wf.submission_error) {
		const e = wf.submission_error;
		banners.push(alertBox("danger", e.what || "Posting to accounts failed.", [e.why, e.action].filter(Boolean).join(" ")));
	}
	if (wf.stage === "Returned by Verifier" && wf.return_reason) banners.push(alertBox("warning", "Returned for correction:", wf.return_reason));
	if (wf.stage === "Rejected by Approver") banners.push(alertBox("danger", "Rejected by " + personName(ppl, wf.rejected_by) + ":", wf.rejection_reason || ""));
	if (wf.stage === "Closed - Not Eligible") banners.push(alertBox("warning", "Review closed.", "This Payment Entry is no longer an outgoing supplier payment. The original creator can resubmit it once it is eligible again."));

	// tabs
	let tab = "details";
	const tabBar = h("div", {});
	const tabBody = h("div", {});
	const events = (res.events || []).slice();
	let nextStart = res.events_next_start;
	const open = openItemsTables(res.open_items || {});
	const renderTab = () => {
		mount(tabBar, tabs([["details", "Details"], ["allocation", "Invoices", (p.references || []).length], ["supplier", "Supplier"], ["documents", "Documents", (res.attachments || []).length], ["activity", "Activity", events.length + (nextStart ? "+" : "")]], tab, (id) => { tab = id; renderTab(); }));
		if (tab === "details") mount(tabBody, detailsTab(p, res));
		else if (tab === "allocation") mount(tabBody, allocationTab(p, res));
		else if (tab === "supplier") mount(tabBody, supplierTab(app, res, open));
		else if (tab === "documents") mount(tabBody, documentsTab(res));
		else {
			const more = nextStart ? button("Show more history", { onClick: async (e) => {
				const btn = e.currentTarget;
				setLoading(btn, true);
				const r = await apiGet(ACTION_API + "get_audit_history", { payment_entry: p.name, start: nextStart, limit: 200 });
				setLoading(btn, false);
				if (app.handleAuth(r)) return;
				if (!r.ok || !Array.isArray(r.events)) return toast("Could not load more history.", "danger");
				events.push(...r.events);
				nextStart = r.events.length === 200 ? nextStart + 200 : null;
				renderTab();
			} }) : null;
			mount(tabBody, timeline(events.slice().reverse(), ppl), more ? h("div", { style: "margin-top:8px" }, more) : null);
		}
	};

	const side = h("div", { style: "display:grid;gap:16px" },
		panel("Workflow", h("div", { style: "display:grid;gap:14px" }, progress(wf.stage), h("dl", { class: "sx-dl", style: "grid-template-columns:110px 1fr" },
			h("dt", {}, "Creator"), h("dd", {}, personName(ppl, wf.creator || p.owner)),
			h("dt", {}, "Submitted"), h("dd", {}, wf.last_submitted_on ? fmtDateTime(wf.last_submitted_on) : "—"),
			h("dt", {}, "Verifier"), h("dd", {}, wf.verifier ? `${personName(ppl, wf.verifier)} · ${relTime(wf.verified_on)}` : wf.stage === "Pending Verification" ? "Any eligible verifier" : "—"),
			h("dt", {}, "Approver"), h("dd", {}, wf.approver ? `${personName(ppl, wf.approver)} · ${relTime(wf.approved_on)}` : wf.stage === "Pending Approval" ? "Any eligible approver (not the creator, verifier or an editor)" : "—"),
			h("dt", {}, "Posting"), h("dd", {}, wf.submission_status || "—"),
			h("dt", {}, "Review cycle"), h("dd", {}, String(wf.cycle || 0)),
			wf.verification_comment ? [h("dt", {}, "Verifier note"), h("dd", {}, wf.verification_comment)] : null,
			wf.approval_comment ? [h("dt", {}, "Approver note"), h("dd", {}, wf.approval_comment)] : null))),
		panel("Recent payments to this supplier", (res.supplier_history || []).length
			? h("ul", { class: "sx-list-plain" }, res.supplier_history.slice(0, 5).map((r) => h("li", {},
				h("a", { href: path("payment", r.payment_entry), "data-link": "1" }, r.payment_entry), h("span", { class: "sx-num" }, money(r.payment.paid_amount, r.payment.currency)))))
			: h("p", { class: "sx-muted", style: "margin:0" }, "No other payments in your scope.")));

	mount(root, hero, banners.length ? h("div", { style: "display:grid;gap:10px;margin-bottom:16px" }, banners) : null,
		h("div", { class: "sx-grid main-side" }, h("section", { class: "sx-panel" }, h("div", { class: "sx-panel-body" }, tabBar, tabBody)), side));
	renderTab();
}

function detailsTab(p, res) {
	const cur = p.paid_from_account_currency;
	return h("div", { class: "sx-grid cols-2", style: "align-items:start" },
		h("div", {}, h("h3", { class: "sx-h3" }, "Payment"), h("dl", { class: "sx-dl" },
			h("dt", {}, "Payment type"), h("dd", {}, p.payment_type === "Pay" ? "Outgoing (Pay)" : p.payment_type),
			h("dt", {}, "Payment date"), h("dd", {}, fmtDate(p.posting_date)),
			h("dt", {}, "Amount"), h("dd", { class: "sx-num" }, money(p.paid_amount, cur)),
			h("dt", {}, "Allocated"), h("dd", { class: "sx-num" }, money(p.total_allocated_amount, cur)),
			h("dt", {}, "Unallocated (advance)"), h("dd", { class: "sx-num" }, money(p.unallocated_amount, cur)),
			h("dt", {}, "Currency"), h("dd", {}, cur || "—"),
			h("dt", {}, "Remarks"), h("dd", {}, p.remarks || "—"))),
		h("div", {}, h("h3", { class: "sx-h3" }, "Bank"), h("dl", { class: "sx-dl" },
			h("dt", {}, "Mode of payment"), h("dd", {}, p.mode_of_payment || "—"),
			h("dt", {}, "Paid from"), h("dd", {}, p.paid_from || "—"),
			h("dt", {}, "Paid to (payable)"), h("dd", {}, p.paid_to || "—"),
			h("dt", {}, "Reference / UTR"), h("dd", {}, p.reference_no || "—"),
			h("dt", {}, "Reference date"), h("dd", {}, fmtDate(p.reference_date)),
			h("dt", {}, "Company"), h("dd", {}, p.company)),
			(p.deductions || []).length ? [h("h3", { class: "sx-h3", style: "margin-top:18px" }, "Deductions"), h("ul", { class: "sx-list-plain" }, p.deductions.map((d) => h("li", {}, h("span", {}, d.account), h("span", { class: "sx-num" }, money(d.amount, cur)))))] : null));
}

function allocationTab(p, res) {
	const refs = p.references || [];
	const proc = {};
	for (const x of res.procurement || []) proc[x.invoice] = x;
	if (!refs.length) return emptyState("No invoice allocation", "This payment is an advance: the full amount stays unallocated until it is matched to invoices.", null, "file");
	return table([
		{ key: "r", label: "Document", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.reference_name), h("div", { class: "sx-cell-sub" }, r.reference_doctype)) },
		{ key: "po", label: "PO / receipt", render: (r) => { const x = proc[r.reference_name]; return x ? h("div", { class: "sx-cell-sub" }, [...x.purchase_orders, ...x.purchase_receipts].join(", ") || (x.bill_no ? "Bill " + x.bill_no : "—")) : "—"; } },
		{ key: "d", label: "Due", render: (r) => fmtDate(r.due_date) },
		{ key: "t", label: "Invoice total", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.total_amount, p.paid_from_account_currency)) },
		{ key: "o", label: "Outstanding", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.outstanding_amount, p.paid_from_account_currency)) },
		{ key: "a", label: "Allocated", num: true, render: (r) => h("strong", { class: "sx-num" }, money(r.allocated_amount, p.paid_from_account_currency)) },
	], refs);
}

function supplierTab(app, res, open) {
	const s = res.supplier || {};
	return h("div", { style: "display:grid;gap:18px" },
		h("div", { style: "display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap" },
			h("dl", { class: "sx-dl" }, h("dt", {}, "Supplier"), h("dd", {}, s.supplier_name || res.payment.party_name || res.payment.party),
				h("dt", {}, "Group"), h("dd", {}, s.supplier_group || "—"), h("dt", {}, "Type"), h("dd", {}, s.supplier_type || "—"), h("dt", {}, "Country"), h("dd", {}, s.country || "—")),
			h("a", { class: "sx-btn sm", href: path("supplier", res.payment.party), "data-link": "1" }, "Supplier profile")),
		h("div", {}, h("h3", { class: "sx-h3" }, "Outstanding invoices (this company)"), open.invoices),
		h("div", {}, h("h3", { class: "sx-h3" }, "Previous advances with unallocated balance"), open.advances));
}

function documentsTab(res) {
	const files = res.attachments || [];
	if (!files.length) return emptyState("No supporting documents", "Files attached to the Payment Entry in SaarthiERP appear here.", null, "file");
	return h("div", { style: "display:grid;gap:8px" }, files.map((f) => {
		const safe = typeof f.file_url === "string" && /^\/(private\/)?files\//.test(f.file_url);
		const isImg = safe && /\.(png|jpe?g|gif|webp)$/i.test(f.file_url);
		return h("div", { class: "sx-file" }, icon("file"),
			h("div", { style: "flex:1;min-width:0" }, h("div", { class: "sx-cell-main", style: "overflow:hidden;text-overflow:ellipsis" }, f.file_name || f.file_url), h("div", { class: "sx-cell-sub" }, `${f.is_private ? "Private" : "Public"} · ${fmtDateTime(f.creation)}`)),
			isImg ? h("img", { src: f.file_url, alt: "", style: "width:44px;height:44px;object-fit:cover;border-radius:6px;border:1px solid var(--sx-border)" }) : null,
			safe ? h("a", { class: "sx-btn sm", href: f.file_url, target: "_blank", rel: "noopener" }, "Open") : null);
	}));
}

// ------------------------------------------------------------------ new payment (draft)
export function allocationTotals(rows) {
	let total = 0;
	for (const r of rows) if (r.selected) total += Number(r.allocated || 0);
	return Math.round(total * 100) / 100;
}

// 0.2.0-rc.4 (D-2): the server says, per company, whether a mode's paying account is a Bank account (ERPNext then
// requires reference number and date). The mode's own name or "type" is not reliable.
export function referenceRequired(modes, modeName, company) {
	const mode = (modes || []).find((m) => m.name === modeName);
	return Boolean(mode && mode.reference_required && company && mode.reference_required[company]);
}

export function accountMissing(modes, modeName, company) {
	const mode = (modes || []).find((m) => m.name === modeName);
	return Boolean(mode && mode.account_configured && company && mode.account_configured[company] === false);
}

export function validateDraft(st, extraSpecs = [], modes = []) {
	const errs = {};
	if (referenceRequired(modes, st.mode_of_payment, st.company)) {
		if (!st.reference_no) errs.reference_no = "Required: this mode pays from a bank account.";
		if (!st.reference_date) errs.reference_date = "Required: this mode pays from a bank account.";
	}
	for (const spec of extraSpecs) {
		const v = (st.extra || {})[spec.fieldname];
		if (v === undefined || v === null || v === "") errs["extra:" + spec.fieldname] = "Required by your organisation.";
	}
	if (!st.company) errs.company = "Choose a company.";
	if (!st.supplier) errs.supplier = "Choose a supplier.";
	if (!st.mode_of_payment) errs.mode_of_payment = "Choose a mode of payment.";
	else if (accountMissing(modes, st.mode_of_payment, st.company)) errs.mode_of_payment = "This mode of payment has no default account for the company.";
	if (!st.posting_date) errs.posting_date = "Enter the payment date.";
	const amount = Number(st.paid_amount);
	if (!(amount > 0)) errs.paid_amount = "Enter an amount greater than zero.";
	const selected = st.rows.filter((r) => r.selected);
	if (st.kind === "invoice" && !selected.length) errs.allocations = "Select at least one invoice, or choose an advance payment.";
	for (const r of selected) {
		const a = Number(r.allocated);
		if (!(a > 0)) errs.allocations = `Enter an amount for ${r.name}.`;
		else if (a > Number(r.outstanding_amount) + 0.001) errs.allocations = `${r.name}: allocation exceeds the outstanding amount.`;
	}
	if (amount > 0 && allocationTotals(st.rows) > amount + 0.001) errs.allocations = "Allocated total exceeds the payment amount.";
	return errs;
}

export async function newPaymentPage(app, root) {
	app.crumbs([["Payments", path("payments")], "New payment"]);
	mount(root, skeletonBlock(8));
	const ctx = await apiGet(APP_API + "get_creation_context");
	if (app.handleAuth(ctx)) return;
	if (!ctx.ok) return mount(root, errorState(ctx, () => newPaymentPage(app, root)));
	if (!ctx.companies.length) return mount(root, emptyState("No company assigned", "You need a Company permission to create payments. Ask your administrator.", null, "lock"));
	const st = { company: ctx.companies.length === 1 ? ctx.companies[0].name : "", supplier: "", supplier_name: "", mode_of_payment: "", posting_date: ctx.today,
		kind: "invoice", paid_amount: "", reference_no: "", reference_date: "", remarks: "", rows: [], advances: [], paid_invoices: [], extra: {} };
	const extraSpecs = ctx.extra_fields || [];
	if ((ctx.unsupported_fields || []).length) {
		return mount(root, emptyState("Create this payment in SaarthiERP", `Your organisation requires fields this application cannot collect yet: ${ctx.unsupported_fields.join(", ")}.`,
			h("a", { class: "sx-btn", href: "/desk/payment-entry/new", target: "_blank", rel: "noopener" }, icon("external"), "Open SaarthiERP"), "file"));
	}
	const currency = () => (ctx.companies.find((c) => c.name === st.company) || {}).default_currency || "";

	const companySel = select([["", "Choose company"], ...ctx.companies.map((c) => [c.name, c.name])], st.company, { on: { change: (e) => { st.company = e.target.value; refreshReference(); loadOpen(); } } });
	const modeSel = select([["", "Choose mode of payment"], ...ctx.modes_of_payment.map((m) => [m.name, m.name])], "", { on: { change: (e) => { st.mode_of_payment = e.target.value; refreshReference(); } } });
	const supInput = input({ placeholder: "Search supplier by name or ID" });
	supInput.setAttribute("role", "combobox");
	supInput.setAttribute("aria-autocomplete", "list");
	const supList = h("div", { class: "sx-menu", style: "display:none;left:0;right:auto;width:100%;max-height:260px;overflow-y:auto", role: "listbox" });
	const supWrap = h("div", { class: "sx-rel" }, supInput, supList);
	const dateIn = input({ type: "date", value: st.posting_date });
	dateIn.addEventListener("change", () => { st.posting_date = dateIn.value; });
	const amountIn = input({ num: true, placeholder: "0.00" });
	amountIn.addEventListener("input", () => { st.paid_amount = amountIn.value.trim(); renderSummary(); });
	const refNo = input({ placeholder: "Cheque / UTR number", maxlength: 140 });
	refNo.addEventListener("input", () => { st.reference_no = refNo.value.trim(); });
	const refDate = input({ type: "date" });
	refDate.addEventListener("change", () => { st.reference_date = refDate.value; });
	const remarks = textarea({ placeholder: "Optional remarks" });
	remarks.addEventListener("input", () => { st.remarks = remarks.value; });
	const fields = {
		company: field("Company", companySel, { required: true }),
		supplier: field("Supplier", supWrap, { required: true }),
		mode_of_payment: field("Mode of payment", modeSel, { required: true, hint: "Its default account for the company is used as the paying bank account." }),
		posting_date: field("Payment date", dateIn, { required: true }),
		paid_amount: field("Payment amount", amountIn, { required: true }),
		reference_no: field("Reference / UTR no.", refNo, { hint: "Required when the payment is made from a bank account." }),
		reference_date: field("Reference date", refDate),
	};
	function refreshReference() {
		const missing = accountMissing(ctx.modes_of_payment, st.mode_of_payment, st.company);
		fields.mode_of_payment.setError(missing ? "This mode of payment has no default account for the company." : "");
		const req = referenceRequired(ctx.modes_of_payment, st.mode_of_payment, st.company);
		fields.reference_no.setRequired(req, req ? "Required: this mode pays from a bank account." : "Not required for this mode of payment.");
		fields.reference_date.setRequired(req);
		if (!req) { fields.reference_no.setError(""); fields.reference_date.setError(""); }
	}
	const extraFields = extraSpecs.map((spec) => {
		let ctl;
		const set = (v) => { st.extra[spec.fieldname] = v; };
		if (spec.fieldtype === "Select") ctl = select([["", "Choose…"], ...spec.options.map((o) => [o, o])], "", { on: { change: (e) => set(e.target.value) } });
		else if (spec.fieldtype === "Link" && spec.has_more) {
			const linkIn = input({ placeholder: `Search ${spec.label}…`, maxlength: 140 });
			linkIn.setAttribute("role", "combobox");
			linkIn.setAttribute("aria-autocomplete", "list");
			const linkList = h("div", { class: "sx-menu", style: "display:none;left:0;right:auto;width:100%;max-height:240px;overflow-y:auto", role: "listbox" });
			const searchLink = debounce(async () => {
				const qv = linkIn.value.trim();
				const r = await apiGet(APP_API + "search_extra_link", { fieldname: spec.fieldname, query: qv || null });
				if (app.handleAuth(r)) return;
				if (!r.ok) return;
				linkList.style.display = r.items.length ? "block" : "none";
				mount(linkList, r.items.map((opt) => h("button", { type: "button", class: "sx-menu-item", role: "option", on: { click: () => {
					set(opt); linkIn.value = opt; linkList.style.display = "none";
				} } }, opt)));
			}, 250);
			linkIn.addEventListener("input", () => { set(""); searchLink(); });
			linkIn.addEventListener("focus", () => searchLink());
			ctl = h("div", { class: "sx-rel" }, linkIn, linkList);
			const closeLink = (e) => {
				if (!ctl.parentNode) { env.document.removeEventListener("click", closeLink); return; }
				if (!(e.target && ctl.contains && ctl.contains(e.target))) linkList.style.display = "none";
			};
			env.document.addEventListener("click", closeLink);
		}
		else if (spec.fieldtype === "Link" && (spec.choices || []).length) ctl = select([["", "Choose…"], ...spec.choices.map((o) => [o, o])], "", { on: { change: (e) => set(e.target.value) } });
		else if (spec.fieldtype === "Check") ctl = select([["", "Choose…"], ["1", "Yes"], ["0", "No"]], "", { on: { change: (e) => set(e.target.value) } });
		else if (spec.fieldtype === "Date") { ctl = input({ type: "date" }); ctl.addEventListener("change", () => set(ctl.value)); }
		else if (["Int", "Float", "Currency"].includes(spec.fieldtype)) { ctl = input({ num: true }); ctl.addEventListener("input", () => set(ctl.value.trim())); }
		else if (spec.fieldtype === "Small Text" || spec.fieldtype === "Text") { ctl = textarea({}); ctl.addEventListener("input", () => set(ctl.value)); }
		else { ctl = input({ maxlength: 140 }); ctl.addEventListener("input", () => set(ctl.value.trim())); }
		const f = field(spec.label, ctl, { required: true, hint: spec.description || null });
		fields["extra:" + spec.fieldname] = f;
		return f;
	});
	const kindHost = h("div", {});
	const invHost = h("div", {});
	const advHost = h("div", {});
	const paidHost = h("div", {});
	const summary = h("div", {});
	const allocErr = h("div", { class: "sx-error-text", role: "alert" });

	const renderKind = () => mount(kindHost, segment([["invoice", "Pay invoices"], ["advance", "Advance / deposit"]], st.kind, (id) => { st.kind = id; if (id === "advance") st.rows.forEach((r) => { r.selected = false; }); renderKind(); renderInvoices(); renderSummary(); }));

	const searchSup = debounce(async () => {
		const qv = supInput.value.trim();
		const r = await apiGet(APP_API + "search_suppliers", { query: qv || null });
		if (app.handleAuth(r)) return;
		if (!r.ok) return;
		supList.style.display = r.items.length ? "block" : "none";
		mount(supList, r.items.map((s) => h("button", { type: "button", class: "sx-menu-item", role: "option", on: { click: () => {
			st.supplier = s.name; st.supplier_name = s.supplier_name; supInput.value = `${s.supplier_name} (${s.name})`; supList.style.display = "none"; loadOpen();
		} } }, h("span", {}, s.supplier_name, h("span", { class: "sx-muted" }, " · " + s.name)), s.on_hold ? badge("On hold", "warning") : null)));
	}, 300);
	supInput.addEventListener("input", () => { st.supplier = ""; searchSup(); });
	supInput.addEventListener("focus", () => searchSup());
	const closeSup = (e) => {
		if (!supWrap.parentNode) { env.document.removeEventListener("click", closeSup); return; }
		if (!(e.target && supWrap.contains && supWrap.contains(e.target))) supList.style.display = "none";
	};
	env.document.addEventListener("click", closeSup);

	async function loadOpen() {
		st.rows = []; st.advances = []; st.paid_invoices = [];
		if (!st.supplier || !st.company) { renderInvoices(); renderSummary(); return; }
		mount(invHost, skeletonBlock(3));
		mount(paidHost, skeletonBlock(3));
		const r = await apiGet(APP_API + "get_supplier_open_items", { supplier: st.supplier, company: st.company });
		if (app.handleAuth(r)) return;
		if (!r.ok) { mount(paidHost); return mount(invHost, errorState(r, loadOpen)); }
		st.rows = r.invoices.map((i) => ({ ...i, selected: false, allocated: i.outstanding_amount }));
		st.advances = r.advances;
		st.paid_invoices = r.paid_invoices || [];
		renderInvoices(); renderSummary();
	}

	function renderInvoices() {
		if (!st.supplier || !st.company) {
			mount(advHost);
			mount(paidHost, h("p", { class: "sx-muted", style: "margin:0" }, "Choose a company and supplier to see the previous 5 paid invoices and aging."));
			return mount(invHost, h("p", { class: "sx-muted", style: "margin:0" }, "Choose a company and supplier to see outstanding invoices and previous advances."));
		}
		if (st.kind === "advance") mount(invHost, alertBox("info", "Advance payment.", "The full amount is recorded as an unallocated advance to the supplier. It can be matched to invoices later in SaarthiERP."));
		else if (!st.rows.length) mount(invHost, emptyState("No outstanding invoices", "This supplier has no submitted purchase invoices with a balance in this company. Use an advance payment instead.", null, "file"));
		else mount(invHost, table([
			{ key: "sel", label: "Pay", render: (r) => { const cb = h("input", { type: "checkbox", checked: r.selected, "aria-label": "Pay " + r.name }); cb.addEventListener("change", () => { r.selected = cb.checked; renderSummary(); }); return cb; } },
			{ key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, (r.bill_no ? "Bill " + r.bill_no + " · " : "") + "due " + fmtDate(r.due_date))) },
			{ key: "o", label: "Outstanding", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.outstanding_amount, r.currency)) },
			{ key: "a", label: "Allocate", num: true, render: (r) => { const i = input({ num: true, value: r.allocated }); i.setAttribute("aria-label", "Allocate to " + r.name); i.style.width = "130px"; i.addEventListener("input", () => { r.allocated = i.value; if (Number(i.value) > 0) r.selected = true; renderSummary(); }); return i; } },
		], st.rows, { cards: false }));
		mount(advHost, st.advances.length ? h("div", { style: "margin-top:16px" }, h("h3", { class: "sx-h3" }, "Previous advances with unallocated balance"),
			h("ul", { class: "sx-list-plain" }, st.advances.map((a) => h("li", {}, h("span", {}, a.name, h("span", { class: "sx-muted" }, " · " + fmtDate(a.posting_date))), h("strong", { class: "sx-num" }, money(a.unallocated_amount, a.paid_from_account_currency))))),
			h("p", { class: "sx-muted", style: "font-size:12px" }, "Shown for reference. Allocating existing advances to invoices is done in SaarthiERP (Payment Reconciliation).")) : null);
		mount(paidHost, paidInvoicesTable(st.paid_invoices));
	}

	function renderSummary() {
		const alloc = allocationTotals(st.rows);
		const amount = Number(st.paid_amount) || 0;
		const c = currency();
		mount(summary, h("ul", { class: "sx-list-plain" },
			h("li", {}, h("span", {}, "Payment amount"), h("strong", { class: "sx-num" }, money(amount, c))),
			h("li", {}, h("span", {}, "Allocated to invoices"), h("span", { class: "sx-num" }, money(alloc, c))),
			h("li", {}, h("span", {}, "Unallocated (advance)"), h("span", { class: "sx-num", style: amount - alloc < 0 ? "color:var(--sx-danger)" : null }, money(amount - alloc, c)))),
			st.kind === "invoice" && alloc > 0 && Math.abs(alloc - amount) > 0.001 ? button("Set amount to allocated total", { size: "sm", variant: "ghost", onClick: () => { st.paid_amount = String(alloc); amountIn.value = String(alloc); renderSummary(); } }) : null);
	}

	const createBtn = button("Create draft payment", { variant: "primary", icon: "check", onClick: async () => {
		const errs = validateDraft(st, extraSpecs, ctx.modes_of_payment);
		for (const [k, f] of Object.entries(fields)) f.setError(errs[k] || "");
		mount(allocErr, errs.allocations || "");
		if (Object.keys(errs).length) { toast("Check the highlighted fields.", "warning"); return; }
		setLoading(createBtn, true);
		const payload = { company: st.company, kind: st.kind, supplier: st.supplier, mode_of_payment: st.mode_of_payment, posting_date: st.posting_date,
			paid_amount: st.paid_amount, reference_no: st.reference_no || null, reference_date: st.reference_date || null, remarks: st.remarks || null, extra: st.extra,
			allocations: st.kind === "invoice" ? st.rows.filter((r) => r.selected).map((r) => ({ invoice: r.name, allocated_amount: r.allocated })) : [] };
		const r = await apiPost(APP_API + "create_payment", { data: payload });
		setLoading(createBtn, false);
		if (app.handleAuth(r)) return;
		if (r.ok) { toast("Draft payment " + r.payment_entry + " created. Submit it for verification when ready."); app.go(path("payment", r.payment_entry)); return; }
		if (r.outcome_unknown) {
			modal({ title: "Result not confirmed", body: h("p", { style: "margin:0" }, "The server did not confirm whether the draft was created. Check your drafts in Payments before creating it again."), actions: (close) => [button("Open payments", { variant: "primary", onClick: () => { close(); app.go(path("payments")); } })] });
			return;
		}
		const e = r.error || {};
		toast([e.what, e.why, e.action].filter(Boolean).join(" "), "danger", 9000);
	} });

	mount(root,
		h("div", { class: "sx-page-head" }, h("div", {}, h("h1", {}, "New payment"), h("p", {}, "Create a draft supplier payment. It is reviewed by a verifier and an approver before anything is posted."))),
		!ctx.financial_writes_enabled ? h("div", { style: "margin-bottom:16px" }, alertBox("info", "Posting to accounts is disabled on this site.", "Payments can be created and reviewed; approved payments are not posted to the ledger.")) : null,
		h("div", { class: "sx-grid main-side" },
			h("div", { style: "display:grid;gap:16px" },
				panel("Payment", h("div", { class: "sx-form-grid" }, fields.company, fields.supplier, fields.mode_of_payment, fields.posting_date,
					h("div", { class: "sx-field full" }, h("label", {}, "Payment type"), kindHost), fields.paid_amount,
					fields.reference_no, fields.reference_date, field("Remarks", remarks, { full: true }))),
				extraFields.length ? panel("Additional details required by your organisation", h("div", { class: "sx-form-grid" }, extraFields)) : null,
				panel("Invoice allocation", h("div", {}, invHost, allocErr, advHost)),
				panel("Previous 5 paid invoices & aging", paidHost)),
			h("div", { style: "display:grid;gap:16px;position:sticky;top:76px" },
				panel("Summary", h("div", { style: "display:grid;gap:12px" }, summary, createBtn, h("p", { class: "sx-muted", style: "margin:0;font-size:12px" }, "Creates a draft Payment Entry with SaarthiERP's standard validation. Nothing is submitted or posted."))))));
	renderKind(); renderInvoices(); renderSummary(); refreshReference();
}

