// SaarthiERP Payment Management portal (Desk page /desk/payment-management).
//
// Security model: this script decides nothing. Entry, every list, every record and every action are checked on the
// server (saarthierp_payment_management.portal / .api / workflow engine): role, live Payment Entry company (Company
// User Permissions), standard document permission, separation of duties. Hiding a view here is presentation only.
// All server text is inserted as text (textContent), never as HTML.
//
// Routes (survive refresh): /desk/payment-management[/<view>[/<payment entry>]]

frappe.pages["payment-management"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Payment Management"),
		single_column: true,
	});
	wrapper.sepm = new SaarthiPaymentPortal(page, wrapper);
};

frappe.pages["payment-management"].on_page_show = function (wrapper) {
	if (wrapper.sepm) wrapper.sepm.show_from_route();
};

const SEPM_API = "saarthierp_payment_management.portal.";
const SEPM_ACTIONS = "saarthierp_payment_management.api.";
const SEPM_HOME = "/desk";
const CREATOR_CHECKPOINTS = new Set(["price_check", "attachment_check"]);
const CHECKPOINT_LABELS = {
	quality_check: "Quality Check",
	quantity_check: "Quantity Check",
	price_check: "Price Check",
	ledger_check: "Ledger Check",
	no_debit_note_applied: "No Debit Note Applied",
	costing_check: "Costing Check",
	attachment_check: "Attachment Check",
};

function paymentCheckpointFields(payment) {
	const active = new Set();
	const references = new Set((payment.references || []).map((row) => row.reference_doctype));
	if (references.has("Purchase Invoice")) {
		for (const key of ["quality_check", "quantity_check", "price_check", "ledger_check", "no_debit_note_applied", "attachment_check"]) active.add(key);
	}
	if (references.has("Purchase Order")) {
		for (const key of ["price_check", "costing_check", "attachment_check"]) active.add(key);
	}
	return Object.entries(CHECKPOINT_LABELS).filter(([key]) => active.has(key));
}

function checkpointsForAction(action, payment) {
	const creator = new Set(["price_check", "attachment_check"]);
	return paymentCheckpointFields(payment).filter(([key]) => action === "submit_for_verification"
		? creator.has(key) : action === "verify" && !creator.has(key));
}

class SaarthiPaymentPortal {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.context = null;
		this.root = this.el("div", { class: "sepm-root" });
		this.nav = this.el("nav", { class: "sepm-nav", "aria-label": __("Payment Management views") });
		this.body = this.el("main", { class: "sepm-body", tabindex: "-1" });
		this.root.append(this.nav, this.body);
		$(page.body).empty().append(this.root);
		// "Back to Home": always visible in the page head, returns to the Desk home page in this tab.
		page.set_secondary_action(__("Back to Home"), () => window.location.assign(SEPM_HOME), "home");
		this.page.wrapper.find(".page-head").addClass("sepm-head");
	}

	// ------------------------------------------------------------ DOM helpers (text only)
	el(tag, attrs, ...children) {
		const node = document.createElement(tag);
		for (const [k, v] of Object.entries(attrs || {})) {
			if (v === null || v === undefined || v === false) continue;
			if (k === "on") for (const [ev, fn] of Object.entries(v)) node.addEventListener(ev, fn);
			else node.setAttribute(k, v === true ? "" : String(v));
		}
		for (const c of children.flat()) {
			if (c === null || c === undefined || c === false) continue;
			node.append(c instanceof Node ? c : document.createTextNode(String(c)));
		}
		return node;
	}

	clear(node) {
		while (node.firstChild) node.removeChild(node.firstChild);
	}

	// Final review F-01: a fresh idempotency key matching the server format [A-Za-z0-9_-]{16,64}
	// (rules.check_idempotency_key). crypto.randomUUID exists only in secure contexts (HTTPS / localhost), so plain-HTTP
	// sites fall back to crypto.getRandomValues (available in every context), then to a format-safe last resort.
	new_key() {
		const c = (typeof window !== "undefined" && window.crypto) || (typeof crypto !== "undefined" ? crypto : null);
		if (c && typeof c.randomUUID === "function") return c.randomUUID();
		if (c && typeof c.getRandomValues === "function") {
			const bytes = new Uint8Array(16);
			c.getRandomValues(bytes);
			return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
		}
		this._key_seq = (this._key_seq || 0) + 1;
		const raw = "k" + Date.now().toString(36) + "-" + this._key_seq.toString(36) + "-" + Math.random().toString(36).slice(2);
		return raw.replace(/[^A-Za-z0-9_-]/g, "").padEnd(16, "0").slice(0, 64);
	}

	// Phase 2.0 (P20-F3): only same-origin Desk paths ever become link targets, whatever the response contains.
	safe_href(value) {
		return typeof value === "string" && value.startsWith("/desk/") && !value.startsWith("//") ? value : null;
	}

	link(href, text, cls) {
		const target = this.safe_href(href);
		return target ? this.el("a", { class: cls, href: target }, text) : null;
	}

	// Phase 2.0 (P20-F1): a successful response that lacks the fields a view needs is shown as an error, never thrown.
	malformed() {
		this.render_failure({
			ok: false,
			error: { what: __("The server returned an unexpected response."), action: __("Reload the page and try again.") },
		});
	}

	notice(kind, title, text, ...extra) {
		return this.el(
			"div",
			{ class: `sepm-notice sepm-notice-${kind}`, role: kind === "error" ? "alert" : "status" },
			this.el("strong", {}, title),
			text ? this.el("p", {}, text) : null,
			...extra
		);
	}

	// ------------------------------------------------------------ server calls
	async request(method, args, post) {
		const url = "/api/method/" + method;
		const clean = {};
		for (const [k, v] of Object.entries(args || {})) if (v !== null && v !== undefined) clean[k] = v;
		let resp;
		try {
			resp = post
				? await fetch(url, {
						method: "POST",
						credentials: "same-origin",
						headers: {
							"Content-Type": "application/json",
							Accept: "application/json",
							"X-Frappe-CSRF-Token": frappe.csrf_token,
						},
						body: JSON.stringify(clean),
				  })
				: await fetch(url + "?" + new URLSearchParams(clean).toString(), {
						credentials: "same-origin",
						headers: { Accept: "application/json" },
				  });
		} catch (e) {
			// F-05: for an action (POST) the request may have reached the server before the connection failed, so
			// the outcome is unknown, not "not done".
			return { ok: false, outcome_unknown: Boolean(post), error: { what: __("The server could not be reached."), action: __("Check your connection and try again.") } };
		}
		let body = {};
		try {
			body = await resp.json();
		} catch (e) {
			body = {};
		}
		const msg = body && typeof body === "object" ? body.message : undefined; // a JSON `null` body must not throw
		if (msg && typeof msg === "object" && "ok" in msg) return Object.assign({ status: resp.status }, msg);
		if (resp.status === 401 || resp.status === 403) {
			if (!(await this.session_alive())) return { ok: false, session_ended: true };
			return { ok: false, status: resp.status, error: { code: "ACCESS_DENIED", what: __("You do not have permission for this.") } };
		}
		return {
			ok: false,
			status: resp.status,
			// F-05: no structured answer from the workflow API (e.g. a proxy or server error after the action was
			// committed): for an action the outcome is unknown.
			outcome_unknown: Boolean(post),
			error: { what: __("The request could not be completed."), action: __("Reload the page and try again.") },
		};
	}

	async session_alive() {
		try {
			const r = await fetch("/api/method/frappe.auth.get_logged_user", {
				credentials: "same-origin",
				headers: { Accept: "application/json" },
			});
			if (!r.ok) return false;
			const b = await r.json();
			return Boolean(b.message) && b.message !== "Guest";
		} catch (e) {
			return false;
		}
	}

	render_failure(r) {
		this.clear(this.body);
		if (r.session_ended) {
			const login = "/login?redirect-to=" + encodeURIComponent(window.location.pathname);
			this.body.append(
				this.notice(
					"error",
					__("Your session has ended."),
					__("Sign in again to continue. Nothing was changed."),
					this.el("a", { class: "btn btn-primary btn-sm sepm-btn", href: login }, __("Sign in"))
				)
			);
			return;
		}
		const e = r.error || {};
		if (e.code === "ACCESS_DENIED") {
			this.clear(this.nav);
			this.body.append(
				this.notice(
					"error",
					__("Access denied"),
					e.what || __("You do not have access to SaarthiERP Payment Management."),
					this.el("button", { class: "btn btn-default btn-sm", on: { click: () => window.location.assign(SEPM_HOME) } }, __("Back to Home"))
				)
			);
			return;
		}
		this.body.append(this.notice("error", e.what || __("Something went wrong."), [e.why, e.action].filter(Boolean).join(" ")));
	}

	// ------------------------------------------------------------ routing
	route() {
		const r = (frappe.get_route() || []).slice(1);
		return { view: r[0] || null, payment: r.length > 1 ? r.slice(1).join("/") : null };
	}

	go(view, payment) {
		const parts = ["payment-management", view];
		if (payment) parts.push(payment);
		frappe.set_route(...parts);
	}

	async show_from_route() {
		if (!this.context) {
			const r = await this.request(SEPM_API + "get_portal_context", {}, false);
			if (!r.ok) return this.render_failure(r);
			if (!Array.isArray(r.views) || !r.views.length) return this.malformed();
			this.context = r;
		}
		const { view, payment } = this.route();
		const views = this.context.views.map((v) => v.id);
		const chosen = views.includes(view) ? view : views[0];
		this.render_nav(chosen);
		if (payment) return this.show_payment(chosen, payment);
		return this.show_view(chosen);
	}

	render_nav(active) {
		this.clear(this.nav);
		for (const v of this.context.views) {
			const current = v.id === active;
			this.nav.append(
				this.el(
					"button",
					{
						class: "sepm-tab" + (current ? " sepm-tab-active" : ""),
						type: "button",
						"aria-current": current ? "page" : null,
						on: { click: () => this.go(v.id) },
					},
					__(v.label)
				)
			);
		}
		if (!this.context.financial_writes_enabled && this.context.payment_access) {
			this.nav.append(
				this.el("span", { class: "sepm-badge", title: __("Approved payments are not posted to accounts while financial writes are off.") }, __("Financial writes: OFF"))
			);
		}
	}

	loading() {
		this.clear(this.body);
		this.body.append(this.el("p", { class: "sepm-muted" }, __("Loading…")));
	}

	// ------------------------------------------------------------ views
	async show_view(view) {
		this.loading();
		if (view === "dashboard") return this.show_dashboard();
		if (view === "create") return this.show_create();
		if (view === "roles") return this.show_roles();
		return this.show_list(view, 0);
	}

	async show_dashboard() {
		const r = await this.request(SEPM_API + "get_dashboard", {}, false);
		if (!r.ok) return this.render_failure(r);
		if (!Array.isArray(r.sections) || !r.sections.every((s) => s && Array.isArray(s.items))) return this.malformed();
		this.clear(this.body);
		for (const s of r.sections) {
			const section = this.el("section", { class: "sepm-section" }, this.el("h3", {}, __(s.title)));
			section.append(s.items.length ? this.table(s.items, "dashboard") : this.el("p", { class: "sepm-muted" }, __("Nothing here.")));
			if (s.has_more) section.append(this.el("p", { class: "sepm-muted" }, __("More items are available in the full list.")));
			this.body.append(section);
		}
	}

	async show_create() {
		const r = await this.request(SEPM_API + "list_my_payments", { start: 0, limit: 20 }, false);
		if (!r.ok) return this.render_failure(r);
		if (!Array.isArray(r.items)) return this.malformed();
		this.clear(this.body);
		this.body.append(
			this.el(
				"div",
				{ class: "sepm-toolbar" },
				this.el("p", { class: "sepm-muted" }, __("Create supplier payments in the standard Payment Entry form, then submit them for verification here.")),
				this.link(this.context.new_payment_route, __("New Payment Entry"), "btn btn-primary btn-sm sepm-btn")
			)
		);
		this.body.append(r.items.length ? this.table(r.items, "create") : this.el("p", { class: "sepm-muted" }, __("You have no draft supplier payments.")));
	}

	async show_list(view, start) {
		const r = await this.request(SEPM_API + "list_payments", { view, start, limit: 20 }, false);
		if (!r.ok) return this.render_failure(r);
		if (!Array.isArray(r.items)) return this.malformed();
		this.clear(this.body);
		this.body.append(r.items.length ? this.table(r.items, view) : this.el("p", { class: "sepm-muted" }, __("Nothing here.")));
		const pager = this.el("div", { class: "sepm-pager" });
		if (start > 0) pager.append(this.el("button", { class: "btn btn-default btn-sm", on: { click: () => this.show_list(view, Math.max(0, start - r.limit)) } }, __("Previous")));
		if (r.has_more) pager.append(this.el("button", { class: "btn btn-default btn-sm", on: { click: () => this.show_list(view, start + r.limit) } }, __("Next")));
		this.body.append(pager);
	}

	money(amount, currency) {
		try {
			return format_currency(amount, currency);
		} catch (e) {
			return String(amount);
		}
	}

	table(items, view) {
		const head = ["Payment", "Supplier", "Amount", "Posting date", "Status"].map((h) => this.el("th", { scope: "col" }, __(h)));
		const rows = items.map((i) => {
			const p = i.payment || {};
			const open = () => this.go(view, i.payment_entry);
			return this.el(
				"tr",
				{ tabindex: "0", on: { click: open, keydown: (e) => (e.key === "Enter" ? open() : null) } },
				this.el("td", { "data-label": __("Payment") }, i.payment_entry),
				this.el("td", { "data-label": __("Supplier") }, p.party_name || p.party || ""),
				this.el("td", { "data-label": __("Amount"), class: "sepm-num" }, this.money(p.paid_amount, p.paid_from_account_currency)),
				this.el("td", { "data-label": __("Posting date") }, p.posting_date ? frappe.datetime.str_to_user(p.posting_date) : ""),
				this.el("td", { "data-label": __("Status") }, this.el("span", { class: "sepm-status" }, __(i.display_status || i.stage || "")))
			);
		});
		return this.el("div", { class: "sepm-table-wrap" }, this.el("table", { class: "sepm-table" }, this.el("thead", {}, this.el("tr", {}, head)), this.el("tbody", {}, rows)));
	}

	async show_payment(view, name) {
		this.loading();
		const r = await this.request(SEPM_API + "get_payment", { payment_entry: name }, false);
		if (!r.ok) return this.render_failure(r);
		const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
		if (!isObj(r.payment) || !isObj(r.workflow) || !Array.isArray(r.events)) return this.malformed();
		this.clear(this.body);
		const p = r.payment;
		const wf = r.workflow;
		const back = this.el("button", { class: "btn btn-default btn-sm", on: { click: () => this.go(view) } }, __("Back to list"));
		const desk = this.link(r.desk_url, __("Open Payment Entry"), "btn btn-default btn-sm");
		this.body.append(this.el("div", { class: "sepm-toolbar" }, back, desk));
		this.body.append(
			this.el(
				"section",
				{ class: "sepm-section sepm-summary" },
				this.el("h3", {}, p.name, " ", this.el("span", { class: "sepm-status" }, __(wf.display_status || wf.stage))),
				this.facts([
					["Supplier", p.party_name || p.party],
					["Company", p.company],
					["Amount", this.money(p.paid_amount, p.paid_from_account_currency)],
					["Posting date", p.posting_date ? frappe.datetime.str_to_user(p.posting_date) : ""],
					["Mode of payment", p.mode_of_payment],
					["Reference no.", p.reference_no],
					["Paid from", p.paid_from],
					["Paid to", p.paid_to],
				])
			)
		);
		this.body.append(this.actions(name, wf, p));
		if (r.supplier) {
			this.body.append(
				this.el(
					"section",
					{ class: "sepm-section" },
					this.el("h3", {}, __("Supplier")),
					this.facts([
						["Name", r.supplier.supplier_name],
						["Supplier group", r.supplier.supplier_group],
						["Type", r.supplier.supplier_type],
						["Country", r.supplier.country],
					])
				)
			);
		}
		const refs = p.references || [];
		const ref_section = this.el("section", { class: "sepm-section" }, this.el("h3", {}, __("Invoices and orders paid")));
		ref_section.append(
			refs.length
				? this.simple_table(["Document type", "Document", "Allocated", "Outstanding"], refs.map((x) => [x.reference_doctype, x.reference_name, this.money(x.allocated_amount, p.paid_from_account_currency), this.money(x.outstanding_amount, p.paid_from_account_currency)]))
				: this.el("p", { class: "sepm-muted" }, __("No invoice or order references."))
		);
		this.body.append(ref_section);
		this.body.append(this.workflow_section(wf));
		const ev = this.el("section", { class: "sepm-section" }, this.el("h3", {}, __("Audit history")));
		const headers = ["When", "Event", "By", "From", "To", "Comment / reason"];
		const row = (e) => [e.event_time ? frappe.datetime.str_to_user(e.event_time) : "", e.event_type, e.actor, e.from_state, e.to_state, e.reason || e.comment || ""];
		ev.append(r.events.length ? this.simple_table(headers, r.events.map(row)) : this.el("p", { class: "sepm-muted" }, __("No audit events visible to you.")));
		// Final review F-03: long histories are paged; later events load through the existing GET endpoint, which applies
		// the same event-time company visibility. No total count is shown.
		if (r.events_has_more && Number.isInteger(r.events_next_start)) {
			let next = r.events_next_start;
			const more = this.el("button", { class: "btn btn-default btn-sm", type: "button" }, __("Show more history"));
			more.addEventListener("click", async () => {
				more.disabled = true;
				const page = await this.request(SEPM_ACTIONS + "get_audit_history", { payment_entry: name, start: next, limit: 200 }, false);
				more.disabled = false;
				if (!page.ok || !Array.isArray(page.events)) return this.malformed();
				if (page.events.length) ev.insertBefore(this.simple_table(headers, page.events.map(row)), more);
				next += page.events.length;
				if (page.events.length < 200) more.remove();
			});
			ev.append(more);
		}
		this.body.append(ev);
	}

	facts(pairs) {
		const dl = this.el("dl", { class: "sepm-facts" });
		for (const [k, v] of pairs) {
			if (v === null || v === undefined || v === "") continue;
			dl.append(this.el("div", {}, this.el("dt", {}, __(k)), this.el("dd", {}, v)));
		}
		return dl;
	}

	simple_table(headers, rows) {
		return this.el(
			"div",
			{ class: "sepm-table-wrap" },
			this.el(
				"table",
				{ class: "sepm-table" },
				this.el("thead", {}, this.el("tr", {}, headers.map((h) => this.el("th", { scope: "col" }, __(h))))),
				this.el("tbody", {}, rows.map((r) => this.el("tr", {}, r.map((c, i) => this.el("td", { "data-label": __(headers[i]) }, c === null || c === undefined ? "" : c)))))
			)
		);
	}

	workflow_section(wf) {
		return this.el(
			"section",
			{ class: "sepm-section" },
			this.el("h3", {}, __("Workflow")),
			this.facts([
				["Stage", __(wf.display_status || wf.stage)],
				["Review cycle", wf.cycle],
				["Created by", wf.creator],
				["Submitted for verification", wf.last_submitted_on ? frappe.datetime.str_to_user(wf.last_submitted_on) : ""],
				["Verified by", wf.verifier],
				["Verification comment", wf.verification_comment],
				["Returned by", wf.returned_by],
				["Return reason", wf.return_reason],
				["Approved by", wf.approver],
				["Approval comment", wf.approval_comment],
				["Rejected by", wf.rejected_by],
				["Rejection reason", wf.rejection_reason],
				["Accounting submission", wf.submission_status],
			])
		);
	}

	actions(name, wf, payment) {
		const box = this.el("section", { class: "sepm-section sepm-actions" }, this.el("h3", {}, __("Actions")));
		const allowed = wf.allowed_actions || [];
		if (!allowed.length) {
			box.append(this.el("p", { class: "sepm-muted" }, __("No action is available to you at this stage.")));
			return box;
		}
		const spec = {
			submit_for_verification: { label: "Submit for verification", reason: false, comment: false, primary: true },
			verify: { label: "Verify", reason: false, comment: true, primary: true },
			return: { label: "Return to creator", reason: true, endpoint: "return_to_creator" },
			approve: { label: "Approve", reason: false, comment: true, primary: true },
			reject: { label: "Reject (final)", reason: true, danger: true },
			retry_submission: { label: "Retry accounting submission", reason: false },
		};
		const row = this.el("div", { class: "sepm-action-row" });
		for (const a of allowed) {
			const s = spec[a];
			if (!s) continue;
			const cls = "btn btn-sm " + (s.danger ? "btn-danger" : s.primary ? "btn-primary sepm-btn" : "btn-default");
			row.append(this.el("button", { class: cls, type: "button", on: { click: (e) => this.run_action(a, s, name, wf, e.currentTarget, payment) } }, __(s.label)));
		}
		box.append(row);
		if (allowed.includes("reject")) box.append(this.el("p", { class: "sepm-muted" }, __("A rejected payment cannot be resubmitted; a new Payment Entry is required.")));
		return box;
	}

	run_action(action, spec, name, wf, button, payment) {
		const fields = [];
		if (spec.reason) fields.push({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 });
		if (spec.comment) fields.push({ fieldname: "comment", fieldtype: "Small Text", label: __("Comment (optional)") });
		const checkpoints = ["submit_for_verification", "verify"].includes(action)
			? checkpointsForAction(action, payment) : [];
		for (const [fieldname, label] of checkpoints) {
			fields.push({ fieldname, fieldtype: "Check", label: __(label), default: 0 });
		}
		const send = async (values) => {
			button.disabled = true;
			const key = this.new_key();
			const args = { payment_entry: name, expected_version: wf.version || 0, idempotency_key: key };
			if (values && values.reason) args.reason = values.reason;
			if (values && values.comment) args.comment = values.comment;
			if (checkpoints.length) {
				const checkpointValues = Object.fromEntries(checkpoints.map(([fieldname]) =>
					[fieldname, Boolean(values && values[fieldname])]));
				if (action === "verify") {
					const hasPurchaseOrder = (payment.references || []).some((row) =>
						row.reference_doctype === "Purchase Order");
					for (const [fieldname] of paymentCheckpointFields(payment)) {
						if (CREATOR_CHECKPOINTS.has(fieldname)
							&& (fieldname !== "attachment_check" || hasPurchaseOrder)) {
							checkpointValues[fieldname] = Boolean(wf[fieldname]);
						}
					}
				}
				args.checkpoints = checkpointValues;
			}
			const r = await this.request(SEPM_ACTIONS + (spec.endpoint || action), args, true);
			button.disabled = false;
			if (r.session_ended) return this.render_failure(r);
			if (r.outcome_unknown) {
				// Final closure F-05: never tell the user an action failed when it may have been saved. The payment is
				// reloaded so its current status is shown; a repeated click cannot act twice (the server checks the
				// expected version and refuses an action that was already taken).
				frappe.msgprint({
					title: __("Result not confirmed"),
					indicator: "orange",
					message: frappe.utils.escape_html(__("The server did not confirm the result. The action may already have been saved. Check the current status of the payment shown below before trying again.")),
				});
				return this.show_payment(this.route().view, name);
			}
			if (!r.ok) {
				const e = r.error || {};
				frappe.msgprint({ title: __("Not done"), indicator: "red", message: frappe.utils.escape_html([e.what, e.why, e.action].filter(Boolean).join(" ")) });
				return this.show_payment(this.route().view, name);
			}
			frappe.show_alert({ message: __("Done"), indicator: "green" });
			this.show_payment(this.route().view, name);
		};
		const title = __(spec.label) + ": " + frappe.utils.escape_html(name);
		if (fields.length) frappe.prompt(fields, send, title, __(spec.label));
		else frappe.confirm(title + "?", () => send(null));
	}

	async show_roles() {
		const r = await this.request(SEPM_API + "get_role_overview", {}, false);
		if (!r.ok) return this.render_failure(r);
		if (!Array.isArray(r.roles) || !r.roles.every((x) => x && Array.isArray(x.users))) return this.malformed();
		this.clear(this.body);
		this.body.append(
			this.notice(
				"info",
				__("Role administration"),
				__("SaarthiERP roles are granted and removed on the standard User form. Administrator or an active Platform Super Admin may do so. This view shows no payment records."),
				this.link(r.manage_route, __("Open Users"), "btn btn-default btn-sm")
			)
		);
		for (const role of r.roles) {
			this.body.append(
				this.el(
					"section",
					{ class: "sepm-section" },
					this.el("h3", {}, __(role.role)),
					role.users.length ? this.simple_table(["User", "Name"], role.users.map((u) => [u.name, u.full_name])) : this.el("p", { class: "sepm-muted" }, __("No enabled users hold this role."))
				)
			);
		}
	}
}
