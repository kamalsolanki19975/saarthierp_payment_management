(()=>{(function(){"use strict";let x="saarthierp_payment_management",y="payment-management",p="/payment-management",l="data-sepm-home",m="sepm-home-style",a="sepm-home-floating",u="http://www.w3.org/2000/svg",F=["M3 7h18v10H3z","M3 10h18","M7 14h3"],o="a.sepm-home-btn[data-sepm-home]",w=`
${o} {
	display: inline-flex; align-items: center; justify-content: center; gap: 8px;
	height: 36px; padding: 0 14px; border-radius: 8px;
	border: 1px solid #191674 !important; background: #191674 !important;
	color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important;
	font: 500 14px/1 "IBM Plex Sans", var(--font-stack, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
	text-decoration: none !important; white-space: nowrap; cursor: pointer;
	box-shadow: 0 1px 2px rgba(11, 13, 26, 0.12);
	transition: background-color 120ms ease, border-color 120ms ease;
}
${o}:link, ${o}:visited, ${o}:hover, ${o}:focus, ${o}:focus-visible, ${o}:active, ${o} span, ${o} svg {
	color: #FFFFFF !important; -webkit-text-fill-color: #FFFFFF !important; text-decoration: none !important;
}
${o} svg, ${o} svg path { stroke: #FFFFFF !important; fill: none !important; }
${o}:hover { background: #252385 !important; border-color: #252385 !important; }
${o}:active { background: #100E4D !important; border-color: #100E4D !important; box-shadow: none; }
${o}:focus { outline: none !important; }
${o}:focus-visible { outline: 2px solid #8085DB !important; outline-offset: 2px !important; }
[data-theme="dark"] ${o} { border-color: #8085DB !important; }
.sepm-home-slot { margin-right: 8px; }
#${a} { position: fixed; right: 24px; bottom: 24px; z-index: 1030; height: 44px; padding: 0 18px; box-shadow: 0 6px 20px rgba(11, 13, 26, 0.25); }
@media (max-width: 575px) {
	#${a} { right: 16px; bottom: 16px; }
	${o}.sepm-home-slot span { display: none; }
	${o}.sepm-home-slot { padding: 0 10px; }
}
@media print { .sepm-home-btn { display: none !important; } }
`;function d(){let t=window.frappe&&frappe.boot&&frappe.boot[x];return t&&t.route===p&&t.page===y?t:null}function $(){try{return frappe.get_route&&frappe.get_route()||[]}catch(t){return[]}}function s(){let t=$().filter(Boolean);if(!t.length)return!0;let n=String(frappe.boot&&frappe.boot.home_page||"").toLowerCase(),e=String(t[0]).toLowerCase();return t.length===1&&(e===n||["saarthi-home","desktop","home","apps"].includes(e))}function k(){if(document.getElementById(m))return;let t=document.createElement("style");t.id=m,t.textContent=w,document.head.appendChild(t)}function _(){let t=document.createElementNS(u,"svg"),n={width:"16",height:"16",viewBox:"0 0 24 24",fill:"none",stroke:"currentColor","stroke-width":"2","stroke-linecap":"round","stroke-linejoin":"round","aria-hidden":"true",focusable:"false"};for(let[e,r]of Object.entries(n))t.setAttribute(e,r);for(let e of F){let r=document.createElementNS(u,"path");r.setAttribute("d",e),t.appendChild(r)}return t}function v(t){t.defaultPrevented||t.button!==0||t.metaKey||t.ctrlKey||t.shiftKey||t.altKey||(t.preventDefault(),window.location.assign(p))}function f(t,n){let e=document.createElement("a");e.className="sepm-home-btn"+(n?" "+n:""),e.href=p,e.setAttribute(l,"1"),e.setAttribute("title",t.label),e.setAttribute("aria-label",t.label),e.addEventListener("click",v),e.appendChild(_());let r=document.createElement("span");return r.textContent=t.label,e.appendChild(r),e}function c(){let t=document.getElementById(a);t&&t.remove()}function S(){let t=window.frappe&&frappe.container&&frappe.container.page;return t?t.jquery?t[0]:t:null}function h(t){let n=S();if(!n)return!1;if(n.querySelector(`[${l}]`))return!0;let e=n.querySelector(".sh-header-right")||n.querySelector(".page-head .page-actions");return e?(c(),e.insertBefore(f(t,"sepm-home-slot"),e.firstChild),!0):!1}let g=null;function i(){clearTimeout(g);let t=d();if(!t||!s()){c();return}k();let n=0,e=()=>{if(!s())return c();if(!h(t)){if(++n<20)g=setTimeout(e,250);else if(!document.getElementById(a)){let r=f(t);r.id=a,document.body.appendChild(r)}}};e()}function b(){!window.frappe||(frappe.router&&typeof frappe.router.on=="function"&&frappe.router.on("change",i),window.jQuery&&jQuery(document).on("page-change",i),i())}window.saarthierp_payment_management_home={sync:i,on_home:s,entry:d,place:h},document.readyState==="loading"?document.addEventListener("DOMContentLoaded",b):b()})();})();
//# sourceMappingURL=saarthierp_payment_management_home.bundle.AG3BYLDY.js.map
