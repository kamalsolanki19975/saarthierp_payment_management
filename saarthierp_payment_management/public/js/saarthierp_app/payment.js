// Payment detail workspace and draft payment creation.
import { ACTION_API, APP_API, apiGet, apiPost, debounce, env, fmtDate, fmtDateTime, h, icon, money, mount, newKey, path, relTime } from "./core.js";
import {
	alertBox, badge, button, confirmDialog, emptyState, errorState, field, input, modal, pager, panel, personName, segment,
	select, setLoading, skeletonBlock, stageBadge, table, tabs, textarea, timeline, toast,
} from "./components.js";
import { openItemsTables, paidInvoicesTable } from "./pages.js";

const POST_APPROVAL_STAGES = new Set(["Approved", "Submitted", "Accounting Submission Failed"]);
const CREATOR_CHECKPOINTS = new Set(["price_check", "attachment_check"]);
const VERIFIER_CHECKPOINTS = new Set([
	"quality_check", "quantity_check", "ledger_check", "no_debit_note_applied", "costing_check",
]);

function printViewUrl(name, format, triggerPrint) {
	const q = new URLSearchParams({ doctype: "Payment Entry", name, format: format || "Standard", no_letterhead: "0" });
	if (triggerPrint) q.set("trigger_print", "1");
	return "/printview?" + q.toString();
}

function downloadPdfUrl(name, format) {
	const q = new URLSearchParams({ doctype: "Payment Entry", name, format: format || "Standard", no_letterhead: "0" });
	return "/api/method/frappe.utils.print_format.download_pdf?" + q.toString();
}

function dateOneMonthBefore(value) {
	const [year, month, day] = value.split("-").map(Number);
	const priorMonth = new Date(Date.UTC(year, month - 2, 1));
	const lastDay = new Date(Date.UTC(priorMonth.getUTCFullYear(), priorMonth.getUTCMonth() + 1, 0)).getUTCDate();
	priorMonth.setUTCDate(Math.min(day, lastDay));
	return priorMonth.toISOString().slice(0, 10);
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
	update_checkpoints: { label: "Save checkpoint changes", endpoint: "update_checkpoints", variant: "primary", icon: "check",
		confirm: "Save the changed checkpoints? The Administrator change will be recorded in the audit history." },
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
	if (["submit_for_verification", "verify", "update_checkpoints"].includes(actionId) && opts.checkpoints) {
		args.checkpoints = opts.checkpoints;
	}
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
	const hasReference = (doctype) => (p.references || []).some((r) => r.reference_doctype === doctype);
	const checkpointKeys = [];
	if (hasReference("Purchase Invoice")) checkpointKeys.push(
		"quality_check", "quantity_check", "price_check", "ledger_check", "no_debit_note_applied", "attachment_check");
	if (hasReference("Purchase Order")) checkpointKeys.push("price_check", "costing_check", "attachment_check");
	const allowedActions = wf.allowed_actions || [];
	const creatorCanSetCheckpoints = allowedActions.includes("submit_for_verification");
	const verifierCanSetCheckpoints = allowedActions.includes("verify");
	const administratorCanSetCheckpoints = allowedActions.includes("update_checkpoints");
	const activeCheckpointKeys = [...new Set(checkpointKeys)].filter((key) =>
		creatorCanSetCheckpoints || verifierCanSetCheckpoints || administratorCanSetCheckpoints || Object.hasOwn(wf, key));
	const editableCheckpointKeys = new Set(administratorCanSetCheckpoints ? activeCheckpointKeys
		: creatorCanSetCheckpoints ? CREATOR_CHECKPOINTS
			: verifierCanSetCheckpoints ? VERIFIER_CHECKPOINTS : []);
	const creatorCheckpointKeys = activeCheckpointKeys.filter((key) => CREATOR_CHECKPOINTS.has(key));
	const verifierCheckpointKeys = activeCheckpointKeys.filter((key) => VERIFIER_CHECKPOINTS.has(key));
	const verifierRequestKeys = activeCheckpointKeys.filter((key) => key !== "attachment_check" || hasReference("Purchase Order"));
	const checkpointDraft = Object.fromEntries(activeCheckpointKeys.map((key) => [key, Boolean(wf[key])]));
	const allCheckpointsChecked = (keys) => keys.every((key) => checkpointDraft[key] === true);
	const gatedReviewButtons = new Map();
	const checkpointRequirements = (action) => {
		if (action === "submit_for_verification") return creatorCheckpointKeys;
		if (action === "verify") return [...creatorCheckpointKeys, ...verifierCheckpointKeys];
		if (action === "approve") return activeCheckpointKeys;
		return [];
	};
	const checkpointMessage = (action) => action === "submit_for_verification"
		? "Check Price Check and Attachment Check before submitting for verification."
		: action === "verify" ? "The creator must set Price Check and Attachment Check; complete the remaining checkpoints before verification."
			: "All applicable checkpoints must be complete before approval.";
	let checkpointUpdateButton = null;
	const syncReviewButtons = () => {
		for (const [action, reviewButton] of gatedReviewButtons) {
			const blocked = !allCheckpointsChecked(checkpointRequirements(action));
			const tip = blocked ? checkpointMessage(action) : "";
			reviewButton.disabled = blocked;
			reviewButton.setAttribute("aria-disabled", String(blocked));
			reviewButton.setAttribute("data-tip", tip);
			reviewButton.setAttribute("title", tip);
		}
		if (checkpointUpdateButton) {
			const changed = activeCheckpointKeys.some((key) => checkpointDraft[key] !== Boolean(wf[key]));
			checkpointUpdateButton.disabled = !changed;
			checkpointUpdateButton.setAttribute("aria-disabled", String(!changed));
			checkpointUpdateButton.setAttribute("data-tip", changed ? "" : "Change at least one checkpoint before saving.");
			checkpointUpdateButton.setAttribute("title", changed ? "" : "Change at least one checkpoint before saving.");
		}
	};
	const cur = p.paid_from_account_currency;
	const reload = () => paymentPage(app, root, p.name);
	const actionBar = h("div", { class: "sx-actions" });
	const allowed = allowedActions.filter((a) => ACTIONS[a]
		&& (a !== "update_checkpoints" || activeCheckpointKeys.length > 0));
	for (const a of allowed) {
		const spec = ACTIONS[a];
		const requiredCheckpoints = checkpointRequirements(a);
		const checkpointBlocked = requiredCheckpoints.length > 0 && !allCheckpointsChecked(requiredCheckpoints);
		const checkpointChanges = activeCheckpointKeys.filter((key) => checkpointDraft[key] !== Boolean(wf[key]));
		const noCheckpointChanges = a === "update_checkpoints" && checkpointChanges.length === 0;
		const disabled = (a === "retry_submission" && !res.financial_writes_enabled)
			|| checkpointBlocked || noCheckpointChanges;
		const tip = a === "retry_submission" && !res.financial_writes_enabled
			? "Posting to accounts is disabled on this site."
			: checkpointBlocked ? checkpointMessage(a)
				: noCheckpointChanges ? "Change at least one checkpoint before saving." : null;
		const b = button(spec.label, { variant: spec.variant, icon: spec.icon, disabled, tip,
			onClick: async () => {
				setLoading(b, true);
				const checkpointKeysForAction = a === "submit_for_verification" ? creatorCheckpointKeys
					: a === "verify" ? verifierRequestKeys
						: a === "update_checkpoints" ? activeCheckpointKeys.filter(
							(key) => checkpointDraft[key] !== Boolean(wf[key])) : [];
				const outcome = await runAction(app, a, p.name, wf, {
					checkpoints: checkpointKeysForAction.length
						? Object.fromEntries(checkpointKeysForAction.map((key) => [key, checkpointDraft[key]]))
						: undefined,
				});
				setLoading(b, false);
				if (outcome && outcome !== "auth") reload();
			} });
		if (a === "update_checkpoints") checkpointUpdateButton = b;
		if (["submit_for_verification", "verify", "approve"].includes(a)) gatedReviewButtons.set(a, b);
		actionBar.appendChild(b);
	}
	syncReviewButtons();
	const canPrint = POST_APPROVAL_STAGES.has(wf.stage) && res.can_print !== false;
	if (canPrint) {
		actionBar.appendChild(button("Print", { icon: "print", variant: "ghost", onClick: () => openPrintPreview(p, res) }));
		if (p.party_type === "Supplier" && p.party && p.company) {
			actionBar.appendChild(button("Supplier Ledger", { icon: "file", variant: "ghost", onClick: () => openLedgerReport("supplier") }));
			actionBar.appendChild(button("General Ledger", { icon: "file", variant: "ghost", onClick: () => openLedgerReport("general") }));
		}
	}
	const canEditInErp = p.docstatus === 0 && (wf.stage === "Draft" || wf.stage === "Returned by Verifier");
	if (canEditInErp && (wf.creator ? wf.creator === app.session.user : p.owner === app.session.user)) {
		actionBar.appendChild(h("a", { class: "sx-btn ghost", href: res.desk_url, target: "_blank", rel: "noopener", "data-tip": "Payment details are edited on the SaarthiERP Payment Entry. Any edit restarts the review." }, icon("external"), "Edit in SaarthiERP"));
	}

	const hero = h("div", { class: "sx-detail-hero" },
		h("div", { style: "min-width:0" },
			h("div", { class: "sx-actions", style: "margin-bottom:6px" }, h("span", { class: "sx-muted" }, p.name), stageBadge(wf.stage, wf.display_status), p.docstatus === 1 ? badge("Posted", "success", true) : p.docstatus === 2 ? badge("Cancelled", "", true) : badge("Not posted", "", true)),
			h("div", { class: "sx-amount-xl sx-num" }, money(p.paid_amount, cur)),
			h("div", { class: "sx-sub", style: "margin-top:2px" }, "to ", h("a", { href: path("supplier", p.party), "data-link": "1" }, p.party_name || p.party),
				p.favouring_name ? ` · Favouring Name: ${p.favouring_name}` : null, ` · ${p.company} · ${fmtDate(p.posting_date)}`)),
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
	const ledgerDates = { from: dateOneMonthBefore(p.posting_date), to: p.posting_date };
	const ledgerPages = {
		supplier: { columns: [], items: [], start: 0, limit: 50, matching: 0, has_more: false, loaded: false, loading: false, error: null },
		general: { columns: [], items: [], start: 0, limit: 50, matching: 0, has_more: false, loaded: false, loading: false, error: null },
	};
	const ledgerRequests = { supplier: 0, general: 0 };
	let renderLedgerModal = null;
	let ledgerDialog = null;
	async function loadLedger(type, start = 0) {
		const page = ledgerPages[type];
		const request = ++ledgerRequests[type];
		page.start = start;
		page.loading = true;
		page.error = null;
		if (renderLedgerModal) renderLedgerModal();
		const result = await apiGet(APP_API + "get_payment_ledger_page", {
			payment_entry: p.name, report_type: type, from_date: ledgerDates.from, to_date: ledgerDates.to, start, limit: 50,
			refresh: start === 0 ? 1 : 0,
		});
		if (request !== ledgerRequests[type]) return;
		if (app.handleAuth(result)) { page.loading = false; return; }
		page.loading = false;
		page.loaded = true;
		if (!result.ok) page.error = result;
		else Object.assign(page, result);
		if (renderLedgerModal) renderLedgerModal();
	}
	function ledgerTableColumns(columns, rows) {
		const reportColumns = (columns || []).filter((column) => column.fieldname && !column.hidden);
		const visibleColumns = reportColumns.length ? reportColumns
			: [...new Set(rows.flatMap((row) => Object.keys(row)))].map((fieldname) => ({ fieldname, label: fieldname }));
		return visibleColumns.map((column) => {
			const numeric = ["Currency", "Float", "Int", "Percent"].includes(column.fieldtype);
			return {
				key: column.fieldname,
				label: column.label || column.fieldname,
				num: numeric,
				render: (row) => {
					const value = row[column.fieldname];
					if (value === null || value === undefined || value === "") return "—";
					if (column.fieldtype === "Currency") {
						return money(value, row[column.options] || row.currency || row.presentation_currency || row.account_currency);
					}
					if (column.fieldtype === "Date") return fmtDate(value) || String(value);
					return String(value);
				},
			};
		});
	}
	function ledgerReport(type, updateFullLink) {
		const page = ledgerPages[type];
		const reportName = type === "supplier" ? "Supplier Ledger Summary" : "General Ledger";
		const from = input({ type: "date", value: ledgerDates.from });
		from.setAttribute("aria-label", "From date");
		from.addEventListener("change", () => { ledgerDates.from = from.value; updateFullLink(); });
		const to = input({ type: "date", value: ledgerDates.to });
		to.setAttribute("aria-label", "To date");
		to.addEventListener("change", () => { ledgerDates.to = to.value; updateFullLink(); });
		const filters = h("div", { class: "sx-toolbar" }, field("From date", from), field("To date", to),
			button("Run report", { size: "sm", variant: "primary", onClick: () => loadLedger(type, 0) }));
		let reportRows;
		if (page.error) reportRows = errorState(page.error, () => loadLedger(type, page.start));
		else if (page.loading) reportRows = skeletonBlock(8);
		else if (!page.loaded) reportRows = emptyState("Choose a date range", "Run the report to see ledger activity for this payment's supplier and company.", null, "overview");
		else if (!page.items.length) reportRows = emptyState("No ledger entries", `No ${reportName} rows were found for this date range.`, null, "overview");
		else {
			const rows = table(ledgerTableColumns(page.columns, page.items), page.items);
			reportRows = h("div", { style: "display:grid;gap:12px" }, rows,
				pager({ ...page, count: page.items.length }, (next) => loadLedger(type, next), "ledger rows"));
		}
		return h("div", { style: "display:grid;gap:12px" }, filters, reportRows);
	}
	function openLedgerReport(type) {
		if (ledgerDialog) ledgerDialog.close();
		const reportName = type === "supplier" ? "Supplier Ledger Summary" : "General Ledger";
		const body = h("div", {});
		const fullReportHref = () => {
			const params = new URLSearchParams({ company: p.company, from_date: ledgerDates.from, to_date: ledgerDates.to });
			if (type === "supplier") params.set("party", p.party);
			else {
				params.set("party_type", "Supplier");
				params.set("party", JSON.stringify([p.party]));
			}
			return `/app/query-report/${encodeURIComponent(reportName)}?${params}`;
		};
		const fullReport = h("a", { class: "sx-btn ghost", href: fullReportHref(), target: "_blank", rel: "noopener" }, "Open SaarthiERP report");
		const render = () => mount(body, ledgerReport(type, () => fullReport.setAttribute("href", fullReportHref())));
		renderLedgerModal = render;
		ledgerDialog = modal({
			title: reportName,
			body,
			wide: true,
			onClose: () => { renderLedgerModal = null; ledgerDialog = null; },
			actions: (close) => [
				fullReport,
				button("Download CSV", { variant: "primary", onClick: (e) => downloadLedger(type, e.currentTarget) }),
				button("Close", { onClick: close }),
			],
		});
		render();
		if (!ledgerPages[type].loaded) loadLedger(type, 0);
	}
	async function downloadLedger(type, downloadButton) {
		setLoading(downloadButton, true);
		const rows = [];
		let columns = [];
		let start = 0;
		while (true) {
			const result = await apiGet(APP_API + "get_payment_ledger_page", {
				payment_entry: p.name, report_type: type, from_date: ledgerDates.from, to_date: ledgerDates.to, start, limit: 50,
				refresh: start === 0 ? 1 : 0,
			});
			if (app.handleAuth(result)) { setLoading(downloadButton, false); return; }
			if (!result.ok) {
				setLoading(downloadButton, false);
				const error = result.error || {};
				toast([error.what, error.why, error.action].filter(Boolean).join(" ") || "Could not download the ledger report.", "danger", 9000);
				return;
			}
			if (!Array.isArray(result.items)) {
				setLoading(downloadButton, false);
				toast("The server returned an invalid ledger report page.", "danger", 9000);
				return;
			}
			if (Array.isArray(result.columns)) columns = result.columns;
			rows.push(...result.items);
			if (!result.has_more) break;
			if (!result.items.length) {
				setLoading(downloadButton, false);
				toast("The ledger report returned an empty page before completion.", "danger", 9000);
				return;
			}
			start = result.start + result.items.length;
		}
		setLoading(downloadButton, false);
		if (!rows.length) { toast("There are no ledger rows to download.", "warning"); return; }
		const visibleColumns = columns.filter((column) => column.fieldname && !column.hidden);
		const fields = visibleColumns.length ? visibleColumns.map((column) => column.fieldname)
			: [...new Set(rows.flatMap((row) => Object.keys(row)))];
		const headers = visibleColumns.length ? visibleColumns.map((column) => column.label || column.fieldname) : fields;
		const csvCell = (value) => {
			const text = value && typeof value === "object" ? JSON.stringify(value) : String(value ?? "");
			return `"${text.replaceAll('"', '""')}"`;
		};
		const csv = [headers, ...rows.map((row) => fields.map((key) => row[key]))]
			.map((row) => row.map(csvCell).join(",")).join("\r\n");
		const urlApi = env.window.URL;
		if (!urlApi || !urlApi.createObjectURL) {
			toast("This browser cannot download the CSV file.", "danger");
			return;
		}
		const url = urlApi.createObjectURL(new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }));
		const link = h("a", { href: url, download: `${type === "supplier" ? "supplier-ledger-summary" : "general-ledger"}-${p.name}-${ledgerDates.from}-${ledgerDates.to}.csv` });
		env.document.body.appendChild(link);
		link.click();
		link.parentNode.removeChild(link);
		urlApi.revokeObjectURL(url);
		toast(`Downloaded ${rows.length} ledger rows.`, "success");
	}
	const renderTab = () => {
		const documentCount = (res.attachments || []).length + (res.purchase_order_attachments || []).length
			+ (res.purchase_invoice_attachments || []).length;
		const tabItems = [["details", "Details"], ["allocation", "Invoices", (p.references || []).length],
			["supplier", "Supplier"], ["documents", "Documents", documentCount],
			...(activeCheckpointKeys.length ? [["checklist", "Review checklist"]] : []),
			["activity", "Activity", events.length + (nextStart ? "+" : "")]];
		mount(tabBar, tabs(tabItems, tab, (id) => { tab = id; renderTab(); }));
		if (tab === "details") mount(tabBody, detailsTab(p, res));
		else if (tab === "allocation") mount(tabBody, allocationTab(p, res));
		else if (tab === "supplier") mount(tabBody, supplierTab(app, res, open));
		else if (tab === "documents") mount(tabBody, documentsTab(res));
		else if (tab === "checklist") mount(tabBody, checklistTab(activeCheckpointKeys, checkpointDraft,
			editableCheckpointKeys, syncReviewButtons, administratorCanSetCheckpoints));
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
				h("dt", {}, "Favouring Name"), h("dd", {}, res.payment.favouring_name || "—"),
				h("dt", {}, "Group"), h("dd", {}, s.supplier_group || "—"), h("dt", {}, "Type"), h("dd", {}, s.supplier_type || "—"), h("dt", {}, "Country"), h("dd", {}, s.country || "—")),
			h("a", { class: "sx-btn sm", href: path("supplier", res.payment.party), "data-link": "1" }, "Supplier profile")),
		h("div", {}, h("h3", { class: "sx-h3" }, "Outstanding invoices (this company)"), open.invoices),
		h("div", {}, h("h3", { class: "sx-h3" }, "Previous advances with unallocated balance"), open.advances));
}

function checklistTab(keys, draft, editableKeys, onChange, administratorCanEdit) {
	const labels = {
		quality_check: "Quality Check",
		quantity_check: "Quantity Check",
		price_check: "Price Check",
		ledger_check: "Ledger Check",
		no_debit_note_applied: "No Debit Note Applied",
		costing_check: "Costing Check",
		attachment_check: "Attachment Check",
	};
	const creatorCanEdit = keys.some((key) => CREATOR_CHECKPOINTS.has(key) && editableKeys.has(key));
	const verifierCanEdit = keys.some((key) => VERIFIER_CHECKPOINTS.has(key) && editableKeys.has(key));
	const instructions = administratorCanEdit
		? "Administrator can change any applicable checkpoint during review. Changes are recorded in the audit history."
		: creatorCanEdit
		? "Set Price Check and Attachment Check before submitting. The verifier completes the other applicable checkpoints."
		: verifierCanEdit
			? "Price Check and Attachment Check were set by the creator and are read-only. Complete the remaining applicable checkpoints."
			: "All checkpoints are read-only during approval.";
	return h("div", { style: "display:grid;gap:12px" },
		h("p", { class: "sx-muted", style: "margin:0" }, instructions),
		h("div", { style: "display:grid;gap:8px" }, keys.map((key) => h("label", {
			style: "display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--sx-border);border-radius:8px",
		}, h("input", { type: "checkbox", checked: Boolean(draft[key]), disabled: !editableKeys.has(key),
			"aria-label": labels[key], on: { change: (event) => { draft[key] = event.currentTarget.checked; onChange(); } } }),
		h("span", {}, labels[key])))));
}

function documentsTab(res) {
	const groups = [
		["Payment Entry attachments", res.attachments || []],
		...groupPurchaseInvoiceFiles(res.purchase_invoice_attachments || []),
		...groupPurchaseOrderFiles(res.purchase_order_attachments || []),
	].filter(([, files]) => files.length);
	if (!groups.length) return emptyState("No supporting documents", "Files attached to the Payment Entry, Purchase Invoices, or Purchase Orders appear here.", null, "file");
	return h("div", { style: "display:grid;gap:18px" }, groups.map(([title, files]) => h("section", { style: "display:grid;gap:8px" },
		h("h3", { class: "sx-h3", style: "margin:0" }, title),
		files.map((f) => {
		const safe = typeof f.file_url === "string" && /^\/(private\/)?files\//.test(f.file_url);
		const previewUrl = safe ? f.file_url.split("?")[0] : "";
		const isImg = safe && /\.(png|jpe?g|gif|webp)$/i.test(previewUrl);
		const isPdf = safe && /\.pdf$/i.test(previewUrl);
		return h("div", { class: "sx-file" }, icon("file"),
			h("div", { style: "flex:1;min-width:0" }, h("div", { class: "sx-cell-main", style: "overflow:hidden;text-overflow:ellipsis" }, f.file_name || f.file_url), h("div", { class: "sx-cell-sub" }, `${f.purchase_order ? `${f.purchase_order} · ` : ""}${f.is_private ? "Private" : "Public"} · ${fmtDateTime(f.creation)}`)),
			isImg || isPdf ? h("details", {}, h("summary", {}, "Preview"),
				isImg ? h("img", { src: f.file_url, alt: f.file_name || "Attachment preview", loading: "lazy", style: "display:block;max-width:100%;max-height:520px;margin-top:8px" })
					: h("iframe", { src: f.file_url, title: f.file_name || "PDF attachment preview", loading: "lazy", style: "width:min(100%,760px);height:520px;margin-top:8px;border:1px solid var(--sx-border)" })) : null,
			safe ? h("a", { class: "sx-btn sm", href: f.file_url, target: "_blank", rel: "noopener" }, "Open") : null);
	}))));
}

function groupPurchaseInvoiceFiles(files) {
	const invoices = new Map();
	for (const file of files) {
		const key = file.purchase_invoice || "Purchase Invoice";
		if (!invoices.has(key)) invoices.set(key, []);
		invoices.get(key).push(file);
	}
	return [...invoices].map(([invoice, rows]) => [`Purchase Invoice ${invoice} attachments`, rows]);
}

function groupPurchaseOrderFiles(files) {
	const orders = new Map();
	for (const file of files) {
		const key = file.purchase_order || "Purchase Order";
		if (!orders.has(key)) orders.set(key, []);
		orders.get(key).push(file);
	}
	return [...orders].map(([order, rows]) => [`Purchase Order ${order} attachments`, rows]);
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

export function validateDraft(st, extraSpecs = [], modes = [], favouringNameRequired = false) {
	const errs = {};
	if (favouringNameRequired && !st.favouring_name) errs.favouring_name = "Favouring Name is required by your organisation.";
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
	const selectedPurchaseOrders = st.kind === "advance" ? (st.purchase_orders || []).filter((r) => r.selected) : [];
	for (const r of selectedPurchaseOrders) {
		const a = Number(r.allocated);
		if (!(a > 0)) errs.allocations = `Enter an advance amount for ${r.name}.`;
		else if (a > Number(r.outstanding_amount) + 0.001) errs.allocations = `${r.name}: advance exceeds the remaining PO balance.`;
	}
	const allocated = st.kind === "advance" ? allocationTotals(selectedPurchaseOrders) : allocationTotals(st.rows);
	if (amount > 0 && allocated > amount + 0.001) errs.allocations = "Allocated total exceeds the payment amount.";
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
		kind: "invoice", paid_amount: "", reference_no: "", reference_date: "", remarks: "", rows: [], advances: [], debit_notes: [],
		paid_invoices: [], purchase_orders: [], purchase_orders_has_more: false, purchase_orders_available: false,
		purchase_orders_loading: false, purchase_orders_error: null, purchase_order_request: 0, extra: {}, favouring_name: "" };
	const extraSpecs = ctx.extra_fields || [];
	const favouringNameSpec = ctx.favouring_name;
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
	const favouringNameInput = favouringNameSpec ? input({ placeholder: "Favouring Name", maxlength: 140 }) : null;
	if (favouringNameInput) {
		favouringNameInput.addEventListener("input", () => { st.favouring_name = favouringNameInput.value.trim(); });
	}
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
	if (favouringNameSpec) {
		fields.favouring_name = field(favouringNameSpec.label || "Favouring Name", favouringNameInput,
			{ required: Boolean(favouringNameSpec.required) });
	}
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

	const renderKind = () => mount(kindHost, segment([["invoice", "Pay invoices"], ["advance", "Advance / deposit"]], st.kind, (id) => {
		st.kind = id;
		if (id === "advance") {
			st.rows.forEach((r) => { r.selected = false; });
			if (st.supplier && st.company && !st.purchase_orders_available) loadPurchaseOrders();
		} else {
			st.purchase_order_request++;
			st.purchase_orders_loading = false;
		}
		renderKind(); renderInvoices(); renderSummary();
	}));

	const searchSup = debounce(async () => {
		const qv = supInput.value.trim();
		const r = await apiGet(APP_API + "search_suppliers", { query: qv || null });
		if (app.handleAuth(r)) return;
		if (!r.ok) return;
		supList.style.display = r.items.length ? "block" : "none";
		mount(supList, r.items.map((s) => h("button", { type: "button", class: "sx-menu-item", role: "option", on: { click: () => {
			st.supplier = s.name; st.supplier_name = s.supplier_name;
			if (favouringNameInput) { st.favouring_name = s.supplier_name || ""; favouringNameInput.value = st.favouring_name; }
			supInput.value = `${s.supplier_name} (${s.name})`; supList.style.display = "none"; loadOpen();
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
		st.rows = []; st.advances = []; st.debit_notes = []; st.paid_invoices = [];
		st.purchase_order_request++;
		st.purchase_orders = []; st.purchase_orders_has_more = false; st.purchase_orders_available = false;
		st.purchase_orders_loading = false; st.purchase_orders_error = null;
		if (!st.supplier || !st.company) { renderInvoices(); renderSummary(); return; }
		mount(invHost, skeletonBlock(3));
		mount(paidHost, skeletonBlock(3));
		const r = await apiGet(APP_API + "get_supplier_open_items", { supplier: st.supplier, company: st.company });
		if (app.handleAuth(r)) return;
		if (!r.ok) { mount(paidHost); return mount(invHost, errorState(r, loadOpen)); }
		st.rows = r.invoices.map((i) => ({ ...i, selected: false, allocated: i.outstanding_amount }));
		st.advances = r.advances;
		st.debit_notes = r.debit_notes || [];
		st.paid_invoices = r.paid_invoices || [];
		renderInvoices(); renderSummary();
		if (st.kind === "advance") loadPurchaseOrders();
	}

	async function loadPurchaseOrders(start = 0) {
		if (!st.supplier || !st.company) return;
		const request = ++st.purchase_order_request;
		const append = start > 0;
		st.purchase_orders_loading = true;
		st.purchase_orders_error = null;
		if (!append) {
			st.purchase_orders = [];
			st.purchase_orders_has_more = false;
			st.purchase_orders_available = false;
		}
		renderInvoices();
		const r = await apiGet(APP_API + "get_supplier_open_items", { supplier: st.supplier, company: st.company,
			include_purchase_orders: 1, purchase_order_start: start, purchase_order_limit: 50 });
		if (request !== st.purchase_order_request || st.kind !== "advance") return;
		if (app.handleAuth(r)) return;
		st.purchase_orders_loading = false;
		if (!r.ok) {
			st.purchase_orders_error = r;
			renderInvoices();
			return;
		}
		const orders = (r.purchase_orders || []).map((order) => ({ ...order, selected: false,
			allocated: order.outstanding_amount }));
		st.purchase_orders = append ? st.purchase_orders.concat(orders) : orders;
		st.purchase_orders_has_more = !!r.purchase_orders_has_more;
		st.purchase_orders_available = !!r.purchase_orders_available;
		renderInvoices();
	}

	function renderInvoices() {
		if (!st.supplier || !st.company) {
			mount(advHost);
			mount(paidHost, h("p", { class: "sx-muted", style: "margin:0" }, "Choose a company and supplier to see the previous 5 paid invoices and aging."));
			return mount(invHost, h("p", { class: "sx-muted", style: "margin:0" }, "Choose a company and supplier to see outstanding invoices, debit notes and previous advances."));
		}
		const invoiceList = st.kind === "advance"
			? alertBox("info", "Advance payment.", "Select purchase orders below to link this advance to them. Any amount not allocated to a purchase order remains unallocated for later use.")
			: !st.rows.length ? emptyState("No outstanding invoices", "This supplier has no submitted purchase invoices with a balance in this company. Use an advance payment instead.", null, "file")
				: table([
			{ key: "sel", label: "Pay", render: (r) => { const cb = h("input", { type: "checkbox", checked: r.selected, "aria-label": "Pay " + r.name }); cb.addEventListener("change", () => { r.selected = cb.checked; renderSummary(); }); return cb; } },
			{ key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, (r.bill_no ? "Bill " + r.bill_no + " · " : "") + "due " + fmtDate(r.due_date))) },
			{ key: "o", label: "Outstanding", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.outstanding_amount, r.currency)) },
			{ key: "a", label: "Allocate", num: true, render: (r) => { const i = input({ num: true, value: r.allocated }); i.setAttribute("aria-label", "Allocate to " + r.name); i.style.width = "130px"; i.addEventListener("input", () => { r.allocated = i.value; if (Number(i.value) > 0) r.selected = true; renderSummary(); }); return i; } },
		], st.rows, { cards: false });
		const debitNotes = st.debit_notes.length ? h("div", { style: "margin-top:16px" },
			h("h3", { class: "sx-h3" }, "Supplier debit notes"),
			table([
				{ key: "name", label: "Debit note", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), r.bill_no ? h("div", { class: "sx-cell-sub" }, "Bill " + r.bill_no) : null) },
				{ key: "date", label: "Date", render: (r) => fmtDate(r.posting_date) },
				{ key: "against", label: "Return against", render: (r) => r.return_against || "—" },
				{ key: "total", label: "Amount", num: true, render: (r) => money(r.grand_total, r.currency) },
				{ key: "outstanding", label: "Outstanding", num: true, render: (r) => money(r.outstanding_amount, r.currency) },
			], st.debit_notes, { cards: false }),
			h("p", { class: "sx-muted", style: "font-size:12px;margin:8px 0 0" }, "Debit notes are shown for reference and are not selectable as payment allocations.")) : null;
		const purchaseOrders = st.kind === "advance" ? renderPurchaseOrders() : null;
		mount(invHost, invoiceList, debitNotes, purchaseOrders);
		mount(advHost, st.advances.length ? h("div", { style: "margin-top:16px" }, h("h3", { class: "sx-h3" }, "Previous advances with unallocated balance"),
			h("ul", { class: "sx-list-plain" }, st.advances.map((a) => h("li", {}, h("span", {}, a.name, h("span", { class: "sx-muted" }, " · " + fmtDate(a.posting_date))), h("strong", { class: "sx-num" }, money(a.unallocated_amount, a.paid_from_account_currency))))),
			h("p", { class: "sx-muted", style: "font-size:12px" }, "Shown for reference. Allocating existing advances to invoices is done in SaarthiERP (Payment Reconciliation).")) : null);
		mount(paidHost, paidInvoicesTable(st.paid_invoices));
	}

	function renderPurchaseOrders() {
		if (st.purchase_orders_error) return h("div", { style: "margin-top:16px" },
			h("h3", { class: "sx-h3" }, "Supplier purchase orders"),
			errorState(st.purchase_orders_error, () => loadPurchaseOrders(st.purchase_orders.length)));
		if (st.purchase_orders_loading && !st.purchase_orders.length) return h("div", { style: "margin-top:16px" },
			h("h3", { class: "sx-h3" }, "Supplier purchase orders"), skeletonBlock(3));
		if (!st.purchase_orders_available && !st.purchase_orders_loading) return null;
		const content = st.purchase_orders.length ? table([
			{ key: "sel", label: "Select", render: (r) => {
				const supportedCurrency = r.currency === currency();
				const cb = h("input", { type: "checkbox", checked: r.selected,
					disabled: !(Number(r.outstanding_amount) > 0) || !supportedCurrency,
					"aria-label": "Advance against " + r.name });
				cb.addEventListener("change", () => { r.selected = cb.checked; renderInvoices(); renderSummary(); });
				return cb;
			} },
			{ key: "name", label: "Purchase order", render: (r) => r.name },
			{ key: "date", label: "Date", render: (r) => fmtDate(r.transaction_date) },
			{ key: "schedule", label: "Schedule date", render: (r) => fmtDate(r.schedule_date) },
			{ key: "status", label: "Status", render: (r) => r.currency === currency() ? (r.status || "—") : "Unsupported currency" },
			{ key: "outstanding", label: "Remaining PO balance", num: true,
				render: (r) => money(r.outstanding_amount, r.currency) },
			{ key: "advance", label: "Advance amount", num: true, render: (r) => {
				const i = input({ num: true, value: r.allocated });
				i.setAttribute("aria-label", "Advance amount for " + r.name);
				i.style.width = "130px";
				i.disabled = !(Number(r.outstanding_amount) > 0) || r.currency !== currency();
				i.addEventListener("input", () => {
					r.allocated = i.value;
					if (Number(i.value) > 0) r.selected = true;
					renderSummary();
				});
				return i;
			} },
		], st.purchase_orders, { cards: false }) : emptyState("No submitted purchase orders", "No purchase orders for this supplier are available in the selected company.", null, "file");
		return h("div", { style: "margin-top:16px" }, h("h3", { class: "sx-h3" }, "Supplier purchase orders"),
			h("p", { class: "sx-muted", style: "font-size:12px;margin:0 0 8px" },
				"Select a purchase order and enter the deposit amount to link it to the draft payment."),
			content,
			st.purchase_orders_loading && st.purchase_orders.length ? h("p", { class: "sx-muted", style: "font-size:12px" }, "Loading more purchase orders…") : null,
			st.purchase_orders_has_more && !st.purchase_orders_loading
				? button("Load more purchase orders", { size: "sm", variant: "ghost", onClick: () => loadPurchaseOrders(st.purchase_orders.length) })
				: null);
	}

	function renderSummary() {
		const alloc = st.kind === "advance" ? allocationTotals(st.purchase_orders.filter((r) => r.selected))
			: allocationTotals(st.rows);
		const amount = Number(st.paid_amount) || 0;
		const c = currency();
		mount(summary, h("ul", { class: "sx-list-plain" },
			h("li", {}, h("span", {}, "Payment amount"), h("strong", { class: "sx-num" }, money(amount, c))),
			h("li", {}, h("span", {}, st.kind === "advance" ? "Allocated to purchase orders" : "Allocated to invoices"),
				h("span", { class: "sx-num" }, money(alloc, c))),
			h("li", {}, h("span", {}, "Unallocated (advance)"), h("span", { class: "sx-num", style: amount - alloc < 0 ? "color:var(--sx-danger)" : null }, money(amount - alloc, c)))),
			st.kind === "invoice" && alloc > 0 && Math.abs(alloc - amount) > 0.001 ? button("Set amount to allocated total", { size: "sm", variant: "ghost", onClick: () => { st.paid_amount = String(alloc); amountIn.value = String(alloc); renderSummary(); } }) : null);
	}

	const createBtn = button("Create draft payment", { variant: "primary", icon: "check", onClick: async () => {
		const errs = validateDraft(st, extraSpecs, ctx.modes_of_payment, Boolean(favouringNameSpec && favouringNameSpec.required));
		for (const [k, f] of Object.entries(fields)) f.setError(errs[k] || "");
		mount(allocErr, errs.allocations || "");
		if (Object.keys(errs).length) { toast("Check the highlighted fields.", "warning"); return; }
		setLoading(createBtn, true);
		const payload = { company: st.company, kind: st.kind, supplier: st.supplier, mode_of_payment: st.mode_of_payment, posting_date: st.posting_date,
			paid_amount: st.paid_amount, reference_no: st.reference_no || null, reference_date: st.reference_date || null, remarks: st.remarks || null, extra: st.extra,
			...(favouringNameSpec ? { favouring_name: st.favouring_name || null } : {}),
			allocations: st.kind === "invoice" ? st.rows.filter((r) => r.selected).map((r) => ({ invoice: r.name, allocated_amount: r.allocated })) : [],
			purchase_order_allocations: st.kind === "advance" ? st.purchase_orders.filter((r) => r.selected)
				.map((r) => ({ purchase_order: r.name, allocated_amount: r.allocated })) : [] };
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
				panel("Payment", h("div", { class: "sx-form-grid" }, fields.company, fields.supplier,
					favouringNameSpec ? fields.favouring_name : null, fields.mode_of_payment, fields.posting_date,
					h("div", { class: "sx-field full" }, h("label", {}, "Payment type"), kindHost), fields.paid_amount,
					fields.reference_no, fields.reference_date, field("Remarks", remarks, { full: true }))),
				extraFields.length ? panel("Additional details required by your organisation", h("div", { class: "sx-form-grid" }, extraFields)) : null,
				panel("Invoice allocation & supplier documents", h("div", {}, invHost, allocErr, advHost)),
				panel("Previous 5 paid invoices & aging", paidHost)),
			h("div", { style: "display:grid;gap:16px;position:sticky;top:76px" },
				panel("Summary", h("div", { style: "display:grid;gap:12px" }, summary, createBtn, h("p", { class: "sx-muted", style: "margin:0;font-size:12px" }, "Creates a draft Payment Entry with SaarthiERP's standard validation. Nothing is submitted or posted."))))));
	renderKind(); renderInvoices(); renderSummary(); refreshReference();
}

