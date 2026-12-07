// SaarthiERP Payment Management: "Payment Management" button on the Desk home page.
//
// Drawn only when the server put `frappe.boot.saarthierp_payment_management` in this user's boot
// (saarthierp_payment_management/boot.py), i.e. only for users the portal itself admits: an enabled System User
// holding a SaarthiERP role, never Administrator or Guest. The portal page and every API enforce the same rule on the
// server, so this script only decides whether to draw a link. It reads no data and changes nothing.
//
// Placement, first match wins (one button only, never duplicated):
//   1. the SaarthiERP Home header (`.sh-header-right`, when the optional SaarthiERP Home app is installed);
//   2. the standard Desk page head actions (`.page-head .page-actions`);
//   3. a floating button in the corner (Desk home only).
// The click opens the independent SaarthiERP application (/saarthierp) in the current tab; it leaves the Desk.
// Adapted from the production-tested SaarthiERP Desk button (contrast fix: foreground forced against host styles).
(function () {
	"use strict";

	const BOOT_KEY = "saarthierp_payment_management";
	const PAGE = "payment-management";
	const ROUTE = "/payment-management";
	const ATTR = "data-sepm-home";
	const STYLE_ID = "sepm-home-style";
	const FLOATING_ID = "sepm-home-floating";
	const SVG_NS = "http://www.w3.org/2000/svg";
	const ICON_PATHS = ["M3 7h18v10H3z", "M3 10h18", "M7 14h3"];

	// SaarthiERP tokens: indigo-900 #191674 (both themes), hover #252385, active #100E4D, focus #8085DB; 36px control,
	// 8px radius. White on #191674 is about 14.6:1 (WCAG AA: 4.5:1). Selector specificity 0,2,1 plus !important on the
	// foreground so host rules such as `.sh-root a { color: inherit }` cannot make the label unreadable.
	const B = "a.sepm-home-btn[data-sepm-home]";
	const CSS = `
${B} {
	display: inline-flex; align-items: center; justify-content: center; gap: 8px;
	height: 36px; padding: 0 14px; border-radius: 8px;
	border: 1px solid #191674 !important; background: #191674 !important;
	color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important;
	font: 500 14px/1 "IBM Plex Sans", var(--font-stack, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
	text-decoration: none !important; white-space: nowrap; cursor: pointer;
	box-shadow: 0 1px 2px rgba(11, 13, 26, 0.12);
	transition: background-color 120ms ease, border-color 120ms ease;
}
${B}:link, ${B}:visited, ${B}:hover, ${B}:focus, ${B}:focus-visible, ${B}:active, ${B} span, ${B} svg {
	color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important; text-decoration: none !important;
}
${B} svg, ${B} svg path { stroke: #FFFFFF !important; fill: none !important; }
${B}:hover { background: #252385 !important; border-color: #252385 !important; }
${B}:active { background: #100E4D !important; border-color: #100E4D !important; box-shadow: none; }
${B}:focus { outline: none !important; }
${B}:focus-visible { outline: 2px solid #8085DB !important; outline-offset: 2px !important; }
[data-theme="dark"] ${B} { border-color: #8085DB !important; }
.sepm-home-slot { margin-right: 8px; }
#${FLOATING_ID} { position: fixed; right: 24px; bottom: 24px; z-index: 1030; height: 44px; padding: 0 18px; box-shadow: 0 6px 20px rgba(11, 13, 26, 0.25); }
@media (max-width: 575px) {
	#${FLOATING_ID} { right: 16px; bottom: 16px; }
	${B}.sepm-home-slot span { display: none; }
	${B}.sepm-home-slot { padding: 0 10px; }
}
@media print { .sepm-home-btn { display: none !important; } }
`;

	function entry() {
		const e = window.frappe && frappe.boot && frappe.boot[BOOT_KEY];
		// Only the portal route is accepted, whatever the boot says.
		return e && e.route === ROUTE && e.page === PAGE ? e : null;
	}

	function current_route() {
		try {
			return (frappe.get_route && frappe.get_route()) || [];
		} catch (e) {
			return [];
		}
	}

	function on_home() {
		const route = current_route().filter(Boolean);
		if (!route.length) return true;
		const home = String((frappe.boot && frappe.boot.home_page) || "").toLowerCase();
		const first = String(route[0]).toLowerCase();
		return route.length === 1 && (first === home || ["saarthi-home", "desktop", "home", "apps"].includes(first));
	}

	function ensure_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = CSS;
		document.head.appendChild(style);
	}

	function make_icon() {
		const svg = document.createElementNS(SVG_NS, "svg");
		const attrs = { width: "16", height: "16", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
			"stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true",
			focusable: "false" };
		for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, v);
		for (const d of ICON_PATHS) {
			const path = document.createElementNS(SVG_NS, "path");
			path.setAttribute("d", d);
			svg.appendChild(path);
		}
		return svg;
	}

	function open_portal(event) {
		// Normal click: open inside this Desk tab. Ctrl/Cmd/middle click keep the browser's own behaviour.
		if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
			return;
		event.preventDefault();
		window.location.assign(ROUTE);
	}

	function make_button(e, extra_class) {
		const a = document.createElement("a");
		a.className = "sepm-home-btn" + (extra_class ? " " + extra_class : "");
		a.href = ROUTE;
		a.setAttribute(ATTR, "1");
		a.setAttribute("title", e.label);
		a.setAttribute("aria-label", e.label);
		a.addEventListener("click", open_portal);
		a.appendChild(make_icon());
		const label = document.createElement("span");
		label.textContent = e.label; // text only, never HTML
		a.appendChild(label);
		return a;
	}

	function remove_floating() {
		const f = document.getElementById(FLOATING_ID);
		if (f) f.remove();
	}

	function current_page() {
		const p = window.frappe && frappe.container && frappe.container.page;
		return p ? (p.jquery ? p[0] : p) : null;
	}

	function place(e) {
		const page = current_page();
		if (!page) return false;
		if (page.querySelector(`[${ATTR}]`)) return true; // already there: never draw twice
		const slot = page.querySelector(".sh-header-right") || page.querySelector(".page-head .page-actions");
		if (!slot) return false;
		remove_floating();
		slot.insertBefore(make_button(e, "sepm-home-slot"), slot.firstChild);
		return true;
	}

	let timer = null;

	function sync() {
		clearTimeout(timer);
		const e = entry();
		if (!e || !on_home()) {
			remove_floating();
			return;
		}
		ensure_style();
		let tries = 0;
		const attempt = () => {
			if (!on_home()) return remove_floating();
			if (place(e)) return;
			if (++tries < 20) {
				timer = setTimeout(attempt, 250); // the home page renders asynchronously
			} else if (!document.getElementById(FLOATING_ID)) {
				const f = make_button(e);
				f.id = FLOATING_ID;
				document.body.appendChild(f);
			}
		};
		attempt();
	}

	function init() {
		if (!window.frappe) return;
		if (frappe.router && typeof frappe.router.on === "function") frappe.router.on("change", sync);
		if (window.jQuery) jQuery(document).on("page-change", sync);
		sync();
	}

	// Exposed only so tests can drive it with a stub Desk.
	window.saarthierp_payment_management_home = { sync, on_home, entry, place };

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", init);
	} else {
		init();
	}
})();
