// SaarthiERP application shell: sign-in screen (Frappe authentication), navigation, routing, notifications, theme.
import { APP_API, BASE, apiGet, apiPost, applyTheme, csrfToken, env, h, icon, mount, parseRoute, path, relTime, safeAppPath, setEnv, storedTheme } from "./core.js";
import { alertBox, avatar, button, dropdown, emptyState, field, iconButton, input, toast } from "./components.js";
import { auditPage, listPage, notFoundPage, notificationRow, notificationsPage, overviewPage, profilePage, rolesPage, settingsPage, supplierPage, suppliersPage } from "./pages.js";
import { newPaymentPage, paymentPage } from "./payment.js";

// route name -> nav id that must be present in the server-provided navigation (presentation only; the server
// re-checks every request).
const ROUTE_NAV = { overview: "overview", payments: "payments", payment: "payments", new: "new", history: "history", verification: "verification",
	approval: "approval", rejected: "rejected", audit: "audit", suppliers: "suppliers", supplier: "suppliers", roles: "roles", settings: "settings" };
const NAV_ICON = { overview: "overview", payments: "payments", new: "new", history: "history", verification: "verification", approval: "approval",
	rejected: "rejected", audit: "audit", suppliers: "suppliers", roles: "roles", settings: "settings" };
const SECTIONS = { workspace: "Workspace", suppliers: "Suppliers", admin: "Administration" };

export function readBoot(doc) {
	const el = doc.getElementById("sx-boot");
	if (!el) return { is_guest: true };
	try {
		return JSON.parse(el.textContent || "{}") || {};
	} catch (e) {
		return { is_guest: true };
	}
}

export class App {
	constructor(root, boot) {
		this.root = root;
		this.boot = boot;
		this.session = null;
		this.navOpen = false;
		this.collapsed = false;
		try { this.collapsed = env.storage && env.storage.getItem("saarthierp.nav") === "collapsed"; } catch (e) { /* ignore */ }
	}

	async start() {
		applyTheme(storedTheme() || this.boot.theme || "system");
		if (this.boot.is_guest) return this.renderLogin();
		const s = await apiGet(APP_API + "get_app_session");
		if (s.session_ended) return this.renderLogin("Your session has ended. Sign in again.");
		if (!s.ok) return this.renderNoAccess(s);
		this.session = s;
		applyTheme(storedTheme() || s.theme || "system");
		this.renderShell();
		env.window.addEventListener("popstate", () => this.route());
		env.document.addEventListener("click", (e) => this.intercept(e));
		await this.route();
	}

	brandHeader(onDark, subtitle) {
		const wordmarkDark = "/assets/saarthierp_payment_management/images/saarthierp-wordmark-dark.svg";
		const wordmarkLight = "/assets/saarthierp_payment_management/images/saarthierp-wordmark.svg";
		const iconSrc = "/assets/saarthierp_payment_management/images/saarthierp-favicon.png";
		const logo = onDark
			? h("img", { class: "sx-logo-wordmark", src: wordmarkDark, alt: "SaarthiERP" })
			: [
				h("img", { class: "sx-logo-wordmark sx-logo-light", src: wordmarkLight, alt: "SaarthiERP" }),
				h("img", { class: "sx-logo-wordmark sx-logo-dark", src: wordmarkDark, alt: "SaarthiERP" }),
			];
		return h("div", { class: "sx-brand" },
			onDark ? h("img", { class: "sx-logo-icon", src: iconSrc, alt: "SaarthiERP" }) : null,
			h("div", { class: "sx-brand-stack" }, logo, subtitle ? h("span", { class: "sx-brand-sub" }, subtitle) : null));
	}

	// ---------------------------------------------------------------- auth screens
	renderLogin(message) {
		const usr = input({ type: "email", placeholder: "name@company.com", autocomplete: "username", name: "usr" });
		const pwd = input({ type: "password", placeholder: "Enter your password", autocomplete: "current-password", name: "pwd" });
		const togglePwd = h("button", {
			type: "button", class: "sx-pass-toggle", "aria-label": "Show password", title: "Show password",
			on: { click: () => {
				const hidden = pwd.getAttribute("type") === "password";
				pwd.setAttribute("type", hidden ? "text" : "password");
				togglePwd.setAttribute("aria-label", hidden ? "Hide password" : "Show password");
				togglePwd.setAttribute("title", hidden ? "Hide password" : "Show password");
				mount(togglePwd, icon(hidden ? "eyeOff" : "eye"));
			} },
		}, icon("eye"));
		const pwdWrap = h("div", { class: "sx-pass-wrap" }, pwd, togglePwd);
		const err = h("div", {});
		const submit = button("Sign in to Workspace", { variant: "primary", type: "submit" });
		submit.style.width = "100%";
		const authThemeBtn = iconButton(this.themeIcon(), "Toggle theme", () => {
			const next = env.document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
			applyTheme(next);
			mount(authThemeBtn, icon(this.themeIcon()));
		});
		const form = h("form", { class: "sx-auth-card", novalidate: true },
			h("div", { class: "sx-auth-head-row" },
				h("span", { class: "sx-pill" }, h("span", { class: "sx-pill-dot" }), "Payment Operations Platform"),
				authThemeBtn),
			h("div", { style: "padding:4px 0 6px" }, this.brandHeader(false, "Payments & Controls")),
			h("div", {}, h("h2", {}, "Sign in"), h("p", { class: "sx-muted", style: "margin:4px 0 0" }, "Access your dedicated payment operations workspace.")),
			message ? alertBox("info", null, message) : null,
			err, field("Work email or username", usr), field("Password", pwdWrap), submit,
			h("div", { class: "sx-auth-foot" },
				h("a", { href: "/login#forgot", style: "font-size:12.5px" }, "Forgot password?"),
				h("span", { class: "sx-muted", style: "font-size:12px" }, "Role-enforced access")));
		form.addEventListener("submit", async (e) => {
			e.preventDefault();
			mount(err);
			if (!usr.value.trim() || !pwd.value) return mount(err, alertBox("danger", null, "Enter your username and password."));
			submit.disabled = true;
			let resp;
			let body = {};
			try {
				resp = await env.fetch("/api/method/login", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", Accept: "application/json" },
					body: JSON.stringify({ usr: usr.value.trim(), pwd: pwd.value }) });
				try { body = (await resp.json()) || {}; } catch (x) { body = {}; }
			} catch (x) {
				submit.disabled = false;
				return mount(err, alertBox("danger", null, "The server could not be reached. Check your connection."));
			}
			submit.disabled = false;
			if (resp.ok && body && (body.message === "Logged In" || body.message === "No App" || body.home_page)) {
				if (body.message === "No App") return env.window.location.assign(body.home_page || "/");
				const session = await apiGet(APP_API + "get_app_session");
				if (!session.ok) return env.window.location.assign("/desk");
				const target = safeAppPath(env.window.location.pathname);
				const isEntry = target === BASE || target === BASE + "/" || target === path("login");
				return env.window.location.assign(isEntry ? path("overview") : target);
			}
			if (body && (body.verification || body.tmp_id)) {
				return mount(err, alertBox("info", "Two-factor authentication is enabled for your account.", h("a", { href: "/login?redirect-to=" + encodeURIComponent(path("overview")) }, "Continue on the secure sign-in page")));
			}
			pwd.value = "";
			mount(err, alertBox("danger", null, resp.status === 429 ? "Too many attempts. Wait a moment and try again." : "Incorrect username or password."));
		});
		const stages = [
			["01", "Draft", "Creator prepares vendor payout", "plain"],
			["02", "Verify", "Independent compliance review", "info"],
			["03", "Approve", "Dual-control authorization", "accent"],
			["04", "Posted", "Immutable ledger & audit trail", "success"],
		];
		const hero = h("div", { class: "sx-auth-side" },
			this.brandHeader(true, "Payment Platform"),
			h("div", { class: "sx-auth-hero-copy" },
				h("span", { class: "sx-auth-kicker" }, "B2B Treasury & Payout Controls"),
				h("h1", {}, "Every vendor payout, verified and governed."),
				h("p", {}, "Purpose-built payment operations with strict maker-checker-approver separation, live ERP reconciliation, and tamper-evident audit trails."),
				h("div", { class: "sx-auth-flow", "aria-hidden": "true" },
					h("div", { class: "sx-auth-flow-head" },
						h("span", {}, "Approval Pipeline"),
						h("span", { class: "sx-auth-flow-status" }, "Live Controls")),
					stages.map(([num, title, desc, tone]) => h("div", { class: "sx-auth-flow-row" },
						h("span", { class: "sx-auth-step-num sx-num" }, num),
						h("div", { class: "sx-auth-step-body" }, h("strong", {}, title), h("span", {}, desc)),
						h("span", { class: ["sx-badge", tone] }, tone === "plain" ? "Stage" : title))))),
			h("div", { class: "sx-auth-hero-foot" },
				h("span", {}, "Dedicated Payment Portal · Separate from back-office admin"),
				h("span", {}, "SaarthiERP by Xoloteq Labs")));
		mount(this.root, h("div", { class: "sx-auth" }, hero, h("div", { class: "sx-auth-main" }, h("div", { class: "sx-auth-panel" }, form))));
		usr.focus && usr.focus();
	}

	renderSignedInAtLogin(root) {
		const s = this.session;
		this.crumbs(["Sign in"]);
		mount(root, h("div", { class: "sx-auth-inline" }, h("div", { class: "sx-auth-panel" }, h("div", { class: "sx-auth-card" },
			h("span", { class: "sx-pill" }, h("span", { class: "sx-pill-dot success" }), "Active Session"),
			h("div", { style: "display:flex;align-items:center;gap:12px" },
				avatar({ name: s.user, full_name: s.full_name, image: s.user_image }),
				h("div", {}, h("h2", { style: "margin:0" }, s.full_name || s.user), h("p", { class: "sx-muted", style: "margin:2px 0 0" }, s.user))),
			h("div", { style: "display:flex;gap:6px;flex-wrap:wrap" }, (s.roles || []).map((r) => h("span", { class: "sx-badge accent plain" }, r.replace("SaarthiERP ", "")))),
			h("div", { class: "sx-actions", style: "margin-top:4px" },
				h("a", { class: "sx-btn primary", href: path("overview"), "data-link": "1" }, "Continue to Payment Platform"),
				button("Sign out & switch account", { icon: "logout", onClick: () => this.logout() }))))));
	}

	renderNoAccess(res) {
		const e = (res && res.error) || {};
		mount(this.root, h("div", { class: "sx-auth-main", style: "min-height:100vh" }, h("div", { class: "sx-auth-card" },
			emptyState("No access to SaarthiERP", e.what || "Your account does not have a SaarthiERP role.", h("div", { class: "sx-actions", style: "justify-content:center" }, button("Sign out", { icon: "logout", onClick: () => this.logout() })), "lock"))));
	}

	renderSessionEnded() {
		mount(this.root, h("div", { class: "sx-auth-main", style: "min-height:100vh" }, h("div", { class: "sx-auth-card" },
			emptyState("Your session has ended", "Sign in again to continue. Nothing was changed by the last request.", h("div", { class: "sx-actions", style: "justify-content:center" },
				button("Sign in", { variant: "primary", onClick: () => env.window.location.assign(safeAppPath(env.window.location.pathname)) })), "lock"))));
	}

	// Returns true when the response was an authentication problem and has been handled.
	handleAuth(res) {
		if (res && res.session_ended) { this.renderSessionEnded(); return true; }
		return false;
	}

	async logout() {
		try {
			await env.fetch("/api/method/logout", { method: "POST", credentials: "same-origin", headers: { Accept: "application/json", "X-Frappe-CSRF-Token": csrfToken() } });
		} catch (e) { /* the redirect below shows the sign-in screen either way */ }
		try { env.storage && env.storage.removeItem("saarthierp.nav"); } catch (e) { /* ignore */ }
		env.window.location.assign(BASE);
	}

	setTheme(pref) {
		applyTheme(pref);
		this.session.theme = pref;
		apiPost(APP_API + "set_theme", { theme: pref });
	}

	// ---------------------------------------------------------------- shell
	renderShell() {
		const s = this.session;
		this.sidebar = h("nav", { class: "sx-sidebar", "aria-label": "Main navigation" });
		this.crumbsEl = h("div", { class: "sx-crumbs" });
		this.content = h("main", { class: "sx-content", id: "sx-main", tabindex: "-1" });
		this.bellWrap = h("div", { class: "sx-rel" });
		this.profileWrap = h("div", { class: "sx-rel" });
		const search = h("form", { class: "sx-search sx-hide-mobile", role: "search", on: { submit: (e) => { e.preventDefault(); const v = q.value.trim(); this.go(path("payments") + (v ? "?search=" + encodeURIComponent(v) : "")); } } },
			icon("search"));
		const q = h("input", { type: "search", placeholder: "Search payments…", "aria-label": "Search payments" });
		search.appendChild(q);
		this.themeBtn = iconButton(this.themeIcon(), "Toggle theme", () => this.toggleTheme());
		const entities = (s.companies || []).length;
		const envPill = h("span", { class: "sx-pill sx-hide-mobile" },
			h("span", { class: ["sx-pill-dot", s.financial_writes_enabled ? "success" : "info"] }),
			s.financial_writes_enabled ? "Posting Active" : "Review Mode",
			entities ? ` · ${entities} ${entities === 1 ? "Entity" : "Entities"}` : "");
		const topbar = h("header", { class: "sx-topbar" },
			h("div", { class: "sx-only-mobile" }, iconButton("menu", "Open navigation", () => this.setNav(true))),
			this.crumbsEl, h("div", { class: "sx-topbar-spacer" }),
			envPill,
			s.payment_access ? search : null, this.themeBtn, this.bellWrap, this.profileWrap);
		this.scrim = h("div", { class: "sx-scrim", style: "display:none", on: { click: () => this.setNav(false) } });
		this.shell = h("div", { class: ["sx-shell", this.collapsed ? "collapsed" : null] }, this.sidebar, h("div", { class: "sx-main" }, topbar, this.content), this.scrim);
		mount(this.root, h("a", { href: "#sx-main", class: "sx-sr" }, "Skip to content"), this.shell);
		this.renderNav();
		this.renderBell();
		this.renderProfile();
	}

	themeIcon() {
		return env.document.documentElement.getAttribute("data-theme") === "dark" ? "sun" : "moon";
	}

	toggleTheme() {
		const next = env.document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
		this.setTheme(next);
		mount(this.themeBtn, icon(this.themeIcon()));
	}

	setNav(open) {
		this.navOpen = open;
		const cls = this.shell.getAttribute("class").replace(/\s*nav-open/g, "");
		this.shell.setAttribute("class", open ? cls + " nav-open" : cls);
		this.scrim.style.display = open ? "block" : "none";
	}

	toggleCollapse() {
		this.collapsed = !this.collapsed;
		try { env.storage && env.storage.setItem("saarthierp.nav", this.collapsed ? "collapsed" : "open"); } catch (e) { /* ignore */ }
		const cls = this.shell.getAttribute("class").replace(/\s*collapsed/g, "");
		this.shell.setAttribute("class", this.collapsed ? cls + " collapsed" : cls);
	}

	renderNav(activeId) {
		const s = this.session;
		const groups = {};
		for (const item of s.nav) (groups[item.section] = groups[item.section] || []).push(item);
		mount(this.sidebar,
			this.brandHeader(true, "Payment Platform"),
			Object.entries(groups).map(([sec, items]) => [
				h("div", { class: "sx-nav-section" }, SECTIONS[sec] || sec),
				items.map((it) => h("a", { href: path(it.id), "data-link": "1", class: ["sx-nav-item", it.id === activeId ? "active" : null], "aria-current": it.id === activeId ? "page" : null, title: it.label },
					icon(NAV_ICON[it.id] || "info"), h("span", { class: "sx-nav-label" }, it.label))),
			]),
			h("div", { class: "sx-sidebar-foot" },
				h("button", { type: "button", class: "sx-nav-item sx-hide-mobile", on: { click: () => this.toggleCollapse() }, "aria-label": "Collapse navigation" }, icon("collapse"), h("span", { class: "sx-nav-label" }, "Collapse")),
				h("div", { class: "sx-env" },
					h("div", { class: "sx-env-status" },
						h("span", { class: ["sx-pill-dot", s.financial_writes_enabled ? "success" : "info"] }),
						s.financial_writes_enabled ? "Accounts posting: on" : "Accounts posting: off"),
					"Platform v" + s.version)));
	}

	renderBell() {
		const unread = this.session.unread_notifications || 0;
		const btn = iconButton("bell", unread ? `Notifications, ${unread} unread` : "Notifications", () => this.openBell(), unread ? h("span", { class: "sx-dot" }, unread > 9 ? "9+" : String(unread)) : null);
		mount(this.bellWrap, btn);
	}

	async openBell() {
		const loading = h("div", { style: "padding:10px" }, h("div", { class: "sx-skel" }));
		const menu = dropdown(this.bellWrap, [loading], h("div", { style: "display:flex;justify-content:space-between;align-items:center" }, h("strong", {}, "Notifications"), h("a", { href: path("notifications"), "data-link": "1", style: "font-size:12px" }, "View all")));
		if (!menu) return;
		menu.el.style.width = "360px";
		const res = await apiGet(APP_API + "get_notifications", { limit: 8 });
		if (this.handleAuth(res)) return;
		const list = h("ul", { class: "sx-list-plain", style: "max-height:380px;overflow-y:auto;padding:0 6px" });
		if (!res.ok) mount(list, h("li", {}, (res.error || {}).what || "Could not load notifications."));
		else if (!res.items.length) mount(list, h("li", { class: "sx-muted" }, "You're all caught up."));
		else mount(list, res.items.map((n) => notificationRow(this, n, res.people)));
		if (loading.parentNode) loading.parentNode.replaceChild(list, loading);
	}

	async refreshUnread() {
		const res = await apiGet(APP_API + "get_notifications", { limit: 1, unread_only: 1 });
		if (res && res.ok) { this.session.unread_notifications = res.unread; this.renderBell(); }
	}

	renderProfile() {
		const s = this.session;
		const btn = h("button", { type: "button", class: "sx-profile-btn", "aria-label": "Account menu", "aria-haspopup": "menu", on: { click: () => this.openProfile() } },
			avatar({ name: s.user, full_name: s.full_name, image: s.user_image }), h("span", { class: "sx-hide-mobile", style: "font-weight:550" }, (s.full_name || s.user).split(" ")[0]), icon("chevronDown"));
		mount(this.profileWrap, btn);
	}

	openProfile() {
		const s = this.session;
		dropdown(this.profileWrap, [
			{ label: "Profile and preferences", icon: "user", onClick: () => this.go(path("profile")) },
			{ label: "Notifications", icon: "bell", onClick: () => this.go(path("notifications")) },
			{ label: "Sign out", icon: "logout", onClick: () => this.logout() },
			{ label: "SaarthiERP Desk", icon: "external", href: "/desk" },
		], h("div", {}, h("strong", {}, s.full_name), h("div", { class: "sx-muted", style: "font-size:12px" }, s.user),
			h("div", { class: "sx-muted", style: "font-size:12px;margin-top:6px" }, (s.companies || []).join(", ") || "No company assigned"),
			h("div", { style: "margin-top:6px;display:flex;gap:4px;flex-wrap:wrap" }, s.roles.map((r) => h("span", { class: "sx-badge plain" }, r.replace("SaarthiERP ", "").replace("Payment ", ""))))));
	}

	crumbs(items) {
		const out = [];
		items.forEach((it, i) => {
			if (i) out.push(icon("chevron"));
			if (Array.isArray(it)) out.push(h("a", { href: it[1], "data-link": "1" }, it[0]));
			else out.push(i === items.length - 1 ? h("strong", {}, it) : h("span", {}, it));
		});
		mount(this.crumbsEl, out);
		env.document.title = (typeof items[items.length - 1] === "string" ? items[items.length - 1] : "SaarthiERP") + " · SaarthiERP Payments";
	}

	// ---------------------------------------------------------------- routing
	intercept(e) {
		const a = e.target && e.target.closest ? e.target.closest("a[data-link]") : null;
		if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
		const href = a.getAttribute("href");
		if (!href || !href.startsWith(BASE)) return;
		e.preventDefault();
		this.go(href);
	}

	go(url) {
		const [p, qs] = String(url).split("?");
		const safe = safeAppPath(p) + (qs ? "?" + qs : "");
		env.window.history.pushState(null, "", safe);
		this.route();
	}

	allowed(routeName) {
		const navId = ROUTE_NAV[routeName];
		if (!navId) return true; // notifications, profile: every user of the app
		return this.session.nav.some((n) => n.id === navId);
	}

	async route() {
		const { name, param } = parseRoute(env.window.location.pathname);
		this.setNav(false);
		let target = name;
		if (name === "overview" && !this.allowed("overview")) target = this.session.nav.length ? this.session.nav[0].id : "notfound";
		if (target !== name) return this.go(path(target));
		this.renderNav(ROUTE_NAV[name] || (name === "notifications" ? null : name));
		const root = h("div", {});
		mount(this.content, root);
		if (this.content.focus && this.routed) this.content.focus();
		this.routed = true;
		if (!this.allowed(name)) {
			this.crumbs(["Restricted"]);
			return mount(root, emptyState("You do not have access to this area", "It is available only to users with the required SaarthiERP role.", h("a", { class: "sx-btn", href: path("overview"), "data-link": "1" }, "Go to overview"), "lock"));
		}
		const pages = {
			login: () => this.renderSignedInAtLogin(root),
			overview: () => overviewPage(this, root),
			payments: () => listPage(this, root, "payments"),
			history: () => listPage(this, root, "history"),
			verification: () => listPage(this, root, "verification"),
			approval: () => listPage(this, root, "approval"),
			rejected: () => listPage(this, root, "rejected"),
			payment: () => paymentPage(this, root, param),
			new: () => newPaymentPage(this, root),
			audit: () => auditPage(this, root),
			suppliers: () => suppliersPage(this, root),
			supplier: () => supplierPage(this, root, param),
			notifications: () => notificationsPage(this, root),
			roles: () => rolesPage(this, root),
			settings: () => settingsPage(this, root),
			profile: () => profilePage(this, root),
		};
		try {
			await (pages[name] || (() => notFoundPage(this, root)))();
		} catch (err) {
			// A rendering defect must never leave a blank page.
			mount(root, emptyState("This page could not be displayed", "Reload the page. If it happens again, report it to your administrator.", button("Reload", { icon: "refresh", onClick: () => env.window.location.reload() }), "alert"));
			if (env.window.console) env.window.console.error(err);
		}
	}
}

export function boot() {
	setEnv({ document: window.document, window, fetch: window.fetch.bind(window), storage: (() => { try { return window.localStorage; } catch (e) { return null; } })() });
	const root = document.getElementById("sx-root");
	const app = new App(root, readBoot(document));
	app.start();
	return app;
}

export { relTime, toast };
