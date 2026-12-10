(() => {
  var __defProp = Object.defineProperty;
  var __defProps = Object.defineProperties;
  var __getOwnPropDescs = Object.getOwnPropertyDescriptors;
  var __getOwnPropSymbols = Object.getOwnPropertySymbols;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  var __propIsEnum = Object.prototype.propertyIsEnumerable;
  var __defNormalProp = (obj, key, value) => key in obj ? __defProp(obj, key, { enumerable: true, configurable: true, writable: true, value }) : obj[key] = value;
  var __spreadValues = (a, b) => {
    for (var prop in b || (b = {}))
      if (__hasOwnProp.call(b, prop))
        __defNormalProp(a, prop, b[prop]);
    if (__getOwnPropSymbols)
      for (var prop of __getOwnPropSymbols(b)) {
        if (__propIsEnum.call(b, prop))
          __defNormalProp(a, prop, b[prop]);
      }
    return a;
  };
  var __spreadProps = (a, b) => __defProps(a, __getOwnPropDescs(b));

  // ../saarthierp_payment_management/saarthierp_payment_management/public/js/saarthierp_app/core.js
  var env = { document: null, window: null, fetch: null, storage: null };
  function setEnv(e) {
    Object.assign(env, e);
  }
  function h(tag, props, ...children) {
    const el = env.document.createElement(tag);
    applyProps(el, props);
    append(el, children);
    return el;
  }
  var SVG_NS = "http://www.w3.org/2000/svg";
  function s(tag, attrs, ...children) {
    const el = env.document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {}))
      if (v !== null && v !== void 0 && v !== false)
        el.setAttribute(k, String(v));
    append(el, children);
    return el;
  }
  function applyProps(el, props) {
    if (!props)
      return;
    for (const [k, v] of Object.entries(props)) {
      if (v === null || v === void 0 || v === false)
        continue;
      if (k === "class")
        el.setAttribute("class", Array.isArray(v) ? v.filter(Boolean).join(" ") : v);
      else if (k === "on")
        for (const [ev, fn] of Object.entries(v))
          el.addEventListener(ev, fn);
      else if (k === "text")
        el.appendChild(env.document.createTextNode(String(v)));
      else if (k === "style")
        el.style.cssText = v;
      else if (k === "value")
        el.value = v;
      else if (k === "checked" || k === "disabled" || k === "selected") {
        el[k] = Boolean(v);
        if (v)
          el.setAttribute(k, "");
      } else
        el.setAttribute(k, v === true ? "" : String(v));
    }
  }
  function append(el, children) {
    for (const c of children.flat(Infinity)) {
      if (c === null || c === void 0 || c === false)
        continue;
      el.appendChild(typeof c === "object" ? c : env.document.createTextNode(String(c)));
    }
    return el;
  }
  function clear(el) {
    while (el.firstChild)
      el.removeChild(el.firstChild);
    return el;
  }
  function mount(el, ...children) {
    clear(el);
    return append(el, children);
  }
  var ICONS = {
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
    print: ["M6 9V2h12v7", "M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2", "M6 14h12v8H6z"]
  };
  function icon(name) {
    const paths = ICONS[name] || ICONS.info;
    return s("svg", {
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": 1.8,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true"
    }, ...paths.map((d) => s("path", { d })));
  }
  function newKey() {
    const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-";
    const bytes = new Uint8Array(32);
    const c = env.window && env.window.crypto;
    if (c && typeof c.getRandomValues === "function")
      c.getRandomValues(bytes);
    else
      for (let i = 0; i < bytes.length; i++)
        bytes[i] = Math.floor(Math.random() * 256);
    let out = "";
    for (const b of bytes)
      out += alphabet[b & 63];
    return out;
  }
  var APP_API = "saarthierp_payment_management.saas_api.";
  var ACTION_API = "saarthierp_payment_management.api.";
  var inflight = /* @__PURE__ */ new Map();
  function csrfToken() {
    const meta = env.document && env.document.getElementById && env.document.getElementById("sx-csrf");
    const fromMeta = meta && meta.getAttribute("content");
    if (fromMeta)
      return fromMeta;
    const w = env.window;
    return w && w.frappe && w.frappe.csrf_token || "";
  }
  function query(params) {
    const out = [];
    for (const [k, v] of Object.entries(params || {})) {
      if (v === null || v === void 0 || v === "")
        continue;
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
  async function apiGet(method, params) {
    const url = "/api/method/" + method + (params && Object.keys(params).length ? "?" + query(params) : "");
    if (inflight.has(url))
      return inflight.get(url);
    const p = (async () => {
      let resp;
      try {
        resp = await env.fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } });
      } catch (e) {
        return { ok: false, network: true, error: { code: "NETWORK", what: "The server could not be reached.", action: "Check your connection and try again." } };
      }
      const body = await parse(resp);
      const msg = structured(body);
      if (msg)
        return Object.assign({ status: resp.status }, msg);
      return unstructured(resp, body, false);
    })();
    inflight.set(url, p);
    try {
      return await p;
    } finally {
      inflight.delete(url);
    }
  }
  async function apiPost(method, data) {
    const token = csrfToken();
    if (!token || token === "None") {
      return { ok: false, session_ended: true, error: { code: "SESSION", what: "Your session needs to be refreshed. Sign in again." } };
    }
    let resp;
    try {
      resp = await env.fetch("/api/method/" + method, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": csrfToken() },
        body: JSON.stringify(data || {})
      });
    } catch (e) {
      return { ok: false, network: true, outcome_unknown: true, error: { code: "NETWORK", what: "The server could not be reached.", action: "Check your connection and try again." } };
    }
    const body = await parse(resp);
    const msg = structured(body);
    if (msg)
      return Object.assign({ status: resp.status }, msg);
    return unstructured(resp, body, true);
  }
  function unstructured(resp, body, post) {
    if (resp.status === 401 || resp.status === 403) {
      const sessionExpired = body && (body.session_expired || body.exc_type === "SessionExpired");
      return {
        ok: false,
        status: resp.status,
        session_ended: Boolean(sessionExpired) || resp.status === 401,
        auth_problem: true,
        error: { code: "ACCESS_DENIED", what: "You do not have permission for this, or your session has ended." }
      };
    }
    if (resp.status === 417 && body && body.exc_type === "CSRFTokenError") {
      return { ok: false, status: resp.status, session_ended: true, error: { code: "SESSION", what: "Your session has changed. Sign in again." } };
    }
    return {
      ok: false,
      status: resp.status,
      outcome_unknown: Boolean(post),
      error: { code: "SERVER", what: "The request could not be completed.", action: "Reload and try again." }
    };
  }
  var BASE = "/payment-management";
  var ROUTES = [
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
    ["profile", /^\/profile\/?$/]
  ];
  function parseRoute(pathname) {
    let p = String(pathname || "");
    if (p.startsWith(BASE))
      p = p.slice(BASE.length);
    for (const [name, re] of ROUTES) {
      const m = p.match(re);
      if (m) {
        let param = null;
        if (m[1] !== void 0) {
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
  function path(name, param) {
    const map = {
      login: "/login",
      overview: "/overview",
      payments: "/payments",
      new: "/payments/new",
      history: "/history",
      verification: "/verification",
      approval: "/approval",
      rejected: "/rejected",
      audit: "/audit",
      suppliers: "/suppliers",
      notifications: "/notifications",
      roles: "/admin/roles",
      settings: "/admin/settings",
      profile: "/profile"
    };
    if (name === "payment")
      return BASE + "/payments/" + encodeURIComponent(param);
    if (name === "supplier")
      return BASE + "/suppliers/" + encodeURIComponent(param);
    return BASE + (map[name] || "/overview");
  }
  function safeAppPath(target) {
    if (typeof target !== "string")
      return path("overview");
    if (!target.startsWith(BASE + "/") && target !== BASE)
      return path("overview");
    if (target.includes("//") || target.includes("\\") || /[\u0000-\u001f]/.test(target))
      return path("overview");
    return target;
  }
  function money(amount, currency) {
    const n = Number(amount || 0);
    if (!Number.isFinite(n))
      return "\u2014";
    try {
      if (currency)
        return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 2 }).format(n);
    } catch (e) {
    }
    return (currency ? currency + " " : "") + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 }).format(n);
  }
  function compactMoney(amount, currency) {
    const n = Number(amount || 0);
    try {
      return new Intl.NumberFormat("en-IN", { style: currency ? "currency" : "decimal", currency: currency || void 0, notation: "compact", maximumFractionDigits: 1 }).format(n);
    } catch (e) {
      return money(n, currency);
    }
  }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function toDate(v) {
    if (!v)
      return null;
    const str = String(v);
    const d = new Date(str.length <= 10 ? str + "T00:00:00" : str.replace(" ", "T"));
    return Number.isNaN(d.getTime()) ? null : d;
  }
  function fmtDate(v) {
    const d = toDate(v);
    return d ? `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}` : "\u2014";
  }
  function fmtDateTime(v) {
    const d = toDate(v);
    if (!d)
      return "\u2014";
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    return `${fmtDate(v)}, ${hh}:${mm}`;
  }
  function relTime(v, now) {
    const d = toDate(v);
    if (!d)
      return "\u2014";
    const diff = ((now || new Date()).getTime() - d.getTime()) / 1e3;
    if (diff < 60)
      return "just now";
    if (diff < 3600)
      return Math.floor(diff / 60) + "m ago";
    if (diff < 86400)
      return Math.floor(diff / 3600) + "h ago";
    if (diff < 86400 * 7)
      return Math.floor(diff / 86400) + "d ago";
    return fmtDate(v);
  }
  function monthLabel(key) {
    const [y, m] = String(key).split("-");
    return MONTHS[Number(m) - 1] + " " + String(y).slice(2);
  }
  function initials(name) {
    const parts = String(name || "?").replace(/@.*/, "").split(/[\s._-]+/).filter(Boolean);
    return ((parts[0] || "?")[0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
  }
  var STAGES = {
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
    "Closed - Not Eligible": { label: "Closed (not eligible)", tone: "" }
  };
  function stageMeta(stage) {
    return STAGES[stage] || { label: stage || "Unknown", tone: "" };
  }
  var EVENT_LABELS = {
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
    submission_correction: "Bank reference completed after failed posting"
  };
  function eventMeta(type) {
    const tone = {
      approve: "success",
      submission_succeeded: "success",
      verify: "info",
      routed_to_approval: "info",
      reject: "danger",
      submission_failed: "danger",
      return: "warning",
      workflow_reset: "warning",
      submission_correction: "warning",
      workflow_closed: "warning",
      submission_blocked: "warning"
    }[type] || "";
    return { label: EVENT_LABELS[type] || type, tone };
  }
  function resolveTheme(pref, prefersDark) {
    if (pref === "light" || pref === "dark")
      return pref;
    return prefersDark ? "dark" : "light";
  }
  function storedTheme() {
    try {
      return env.storage && env.storage.getItem("saarthierp.theme") || null;
    } catch (e) {
      return null;
    }
  }
  function applyTheme(pref) {
    const w = env.window;
    const prefersDark = Boolean(w && w.matchMedia && w.matchMedia("(prefers-color-scheme: dark)").matches);
    const theme = resolveTheme(pref, prefersDark);
    env.document.documentElement.setAttribute("data-theme", theme);
    try {
      if (env.storage)
        env.storage.setItem("saarthierp.theme", pref);
    } catch (e) {
    }
    return theme;
  }
  function debounce(fn, ms) {
    let t = null;
    return (...args) => {
      if (t)
        clearTimeout(t);
      t = setTimeout(() => fn(...args), ms);
    };
  }

  // ../saarthierp_payment_management/saarthierp_payment_management/public/js/saarthierp_app/components.js
  function button(label, opts = {}) {
    const b = h("button", {
      type: opts.type || "button",
      class: ["sx-btn", opts.variant, opts.size],
      disabled: opts.disabled,
      "aria-disabled": opts.disabled ? "true" : null,
      "data-tip": opts.tip || null,
      title: opts.disabled && opts.tip ? opts.tip : null,
      "aria-label": opts.ariaLabel || null,
      on: opts.onClick ? { click: (e) => {
        if (!b.disabled)
          opts.onClick(e);
      } } : null
    }, opts.icon ? icon(opts.icon) : null, label);
    return b;
  }
  function setLoading(btn, on) {
    btn.disabled = Boolean(on);
    const cls = btn.getAttribute("class") || "";
    btn.setAttribute("class", on ? cls + " loading" : cls.replace(/\s*loading/g, ""));
  }
  function iconButton(name, label, onClick, extra) {
    return h("button", { type: "button", class: "sx-icon-btn", "aria-label": label, title: label, on: { click: onClick } }, icon(name), extra || null);
  }
  function badge(text, tone, plain) {
    return h("span", { class: ["sx-badge", tone, plain ? "plain" : null] }, text);
  }
  function stageBadge(stage, display) {
    const m = stageMeta(stage);
    const known = display && display !== stage && STAGES[display];
    const el = badge(known ? stageMeta(display).label : m.label, m.tone);
    if (display && display !== stage && !known)
      el.setAttribute("title", display);
    return el;
  }
  function avatar(person, size) {
    const name = person && (person.full_name || person.name) || "?";
    const img = person && person.image;
    return h(
      "span",
      { class: ["sx-avatar", size], title: name, "aria-hidden": "true" },
      img && /^\/(files|private\/files)\//.test(img) ? h("img", { src: img, alt: "" }) : initials(name)
    );
  }
  function personName(people, id) {
    if (!id)
      return "\u2014";
    const p = people && people[id];
    return p && p.full_name || id;
  }
  function alertBox(tone, title, text, ic) {
    return h(
      "div",
      { class: ["sx-alert", tone], role: tone === "danger" ? "alert" : "status" },
      icon(ic || (tone === "danger" || tone === "warning" ? "alert" : "info")),
      h("div", {}, title ? h("strong", {}, title) : null, title && text ? " " : null, text || null)
    );
  }
  function skeletonRows(n = 6, cols = 5) {
    const rows = [];
    for (let i = 0; i < n; i++) {
      const tds = [];
      for (let c = 0; c < cols; c++)
        tds.push(h("td", {}, h("div", { class: "sx-skel", style: `width:${40 + (i * 7 + c * 13) % 50}%` })));
      rows.push(h("tr", {}, tds));
    }
    return h("div", { class: "sx-table-wrap", "aria-busy": "true" }, h("table", { class: "sx-table" }, h("tbody", {}, rows)));
  }
  function skeletonBlock(lines = 4) {
    const out = [];
    for (let i = 0; i < lines; i++)
      out.push(h("div", { class: "sx-skel", style: `width:${55 + i * 17 % 40}%;margin:10px 0` }));
    return h("div", { "aria-busy": "true" }, out);
  }
  function emptyState(title, text, action, ic) {
    return h("div", { class: "sx-empty" }, h("div", { class: "sx-empty-icon" }, icon(ic || "inbox")), h("h3", {}, title), text ? h("p", {}, text) : null, action || null);
  }
  function errorState(err, onRetry) {
    const e = err && err.error || err || {};
    const text = [e.why, e.action].filter(Boolean).join(" ");
    return h(
      "div",
      { class: "sx-empty", role: "alert" },
      h("div", { class: "sx-empty-icon" }, icon("alert")),
      h("h3", {}, e.what || "Something went wrong."),
      text ? h("p", {}, text) : null,
      onRetry ? button("Try again", { icon: "refresh", onClick: onRetry }) : null
    );
  }
  function panel(title, body, opts = {}) {
    return h(
      "section",
      { class: ["sx-panel", opts.class] },
      title || opts.actions ? h("div", { class: "sx-panel-head" }, title ? h("h2", { class: "sx-h2" }, title) : h("span"), opts.actions || null) : null,
      h("div", { class: "sx-panel-body", style: opts.flush ? "padding:0" : null }, body)
    );
  }
  function pageHead(title, subtitle, actions) {
    return h("div", { class: "sx-page-head" }, h("div", {}, h("h1", {}, title), subtitle ? h("p", {}, subtitle) : null), actions ? h("div", { class: "sx-actions" }, actions) : null);
  }
  function table(columns, rows, opts = {}) {
    const head = h("tr", {}, columns.map((c) => {
      const label = c.sortable && opts.onSort ? h(
        "button",
        { type: "button", on: { click: () => opts.onSort(c.key) }, "aria-label": "Sort by " + c.label },
        c.label,
        opts.sortBy === c.key ? opts.sortOrder === "asc" ? " \u2191" : " \u2193" : ""
      ) : c.label;
      return h("th", { class: c.num ? "num" : null, scope: "col", "aria-sort": opts.sortBy === c.key ? opts.sortOrder === "asc" ? "ascending" : "descending" : null }, label);
    }));
    const body = h("tbody", {}, rows.map((row) => {
      const tr = h(
        "tr",
        { class: opts.onRow ? "clickable" : null, tabindex: opts.onRow ? "0" : null },
        columns.map((c) => {
          var _a;
          return h("td", { class: c.num ? "num" : null, "data-label": c.label }, c.render ? c.render(row) : (_a = row[c.key]) != null ? _a : "\u2014");
        })
      );
      if (opts.onRow) {
        tr.addEventListener("click", (e) => {
          if (!(e.target && e.target.closest && e.target.closest("button,a")))
            opts.onRow(row);
        });
        tr.addEventListener("keydown", (e) => {
          if (e.key === "Enter")
            opts.onRow(row);
        });
      }
      return tr;
    }));
    return h("div", { class: "sx-table-wrap" }, h("table", { class: ["sx-table", opts.cards === false ? null : "cards"] }, h("thead", {}, head), body));
  }
  function pager(state, onPage, label) {
    const start = state.start || 0;
    const count = state.count || 0;
    return h(
      "div",
      { class: "sx-pager" },
      h("span", {}, count ? `${start + 1}\u2013${start + count}${state.matching !== void 0 ? " of " + state.matching : ""}${label ? " " + label : ""}` : "No results"),
      h(
        "div",
        { class: "sx-actions" },
        button("Previous", { size: "sm", disabled: start <= 0, onClick: () => onPage(Math.max(0, start - state.limit)) }),
        button("Next", { size: "sm", disabled: !state.has_more, onClick: () => onPage(start + state.limit) })
      )
    );
  }
  var fieldSeq = 0;
  function field(label, control, opts = {}) {
    const tag = (control.tagName || "").toLowerCase();
    const target = ["input", "select", "textarea"].includes(tag) ? control : control.querySelector && control.querySelector("input,select,textarea") || control;
    const id = target.getAttribute("id") || "sx-f-" + ++fieldSeq;
    target.setAttribute("id", id);
    const err = h("div", { class: "sx-error-text", role: "alert" });
    const star = h("span", { class: "sx-required-mark" }, opts.required ? " *" : "");
    const hint = h("div", { class: "sx-hint" }, opts.hint || "");
    const wrap = h("div", { class: ["sx-field", opts.full ? "full" : null] }, h("label", { for: id }, label, star), control, hint, err);
    wrap.setRequired = (on, hintText) => {
      mount(star, on ? " *" : "");
      if (on)
        target.setAttribute("aria-required", "true");
      else
        target.removeAttribute("aria-required");
      if (hintText !== void 0)
        mount(hint, hintText || "");
    };
    wrap.setError = (msg) => {
      mount(err, msg || "");
      const cls = (control.getAttribute("class") || "").replace(/\s*invalid/g, "");
      control.setAttribute("class", msg ? cls + " invalid" : cls);
      if (msg)
        control.setAttribute("aria-invalid", "true");
      else
        control.removeAttribute("aria-invalid");
    };
    return wrap;
  }
  function input(opts = {}) {
    var _a;
    return h("input", {
      class: ["sx-input", opts.num ? "num" : null],
      type: opts.type || "text",
      placeholder: opts.placeholder,
      value: (_a = opts.value) != null ? _a : null,
      name: opts.name,
      inputmode: opts.num ? "decimal" : null,
      autocomplete: opts.autocomplete || "off",
      maxlength: opts.maxlength || null,
      on: opts.on || null
    });
  }
  function select(options, value, opts = {}) {
    const el = h(
      "select",
      { class: "sx-select", name: opts.name, on: opts.on || null },
      options.map(([v, label]) => h("option", { value: v, selected: v === value }, label))
    );
    if (value !== void 0 && value !== null)
      el.value = value;
    return el;
  }
  function textarea(opts = {}) {
    return h("textarea", { class: "sx-textarea", placeholder: opts.placeholder, maxlength: opts.maxlength || 1e3, name: opts.name });
  }
  var lastFocus = null;
  function trapFocus(container, onEscape) {
    container.addEventListener("keydown", (e) => {
      if (e.key === "Escape")
        onEscape();
      if (e.key !== "Tab" || !container.querySelectorAll)
        return;
      const items = Array.from(container.querySelectorAll("button,input,select,textarea,a[href]")).filter((x) => !x.disabled);
      if (!items.length)
        return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && env.document.activeElement === first) {
        last.focus();
        e.preventDefault();
      } else if (!e.shiftKey && env.document.activeElement === last) {
        first.focus();
        e.preventDefault();
      }
    });
  }
  function overlayRoot() {
    return env.document.body;
  }
  function modal({ title, body, actions, onClose, wide }) {
    lastFocus = env.document.activeElement;
    const close = () => {
      if (wrap.parentNode)
        wrap.parentNode.removeChild(wrap);
      if (onClose)
        onClose();
      if (lastFocus && lastFocus.focus)
        lastFocus.focus();
    };
    const box = h(
      "div",
      { class: ["sx-modal", wide ? "wide" : null], role: "dialog", "aria-modal": "true", "aria-label": title },
      h("div", { class: "sx-modal-head" }, h("h2", {}, title)),
      h("div", { class: "sx-modal-body" }, body),
      h("div", { class: "sx-modal-foot" }, actions(close))
    );
    const wrap = h("div", { class: "sx-overlay", on: { click: (e) => {
      if (e.target === wrap)
        close();
    } } }, box);
    trapFocus(wrap, close);
    overlayRoot().appendChild(wrap);
    const first = box.querySelector && box.querySelector("textarea,input,button.primary,button.danger,button");
    if (first && first.focus)
      first.focus();
    return { close, el: wrap };
  }
  function confirmDialog({ title, text, confirmLabel, danger, reason, comment }) {
    return new Promise((resolve) => {
      let done = false;
      const reasonBox = reason ? textarea({ placeholder: "Explain the reason (required)", name: "reason" }) : null;
      const commentBox = comment ? textarea({ placeholder: "Optional comment", name: "comment" }) : null;
      const reasonField = reasonBox ? field("Reason", reasonBox, { required: true }) : null;
      const body = h("div", { style: "display:grid;gap:12px" }, text ? h("p", { style: "margin:0" }, text) : null, reasonField, commentBox ? field("Comment", commentBox, { hint: "Visible in the audit history." }) : null);
      const m = modal({
        title,
        body,
        onClose: () => {
          if (!done)
            resolve(null);
        },
        actions: (close) => [
          button("Cancel", { onClick: close }),
          button(confirmLabel || "Confirm", { variant: danger ? "danger" : "primary", onClick: () => {
            const r = reasonBox ? reasonBox.value.trim() : null;
            if (reasonBox && r.length < 3) {
              reasonField.setError("Enter a reason of at least 3 characters.");
              return;
            }
            done = true;
            resolve({ reason: r, comment: commentBox ? commentBox.value.trim() : null });
            close();
          } })
        ]
      });
      return m;
    });
  }
  function drawer({ title, body, footer }) {
    lastFocus = env.document.activeElement;
    const close = () => {
      if (wrap.parentNode)
        wrap.parentNode.removeChild(wrap);
      if (lastFocus && lastFocus.focus)
        lastFocus.focus();
    };
    const panelEl = h(
      "aside",
      { class: "sx-drawer", role: "dialog", "aria-modal": "true", "aria-label": title },
      h("div", { class: "sx-drawer-head" }, h("h2", {}, title), iconButton("x", "Close", close)),
      h("div", { class: "sx-drawer-body" }, body),
      footer ? h("div", { class: "sx-drawer-foot" }, footer(close)) : null
    );
    const wrap = h("div", { class: "sx-drawer-wrap", on: { click: (e) => {
      if (e.target === wrap)
        close();
    } } }, panelEl);
    trapFocus(wrap, close);
    overlayRoot().appendChild(wrap);
    return { close, el: wrap };
  }
  function dropdown(anchor, items, head) {
    const existing = anchor.querySelector && anchor.querySelector(".sx-menu");
    if (existing) {
      existing.parentNode.removeChild(existing);
      return null;
    }
    const menu = h(
      "div",
      { class: "sx-menu", role: "menu" },
      head ? h("div", { class: "sx-menu-head" }, head) : null,
      items.map((it) => it.nodeType ? it : h(it.href ? "a" : "button", {
        class: "sx-menu-item",
        role: "menuitem",
        href: it.href || null,
        type: it.href ? null : "button",
        on: it.onClick ? { click: () => {
          close();
          it.onClick();
        } } : null
      }, it.icon ? icon(it.icon) : null, it.label))
    );
    const close = () => {
      if (menu.parentNode)
        menu.parentNode.removeChild(menu);
      env.document.removeEventListener("click", outside, true);
      env.document.removeEventListener("keydown", onKey);
    };
    const outside = (e) => {
      if (!(e.target && anchor.contains && anchor.contains(e.target)))
        close();
    };
    const onKey = (e) => {
      if (e.key === "Escape")
        close();
    };
    anchor.appendChild(menu);
    setTimeout(() => {
      env.document.addEventListener("click", outside, true);
      env.document.addEventListener("keydown", onKey);
    }, 0);
    return { close, el: menu };
  }
  var toastHost = null;
  function toast(text, tone = "success", ms = 4200) {
    if (!toastHost || !toastHost.parentNode || toastHost.ownerDocument !== env.document) {
      toastHost = h("div", { class: "sx-toasts", role: "status", "aria-live": "polite" });
      env.document.body.appendChild(toastHost);
    }
    const iconName = tone === "success" ? "check" : tone === "danger" ? "alert" : "info";
    const t = h(
      "div",
      { class: ["sx-toast", tone] },
      h("span", { class: ["sx-toast-icon", tone] }, icon(iconName)),
      h("div", { class: "sx-toast-message" }, text)
    );
    toastHost.appendChild(t);
    setTimeout(() => {
      if (t.parentNode)
        t.parentNode.removeChild(t);
    }, ms);
    return t;
  }
  function tabs(items, active, onChange) {
    return h("div", { class: "sx-tabs", role: "tablist" }, items.map(([id, label, count]) => h("button", {
      type: "button",
      role: "tab",
      class: ["sx-tab", id === active ? "active" : null],
      "aria-selected": id === active ? "true" : "false",
      on: { click: () => onChange(id) }
    }, label, count !== void 0 && count !== null ? h("span", { class: "sx-muted" }, " " + count) : null)));
  }
  function segment(items, active, onChange) {
    return h("div", { class: "sx-segment", role: "group" }, items.map(([id, label]) => h("button", { type: "button", class: id === active ? "active" : null, "aria-pressed": id === active ? "true" : "false", on: { click: () => onChange(id) } }, label)));
  }
  function niceMax(v) {
    if (!(v > 0))
      return 1;
    const p = 10 ** Math.floor(Math.log10(v));
    const n = v / p;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
  }
  function areaChart(points, currency, opts = {}) {
    const W = opts.width || 640;
    const H = opts.height || 220;
    const pad = { l: 56, r: 12, t: 12, b: 28 };
    const max = niceMax(Math.max(0, ...points.map((p) => p.value)));
    const iw = W - pad.l - pad.r;
    const ih = H - pad.t - pad.b;
    const x = (i) => pad.l + (points.length <= 1 ? iw / 2 : i * iw / (points.length - 1));
    const y = (v) => pad.t + ih - v / max * ih;
    const grid = [];
    for (let i = 0; i <= 4; i++) {
      const v = max * i / 4;
      grid.push(s("line", { class: "grid", x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v) }));
      grid.push(s("text", { class: "axis", x: pad.l - 8, y: y(v) + 3, "text-anchor": "end" }, compactMoney(v, currency)));
    }
    const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
    const area = points.length ? `${line} L${x(points.length - 1).toFixed(1)},${y(0)} L${x(0).toFixed(1)},${y(0)} Z` : "";
    return s(
      "svg",
      { class: "sx-chart", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.label || "Trend chart" },
      grid,
      area ? s("path", { class: "area", d: area }) : null,
      line ? s("path", { class: "line", d: line }) : null,
      points.map((p, i) => s(
        "g",
        {},
        s("circle", { class: "pt", cx: x(i), cy: y(p.value), r: 3.5 }, s("title", {}, `${p.label}: ${compactMoney(p.value, currency)}`)),
        s("text", { class: "axis", x: x(i), y: H - 8, "text-anchor": "middle" }, p.label)
      ))
    );
  }
  function stackBar(segments) {
    const total = segments.reduce((a, b) => a + b.value, 0);
    return h(
      "div",
      { style: "display:grid;gap:12px" },
      h(
        "div",
        { class: "sx-stackbar", role: "img", "aria-label": segments.map((x) => `${x.label} ${x.value}`).join(", ") },
        total ? segments.filter((x) => x.value).map((x) => h("div", { style: `width:${x.value / total * 100}%;background:${x.color}`, title: `${x.label}: ${x.value}` })) : null
      ),
      h("div", { class: "sx-legend" }, segments.map((x) => h("span", {}, h("i", { class: "sx-swatch", style: `background:${x.color}` }), `${x.label} `, h("strong", { class: "sx-num" }, String(x.value)))))
    );
  }
  function trendPoints(trend, currency) {
    return (trend || []).map((t) => ({ label: monthLabel(t.month), value: Number((t.amounts || {})[currency] || 0) }));
  }
  function timeline(events, people, opts = {}) {
    if (!events.length)
      return emptyState("No history yet", "Workflow events will appear here.", null, "history");
    return h("ol", { class: "sx-timeline" }, events.map((ev) => {
      const m = eventMeta(ev.event_type);
      const ic = m.tone === "success" ? "check" : m.tone === "danger" ? "x" : m.tone === "warning" ? "return" : "clock";
      const transition = ev.from_state && ev.to_state && ev.from_state !== ev.to_state ? `${stageMeta(ev.from_state).label} \u2192 ${stageMeta(ev.to_state).label}` : null;
      const note = ev.reason || ev.comment;
      return h(
        "li",
        {},
        h("span", { class: ["sx-tl-dot", m.tone] }, icon(ic)),
        h(
          "div",
          { style: "min-width:0" },
          h("div", { class: "sx-tl-title" }, m.label, opts.showPayment && ev.payment_entry ? h("span", { class: "sx-muted" }, " \xB7 " + ev.payment_entry) : null),
          h(
            "div",
            { class: "sx-tl-meta" },
            personName(people, ev.actor),
            " \xB7 ",
            h("time", { datetime: ev.event_time, title: fmtDateTime(ev.event_time) }, relTime(ev.event_time)),
            transition ? " \xB7 " + transition : "",
            ev.cycle ? ` \xB7 review ${ev.cycle}` : ""
          ),
          note ? h("div", { class: "sx-tl-note" }, (ev.reason ? "Reason: " : "Comment: ") + note) : null,
          opts.paymentLink && ev.payment_entry ? opts.paymentLink(ev.payment_entry) : null
        )
      );
    }));
  }

  // ../saarthierp_payment_management/saarthierp_payment_management/public/js/saarthierp_app/pages.js
  function readQuery(search) {
    const q = {};
    const sp = new URLSearchParams(search || "");
    for (const [k, v] of sp.entries())
      if (v)
        q[k] = v;
    return q;
  }
  function writeQuery(state) {
    const sp = new URLSearchParams();
    for (const [k, v] of Object.entries(state))
      if (v !== null && v !== void 0 && v !== "" && v !== 0)
        sp.set(k, String(v));
    const qs = sp.toString();
    const url = env.window.location.pathname + (qs ? "?" + qs : "");
    env.window.history.replaceState(null, "", url);
  }
  var FILTER_KEYS = ["company", "stage", "supplier", "from_date", "to_date", "min_amount", "max_amount", "search"];
  function filtersFromQuery(q) {
    const f = {};
    for (const k of FILTER_KEYS)
      if (q[k])
        f[k] = q[k];
    if (q.q && !f.search)
      f.search = q.q;
    return f;
  }
  var LIST_CONFIG = {
    payments: { title: "Payments", sub: "Every supplier payment you can see, newest submission first.", views: [["all", "All"], ["drafts", "My drafts", "Payment Creator"], ["verification", "Pending verification", "Payment Verifier"], ["approval", "Pending approval", "Payment Approver"], ["returned", "Returned"], ["approved", "Approved"], ["failed", "Posting failed"]] },
    history: { title: "Payment History", sub: "The complete lifecycle of every payment in your scope.", views: [["history", "All stages"]], stageFilter: true },
    verification: { title: "Verification Centre", sub: "Check payments before they go to an approver.", views: [["verification", "Pending verification"], ["returned", "Returned for correction"], ["all", "All payments"]] },
    approval: { title: "Approval Centre", sub: "Approve or reject verified payments. You cannot approve a payment you created, verified or edited.", views: [["approval", "Pending approval"], ["approved", "Approved"], ["failed", "Posting failed"], ["rejected", "Rejected"]] },
    rejected: { title: "Rejected Payments", sub: "Payments rejected by an approver. A rejected Payment Entry cannot be resubmitted.", views: [["rejected", "Rejected"]], rejected: true }
  };
  function listColumns(ctx, opts = {}) {
    const cols = [
      { key: "payment", label: "Payment", sortable: false, render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.payment.name), h("div", { class: "sx-cell-sub" }, r.payment.mode_of_payment || r.payment.reference_no || "")) },
      { key: "supplier", label: "Supplier", sortable: true, render: (r) => h("div", {}, h("div", {}, r.payment.party_name || r.payment.party || "\u2014"), h("div", { class: "sx-cell-sub" }, r.payment.party || "")) },
      { key: "company", label: "Company", render: (r) => r.payment.company || "\u2014" },
      { key: "posting_date", label: "Payment date", sortable: true, render: (r) => fmtDate(r.payment.posting_date) },
      { key: "amount", label: "Amount", num: true, sortable: true, render: (r) => h("span", { class: "sx-num" }, money(r.payment.paid_amount, r.payment.currency)) },
      { key: "stage", label: "Status", render: (r) => stageBadge(r.stage, r.display_status) }
    ];
    if (opts.rejected) {
      cols.push({ key: "reason", label: "Rejection reason", render: (r) => h("span", { title: r.rejection_reason || "" }, (r.rejection_reason || "\u2014").slice(0, 80)) });
      cols.push({ key: "rejected_by", label: "Rejected by", render: (r) => h("div", {}, personName(ctx.people, r.rejected_by), h("div", { class: "sx-cell-sub" }, fmtDateTime(r.rejected_on))) });
    } else {
      cols.push({ key: "creator", label: "Creator", render: (r) => personName(ctx.people, r.creator || r.payment && r.payment.owner) });
    }
    cols.push({ key: "submitted", label: opts.drafts ? "Updated" : "Submitted", sortable: !opts.drafts, render: (r) => {
      const dt = r.last_submitted_on || opts.drafts && r.payment && r.payment.modified;
      return h("span", { title: fmtDateTime(dt) }, relTime(dt));
    } });
    cols.push({ key: "open", label: "", render: (r) => h("a", { href: path("payment", r.payment_entry), class: "sx-btn sm ghost", "data-link": "1" }, "Open") });
    return cols;
  }
  async function listPage(app, root, name) {
    const cfg = LIST_CONFIG[name];
    const roles = new Set(app.session.roles);
    const views = cfg.views.filter((v) => !v[2] || roles.has("SaarthiERP " + v[2]));
    const q = readQuery(env.window.location.search);
    const state = {
      view: views.some((v) => v[0] === q.view) ? q.view : views[0][0],
      start: Number(q.start) || 0,
      sort_by: q.sort_by || "submitted",
      sort_order: q.sort_order || "desc",
      filters: filtersFromQuery(q)
    };
    app.crumbs([cfg.title]);
    const results = h("div", {});
    const chips = h("div", { class: "sx-actions" });
    const search = input({ placeholder: "Search payment, supplier, reference\u2026", value: state.filters.search || "", type: "search" });
    search.setAttribute("aria-label", "Search payments");
    const tabBar = h("div", {});
    const filterBtn = button("Filters", { icon: "filter", onClick: () => openFilters() });
    const sync = () => writeQuery(__spreadValues({ view: state.view !== views[0][0] ? state.view : null, start: state.start, sort_by: state.sort_by !== "submitted" ? state.sort_by : null, sort_order: state.sort_order !== "desc" ? state.sort_order : null }, state.filters));
    const renderChips = () => {
      const labels = { company: "Company", stage: "Status", supplier: "Supplier", from_date: "From", to_date: "To", min_amount: "Min", max_amount: "Max" };
      mount(chips, Object.entries(state.filters).filter(([k]) => k !== "search").map(([k, v]) => h(
        "button",
        { type: "button", class: "sx-chip", "aria-label": `Remove filter ${labels[k]}`, on: { click: () => {
          delete state.filters[k];
          state.start = 0;
          load();
        } } },
        `${labels[k]}: ${k === "stage" ? stageMeta(v).label : v}`,
        icon("x")
      )));
    };
    const renderTabs = () => {
      mount(tabBar, views.length > 1 ? tabs(views.map((v) => [v[0], v[1]]), state.view, (id) => {
        state.view = id;
        state.start = 0;
        load();
      }) : null);
    };
    const toolbar = h("div", { class: "sx-toolbar" }, search, filterBtn, chips);
    async function load() {
      const isDrafts = state.view === "drafts";
      toolbar.style.display = isDrafts ? "none" : "";
      sync();
      renderTabs();
      renderChips();
      mount(results, skeletonRows(8, 7));
      const res = isDrafts ? await apiGet(APP_API + "list_drafts", { start: state.start, limit: 20 }) : await apiGet(APP_API + "list_payments", { view: state.view, start: state.start, limit: 20, sort_by: state.sort_by, sort_order: state.sort_order, filters: state.filters });
      if (app.handleAuth(res))
        return;
      if (!res.ok)
        return mount(results, errorState(res, load));
      const ctx = { people: res.people || { [app.session.user]: { name: app.session.user, full_name: app.session.full_name } } };
      if (!res.items.length) {
        const filtered = !isDrafts && Object.keys(state.filters).length > 0;
        return mount(results, emptyState(
          isDrafts ? "No draft supplier payments" : filtered ? "No payments match these filters" : "Nothing here yet",
          isDrafts ? "Create a new draft payment here or in SaarthiERP, then submit it for verification." : filtered ? "Try removing a filter or widening the date range." : "Payments appear here once they enter the review workflow.",
          filtered ? button("Clear filters", { onClick: () => {
            state.filters = {};
            search.value = "";
            load();
          } }) : roles.has("SaarthiERP Payment Creator") ? h("a", { class: "sx-btn primary", href: path("new"), "data-link": "1" }, icon("new"), "New payment") : null
        ));
      }
      mount(
        results,
        table(listColumns(ctx, { rejected: cfg.rejected || state.view === "rejected", drafts: isDrafts }), res.items, {
          sortBy: isDrafts ? null : state.sort_by,
          sortOrder: state.sort_order,
          onSort: isDrafts ? null : (key) => {
            state.sort_order = state.sort_by === key && state.sort_order === "desc" ? "asc" : "desc";
            state.sort_by = key;
            state.start = 0;
            load();
          },
          onRow: (r) => app.go(path("payment", r.payment_entry))
        }),
        pager({ start: res.start, limit: res.limit, count: res.items.length, has_more: res.has_more, matching: res.matching }, (start) => {
          state.start = start;
          load();
        }, "payments")
      );
    }
    function openFilters() {
      const companies = app.session.companies || [];
      const comp = select([["", "All companies"], ...companies.map((c) => [c, c])], state.filters.company || "");
      const stage = select([["", "Any status"], ...Object.keys(STAGES).filter((s2) => s2 !== "Draft").map((s2) => [s2, STAGES[s2].label])], state.filters.stage || "");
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
        alertBox("", null, "Branch filtering is not available: SaarthiERP branches are not linked to companies or payments.")
      ];
      drawer({
        title: "Filter payments",
        body,
        footer: (close) => [
          button("Reset", { variant: "ghost", onClick: () => {
            state.filters = state.filters.search ? { search: state.filters.search } : {};
            state.start = 0;
            close();
            load();
          } }),
          button("Apply filters", { variant: "primary", onClick: () => {
            if (min.value && max.value && Number(min.value) > Number(max.value)) {
              amountField.setError("Must be at least the minimum amount.");
              return;
            }
            const f = { search: state.filters.search, company: comp.value, stage: stage.value, supplier: sup.value.trim(), from_date: from.value, to_date: to.value, min_amount: min.value.trim(), max_amount: max.value.trim() };
            state.filters = Object.fromEntries(Object.entries(f).filter(([, v]) => v));
            state.start = 0;
            close();
            load();
          } })
        ]
      });
    }
    search.addEventListener("input", debounce(() => {
      const v = search.value.trim();
      if (v)
        state.filters.search = v;
      else
        delete state.filters.search;
      state.start = 0;
      load();
    }, 350));
    const head = pageHead(cfg.title, cfg.sub, roles.has("SaarthiERP Payment Creator") && name === "payments" ? h("a", { class: "sx-btn primary", href: path("new"), "data-link": "1" }, icon("new"), "New payment") : null);
    mount(root, head, tabBar, toolbar, h("section", { class: "sx-panel" }, results));
    await load();
  }
  var RANGES = [["30", "30 days"], ["90", "90 days"], ["365", "12 months"], ["all", "All time"]];
  function rangeDates(range, today) {
    if (range === "all" || !range)
      return { from_date: null, to_date: null };
    const t = today || new Date();
    const from = new Date(t.getTime() - Number(range) * 864e5);
    const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return { from_date: iso(from), to_date: iso(t) };
  }
  async function overviewPage(app, root) {
    app.crumbs(["Overview"]);
    const q = readQuery(env.window.location.search);
    const state = { range: RANGES.some((r) => r[0] === q.range) ? q.range : "90", company: q.company || "" };
    const body = h("div", {});
    const controls = h("div", { class: "sx-actions" });
    async function load() {
      writeQuery({ range: state.range !== "90" ? state.range : null, company: state.company || null });
      const companies = app.session.companies || [];
      const canCreate = (app.session.roles || []).includes("SaarthiERP Payment Creator");
      mount(
        controls,
        companies.length > 1 ? select([["", "All companies"], ...companies.map((c) => [c, c])], state.company, { on: { change: (e) => {
          state.company = e.target.value;
          load();
        } } }) : null,
        segment(RANGES, state.range, (id) => {
          state.range = id;
          load();
        }),
        canCreate ? h("a", { class: "sx-btn accent", href: path("new"), "data-link": "1" }, icon("new"), "New payment") : null
      );
      mount(body, h("div", { class: "sx-kpis" }, [1, 2, 3, 4, 5].map(() => h("div", { class: "sx-kpi" }, h("div", { class: "sx-skel", style: "width:60%" }), h("div", { class: "sx-skel", style: "width:40%;height:22px;margin-top:10px" })))), h("div", { style: "height:16px" }), panel(null, skeletonBlock(6)));
      const res = await apiGet(APP_API + "get_overview", __spreadProps(__spreadValues({}, rangeDates(state.range)), { company: state.company || null }));
      if (app.handleAuth(res))
        return;
      if (!res.ok)
        return mount(body, errorState(res, load));
      mount(body, overviewContent(app, res, state));
    }
    mount(root, pageHead(`Good ${greeting()}, ${(app.session.full_name || "").split(" ")[0] || "there"}`, "Real-time supplier payout pipeline and treasury controls.", controls), body);
    await load();
  }
  function greeting() {
    const hr = new Date().getHours();
    return hr < 12 ? "morning" : hr < 17 ? "afternoon" : "evening";
  }
  function overviewContent(app, res, state) {
    const m = res.metrics;
    const cur = m.primary_currency;
    const sc = m.stage_counts || {};
    const amt = (stage) => ((m.stage_amounts || {})[stage] || {})[cur] || 0;
    const go = (name, extra) => () => app.go(path(name) + (extra ? "?" + new URLSearchParams(extra).toString() : ""));
    const totalVol = (m.totals || []).find((t) => t.currency === cur);
    const kpis = h(
      "div",
      { class: "sx-kpis" },
      h(
        "div",
        { class: "sx-kpi sx-kpi-hero" },
        h("div", { class: "sx-kpi-label" }, icon("trending"), "Total payment volume"),
        h("div", { class: "sx-kpi-value display sx-num" }, cur ? money(totalVol ? totalVol.amount : 0, cur) : "\u2014"),
        h("div", { class: "sx-kpi-foot" }, `${m.count} payments in range` + ((m.totals || []).length > 1 ? ` \xB7 ${(m.totals || []).length - 1} other currenc${(m.totals || []).length > 2 ? "ies" : "y"}` : ""))
      ),
      kpi("Pending verification", sc["Pending Verification"] || 0, amt("Pending Verification"), cur, go("payments", { view: "verification" }), "info"),
      kpi("Pending approval", sc["Pending Approval"] || 0, amt("Pending Approval"), cur, go("payments", { view: "approval" }), "accent"),
      kpi("Approved", sc.Approved || 0, amt("Approved"), cur, go("payments", { view: "approved" }), "success"),
      kpi("Posted to accounts", sc.Submitted || 0, amt("Submitted"), cur, go("history", { stage: "Submitted" }), "success"),
      kpi("Rejected", sc["Rejected by Approver"] || 0, amt("Rejected by Approver"), cur, go("rejected"), "danger"),
      h(
        "div",
        { class: ["sx-kpi", m.waiting_over_threshold ? "tone-warning" : null], "data-tip": `Pending verification or approval for more than ${m.waiting_days} days since entering the stage.` },
        h("div", { class: "sx-kpi-label" }, icon("clock"), `Waiting > ${m.waiting_days} days`),
        h("div", { class: ["sx-kpi-value", "sx-num"], style: m.waiting_over_threshold ? "color:var(--sx-warning)" : null }, String(m.waiting_over_threshold)),
        h("div", { class: "sx-kpi-foot" }, "SLA attention")
      )
    );
    const dist = [
      { label: "Pending verification", value: sc["Pending Verification"] || 0, color: "var(--sx-chart-1)" },
      { label: "Pending approval", value: sc["Pending Approval"] || 0, color: "var(--sx-chart-4)" },
      { label: "Returned", value: sc["Returned by Verifier"] || 0, color: "var(--sx-chart-3)" },
      { label: "Approved / posted", value: (sc.Approved || 0) + (sc.Submitted || 0), color: "var(--sx-chart-2)" },
      { label: "Failed / rejected", value: (sc["Accounting Submission Failed"] || 0) + (sc["Rejected by Approver"] || 0), color: "var(--sx-danger)" }
    ];
    const points = cur ? trendPoints(m.trend, cur) : [];
    const hasTrend = points.some((p) => p.value > 0);
    const queues = (res.queues || []).map((qq) => h(
      "li",
      {},
      h("a", { href: qq.key === "returned" ? path("payments") + "?view=returned" : path("payments") + "?view=" + qq.key, "data-link": "1" }, qq.label),
      h("strong", { class: "sx-num" }, String(qq.count))
    ));
    const recent = res.recent || [];
    return h(
      "div",
      { style: "display:grid;gap:16px" },
      kpis,
      h(
        "div",
        { class: "sx-grid main-side" },
        panel("Payment volume by month", hasTrend ? h("div", {}, areaChart(points, cur, { label: "Monthly payment volume" }), h("div", { class: "sx-muted", style: "font-size:12px;margin-top:6px" }, `By payment date, ${cur}. Rejected, cancelled and closed payments excluded.`)) : emptyState("No volume in this period", "Payments with a payment date in the selected range will be charted here.", null, "overview")),
        h(
          "div",
          { style: "display:grid;gap:16px" },
          panel("Your work", queues.length ? h("ul", { class: "sx-list-plain" }, queues) : h("p", { class: "sx-muted", style: "margin:0" }, "No queues for your roles.")),
          panel("Workflow status", stackBar(dist))
        )
      ),
      h(
        "div",
        { class: "sx-grid main-side" },
        panel("Recent payments", recent.length ? table([
          { key: "p", label: "Payment", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.payment.party_name || r.payment.party), h("div", { class: "sx-cell-sub" }, r.payment.name)) },
          { key: "d", label: "Date", render: (r) => fmtDate(r.payment.posting_date) },
          { key: "a", label: "Amount", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.payment.paid_amount, r.payment.currency)) },
          { key: "s", label: "Status", render: (r) => stageBadge(r.stage, r.display_status) }
        ], recent, { onRow: (r) => app.go(path("payment", r.payment_entry)) }) : emptyState("No payments yet", "Payments entering the workflow appear here."), { flush: true, actions: h("a", { href: path("payments"), "data-link": "1", class: "sx-btn sm ghost" }, "View all") }),
        panel("Recent activity", timeline(res.activity || [], res.people || {}, { showPayment: true }), { actions: h("a", { href: path("audit"), "data-link": "1", class: "sx-btn sm ghost" }, "Audit Centre") })
      )
    );
  }
  function kpi(label, count, amount, cur, onClick, tone) {
    return h(
      "button",
      { type: "button", class: ["sx-kpi", tone ? "tone-" + tone : null], on: { click: onClick }, "aria-label": `${label}: ${count}` },
      h("div", { class: "sx-kpi-label" }, label),
      h("div", { class: "sx-kpi-value sx-num" }, String(count)),
      h("div", { class: "sx-kpi-foot sx-num" }, cur ? money(amount, cur) : "")
    );
  }
  async function auditPage(app, root) {
    app.crumbs(["Audit Centre"]);
    const q = readQuery(env.window.location.search);
    const state = { event_type: q.event_type || "", payment_entry: q.payment_entry || "", events: [], start: 0, people: {} };
    const list = h("div", {});
    const more = h("div", { style: "padding:0 18px 18px" });
    const type = select([["", "All events"], ...Object.entries(EVENT_LABELS).map(([k, v]) => [k, v])], state.event_type, { on: { change: (e) => {
      state.event_type = e.target.value;
      reset();
    } } });
    type.setAttribute("aria-label", "Event type");
    const pe = input({ placeholder: "Payment Entry (exact)", value: state.payment_entry });
    pe.setAttribute("aria-label", "Payment Entry");
    pe.addEventListener("change", () => {
      state.payment_entry = pe.value.trim();
      reset();
    });
    function reset() {
      state.events = [];
      state.start = 0;
      state.people = {};
      writeQuery({ event_type: state.event_type || null, payment_entry: state.payment_entry || null });
      mount(list, skeletonBlock(8));
      page();
    }
    async function page() {
      const res = await apiGet(APP_API + "get_audit_feed", { start: state.start, limit: 25, event_type: state.event_type || null, payment_entry: state.payment_entry || null });
      if (app.handleAuth(res))
        return;
      if (!res.ok)
        return mount(list, errorState(res, reset));
      state.events = state.events.concat(res.events);
      Object.assign(state.people, res.people || {});
      state.start += res.events.length;
      mount(list, timeline(state.events, state.people, { showPayment: true, paymentLink: (name) => h("a", { href: path("payment", name), "data-link": "1", style: "font-size:12px" }, "Open payment") }));
      mount(more, res.has_more ? button("Load older events", { onClick: (e) => {
        e.currentTarget.disabled = true;
        page();
      } }) : state.events.length ? h("p", { class: "sx-muted", style: "margin:0" }, "Beginning of the audit trail in your scope.") : null);
    }
    mount(
      root,
      pageHead("Audit Centre", "Append-only history of every workflow event you are allowed to see. Each event is shown under the company it belonged to when it was recorded."),
      h("div", { class: "sx-toolbar" }, type, pe),
      h("section", { class: "sx-panel" }, h("div", { class: "sx-panel-body" }, list), more)
    );
    reset();
  }
  async function suppliersPage(app, root) {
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
      if (app.handleAuth(res))
        return;
      if (!res.ok)
        return mount(results, errorState(res, load));
      if (!res.items.length)
        return mount(results, emptyState(state.search ? "No matching suppliers" : "No suppliers yet", "Suppliers appear once you can see a payment to them.", null, "suppliers"));
      mount(
        results,
        table([
          { key: "s", label: "Supplier", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.supplier_name), h("div", { class: "sx-cell-sub" }, r.supplier)) },
          { key: "p", label: "Payments", num: true, render: (r) => h("span", { class: "sx-num" }, String(r.payments)) },
          { key: "o", label: "Open", num: true, render: (r) => r.open ? badge(String(r.open), "info") : h("span", { class: "sx-muted" }, "0") },
          { key: "t", label: "Total paid / in review", num: true, render: (r) => h("div", {}, Object.entries(r.totals).map(([c, a]) => h("div", { class: "sx-num" }, money(a, c)))) },
          { key: "l", label: "Last payment", render: (r) => fmtDate(r.last_payment_date) }
        ], res.items, { onRow: (r) => app.go(path("supplier", r.supplier)) }),
        pager({ start: res.start, limit: res.limit, count: res.items.length, has_more: res.has_more, matching: res.matching }, (s2) => {
          state.start = s2;
          load();
        }, "suppliers")
      );
    }
    search.addEventListener("input", debounce(() => {
      state.search = search.value.trim();
      state.start = 0;
      load();
    }, 350));
    mount(root, pageHead("Suppliers", "Suppliers you have paid or are paying, from the payments in your scope."), h("div", { class: "sx-toolbar" }, search), h("section", { class: "sx-panel" }, results));
    await load();
  }
  function paidInvoicesTable(rows) {
    const list = rows || [];
    if (!list.length)
      return h("p", { class: "sx-muted", style: "margin:0" }, "No previous paid invoices found for this supplier in this company.");
    return table([
      { key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, r.bill_no ? "Bill " + r.bill_no : "")) },
      { key: "id", label: "Invoice date", render: (r) => fmtDate(r.invoice_date || r.posting_date) },
      { key: "pd", label: "Payment date", render: (r) => h("div", {}, h("div", {}, r.paid_date ? fmtDate(r.paid_date) : "\u2014"), r.payment_entry ? h("div", { class: "sx-cell-sub" }, r.payment_entry) : null) },
      { key: "g", label: "Amount", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.grand_total, r.currency)) },
      { key: "ag", label: "Aging", num: true, render: (r) => {
        if (r.aging_days === null || r.aging_days === void 0)
          return h("span", { class: "sx-muted" }, "\u2014");
        const d = Number(r.aging_days);
        const tone = d > 45 ? "warning" : d >= 0 ? "success" : "info";
        return badge(`${d} day${Math.abs(d) === 1 ? "" : "s"}`, tone, true);
      } }
    ], list, { cards: false });
  }
  function openItemsTables(open) {
    const inv = open.invoices || [];
    const adv = open.advances || [];
    const paid = open.paid_invoices || [];
    return {
      invoices: inv.length ? table([
        { key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, r.bill_no ? "Bill " + r.bill_no : "")) },
        { key: "d", label: "Invoice date", render: (r) => fmtDate(r.posting_date) },
        { key: "due", label: "Due", render: (r) => fmtDate(r.due_date) },
        { key: "g", label: "Total", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.grand_total, r.currency)) },
        { key: "o", label: "Outstanding", num: true, render: (r) => h("strong", { class: "sx-num" }, money(r.outstanding_amount, r.currency)) }
      ], inv) : emptyState("No outstanding invoices", "Submitted purchase invoices with an outstanding balance appear here.", null, "file"),
      advances: adv.length ? table([
        { key: "n", label: "Advance payment", render: (r) => h("a", { href: path("payment", r.name), "data-link": "1" }, r.name) },
        { key: "d", label: "Date", render: (r) => fmtDate(r.posting_date) },
        { key: "p", label: "Paid", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.paid_amount, r.paid_from_account_currency)) },
        { key: "u", label: "Unallocated", num: true, render: (r) => h("strong", { class: "sx-num" }, money(r.unallocated_amount, r.paid_from_account_currency)) }
      ], adv) : emptyState("No open advances", "Submitted advances with an unallocated balance appear here.", null, "payments"),
      paid_invoices: paidInvoicesTable(paid)
    };
  }
  async function supplierPage(app, root, name) {
    app.crumbs([["Suppliers", path("suppliers")], name]);
    mount(root, skeletonBlock(10));
    const res = await apiGet(APP_API + "get_supplier", { supplier: name });
    if (app.handleAuth(res))
      return;
    if (!res.ok)
      return mount(root, errorState(res, () => supplierPage(app, root, name)));
    const sup = res.supplier || {};
    const sum = res.summary || { payments: 0, open: 0, totals: {} };
    const open = openItemsTables(res.open_items || {});
    let tab = "payments";
    const content = h("div", {});
    const tabBar = h("div", {});
    const render = () => {
      mount(tabBar, tabs([["payments", "Payments", (res.payments || []).length], ["invoices", "Outstanding invoices", (res.open_items.invoices || []).length], ["advances", "Advances", (res.open_items.advances || []).length]], tab, (id) => {
        tab = id;
        render();
      }));
      if (tab === "payments")
        mount(content, (res.payments || []).length ? h(
          "div",
          {},
          table(listColumns({ people: {} }).filter((c) => c.key !== "supplier" && c.key !== "creator"), res.payments, { onRow: (r) => app.go(path("payment", r.payment_entry)) }),
          res.has_more_payments ? h("p", { class: "sx-muted", style: "margin:12px 0 0" }, `Showing the latest ${res.payments.length} of ${res.payments_matching}. `, h("a", { href: path("payments") + "?supplier=" + encodeURIComponent(name), "data-link": "1" }, "See all in Payments")) : null
        ) : emptyState("No payments in your scope", null, null, "payments"));
      else
        mount(content, open[tab]);
    };
    mount(
      root,
      h(
        "div",
        { class: "sx-detail-hero" },
        h(
          "div",
          {},
          h("div", { class: "sx-muted" }, "Supplier"),
          h("h1", { style: "margin:2px 0 6px;font-size:24px;letter-spacing:-0.02em" }, sup.supplier_name || name),
          h("div", { class: "sx-actions" }, badge(sup.name || name, "", true), sup.supplier_group ? badge(sup.supplier_group, "", true) : null, sup.on_hold ? badge("On hold", "warning") : null, sup.disabled ? badge("Disabled", "danger") : null)
        )
      ),
      h(
        "div",
        { class: "sx-kpis", style: "margin-bottom:16px" },
        h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Payments in your scope"), h("div", { class: "sx-kpi-value sx-num" }, String(sum.payments))),
        h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Open in workflow"), h("div", { class: "sx-kpi-value sx-num" }, String(sum.open))),
        h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Paid / in review"), h("div", { class: "sx-kpi-value sx-num" }, Object.entries(sum.totals || {}).map(([c, a]) => money(a, c)).join(" \xB7 ") || "\u2014")),
        h("div", { class: "sx-kpi" }, h("div", { class: "sx-kpi-label" }, "Last payment"), h("div", { class: "sx-kpi-value" }, fmtDate(sum.last_payment_date)))
      ),
      h(
        "div",
        { class: "sx-grid main-side" },
        h("section", { class: "sx-panel" }, h("div", { class: "sx-panel-body" }, tabBar, content)),
        panel("Details", h(
          "dl",
          { class: "sx-dl" },
          h("dt", {}, "Supplier ID"),
          h("dd", {}, sup.name || name),
          h("dt", {}, "Type"),
          h("dd", {}, sup.supplier_type || "\u2014"),
          h("dt", {}, "Group"),
          h("dd", {}, sup.supplier_group || "\u2014"),
          h("dt", {}, "Country"),
          h("dd", {}, sup.country || "\u2014"),
          h("dt", {}, "Tax ID"),
          h("dd", {}, sup.tax_id || "\u2014"),
          h("dt", {}, "Currency"),
          h("dd", {}, sup.default_currency || "\u2014")
        ))
      )
    );
    render();
  }
  async function notificationsPage(app, root) {
    app.crumbs(["Notifications"]);
    const list = h("div", {});
    const state = { start: 0, items: [], unreadOnly: false };
    const markAll = button("Mark all as read", { icon: "check", onClick: async () => {
      const r = await apiPost(APP_API + "mark_notifications_read", { all: 1 });
      if (app.handleAuth(r))
        return;
      if (r.ok) {
        toast(`${r.marked} marked as read`);
        app.refreshUnread();
        reset();
      } else
        toast((r.error || {}).what || "Could not update notifications.", "danger");
    } });
    const filter = h("div", {});
    function reset() {
      state.start = 0;
      state.items = [];
      renderFilter();
      page();
    }
    function renderFilter() {
      mount(filter, segment([["all", "All"], ["unread", "Unread"]], state.unreadOnly ? "unread" : "all", (id) => {
        state.unreadOnly = id === "unread";
        reset();
      }));
    }
    async function page() {
      if (!state.items.length)
        mount(list, skeletonBlock(6));
      const res = await apiGet(APP_API + "get_notifications", { start: state.start, limit: 20, unread_only: state.unreadOnly ? 1 : 0 });
      if (app.handleAuth(res))
        return;
      if (!res.ok)
        return mount(list, errorState(res, reset));
      state.items = state.items.concat(res.items);
      state.start += res.items.length;
      if (!state.items.length)
        return mount(list, emptyState("You're all caught up", "Workflow notifications about your payments appear here. They are in-app only.", null, "bell"));
      mount(
        list,
        h("ul", { class: "sx-list-plain", style: "padding:0 18px" }, state.items.map((n) => notificationRow(app, n, res.people))),
        res.has_more ? h("div", { style: "padding:12px 18px" }, button("Load more", { onClick: page })) : null
      );
    }
    mount(root, pageHead("Notifications", "In-app only. No e-mail or messaging is sent.", markAll), h("div", { class: "sx-toolbar" }, filter), h("section", { class: "sx-panel" }, list));
    reset();
  }
  function notificationRow(app, n, ppl) {
    const open = async () => {
      if (!n.read) {
        apiPost(APP_API + "mark_notifications_read", { names: [n.name] }).then(() => app.refreshUnread());
      }
      app.go(path("payment", n.document_name));
    };
    return h(
      "li",
      { style: "align-items:flex-start" },
      h(
        "button",
        { type: "button", class: "sx-menu-item", style: "padding:6px 0;align-items:flex-start", on: { click: open } },
        avatar((ppl || {})[n.from_user] || { name: n.from_user }, "sm"),
        h(
          "span",
          { style: "display:grid;gap:2px" },
          h("span", { style: n.read ? "color:var(--sx-text-2)" : "font-weight:600" }, n.subject),
          h("span", { class: "sx-muted", style: "font-size:12px" }, `${personName(ppl, n.from_user)} \xB7 ${relTime(n.creation)}`)
        )
      ),
      n.read ? null : badge("New", "accent")
    );
  }
  async function rolesPage(app, root) {
    app.crumbs(["Administration", "Users & Roles"]);
    mount(root, skeletonBlock(8));
    const res = await apiGet(APP_API + "get_roles_overview");
    if (app.handleAuth(res))
      return;
    if (!res.ok)
      return mount(root, errorState(res, () => rolesPage(app, root)));
    mount(
      root,
      pageHead("Users & Roles", "Who holds each SaarthiERP role. Administrator and active Platform Super Admins may grant or remove these roles."),
      alertBox("info", "Role changes are made on the standard user record,", "where SaarthiERP's role-authority rules are enforced (Administrator or an active Platform Super Admin may grant or remove these roles; the last named Super Admin cannot be removed). The link opens SaarthiERP user administration in a new tab."),
      h("div", { style: "height:14px" }),
      h("div", { class: "sx-grid cols-2" }, (res.roles || []).map((r) => panel(r.role.replace("SaarthiERP ", ""), r.users.length ? h("ul", { class: "sx-list-plain" }, r.users.map((u) => h("li", {}, h("span", { style: "display:flex;gap:10px;align-items:center" }, avatar({ name: u.name, full_name: u.full_name }, "sm"), h("span", {}, u.full_name || u.name)), h("span", { class: "sx-muted" }, u.name)))) : h("p", { class: "sx-muted", style: "margin:0" }, "No enabled users hold this role."), { actions: badge(String(r.users.length), "", true) }))),
      h("div", { style: "margin-top:16px" }, h("a", { class: "sx-btn", href: "/desk/user", target: "_blank", rel: "noopener" }, icon("external"), "Open user administration (SaarthiERP)"))
    );
  }
  async function settingsPage(app, root) {
    app.crumbs(["Administration", "System Settings"]);
    mount(root, skeletonBlock(6));
    const res = await apiGet(APP_API + "get_settings");
    if (app.handleAuth(res))
      return;
    if (!res.ok)
      return mount(root, errorState(res, () => settingsPage(app, root)));
    const pc = res.print_config || null;
    let printPanel = null;
    if (pc) {
      if (pc.can_edit) {
        const sel = select((pc.print_formats || ["Standard"]).map((n) => [n, n]), pc.default_print_format || "Standard");
        const saveBtn = button("Save print format", { variant: "primary", onClick: async () => {
          saveBtn.disabled = true;
          const r = await apiPost(APP_API + "set_default_print_format", { print_format: sel.value });
          saveBtn.disabled = false;
          if (app.handleAuth(r))
            return;
          if (!r.ok) {
            const e = r.error || {};
            toast([e.what, e.why, e.action].filter(Boolean).join(" ") || "Could not save print format.", "danger");
            return;
          }
          toast("Default print format updated to " + r.default_print_format + ".", "success");
          await settingsPage(app, root);
        } });
        printPanel = panel("Default Print Format", h(
          "div",
          { style: "display:grid;gap:12px;max-width:460px" },
          field("Payment Entry print format", sel, { hint: "Used automatically when users print verified payments from the panel." }),
          h("div", { class: "sx-actions" }, saveBtn)
        ));
      } else {
        printPanel = panel("Default Print Format", alertBox("info", "Default print format: " + (pc.default_print_format || "Standard") + ".", "Only Administrator can change the default print format."));
      }
    }
    mount(
      root,
      pageHead("System Settings", "Site settings and Administrator print configuration."),
      h(
        "div",
        { style: "display:grid;gap:16px" },
        panel(null, h("ul", { class: "sx-list-plain" }, res.settings.map((s2) => h(
          "li",
          { style: "display:grid;grid-template-columns:240px 1fr;gap:12px" },
          h("strong", {}, s2.label),
          h("div", {}, h("div", {}, s2.value), s2.note ? h("div", { class: "sx-muted", style: "font-size:12px" }, s2.note) : null)
        )))),
        printPanel
      )
    );
  }
  function profilePage(app, root) {
    app.crumbs(["Profile"]);
    const sess = app.session;
    mount(
      root,
      pageHead("Profile", "Your workspace identity comes from your SaarthiERP user account."),
      h(
        "div",
        { class: "sx-grid cols-2" },
        panel("Account", h(
          "div",
          { style: "display:grid;gap:14px" },
          h("div", { style: "display:flex;gap:12px;align-items:center" }, avatar({ name: sess.user, full_name: sess.full_name, image: sess.user_image }), h("div", {}, h("strong", {}, sess.full_name), h("div", { class: "sx-muted" }, sess.user))),
          h(
            "dl",
            { class: "sx-dl" },
            h("dt", {}, "Roles"),
            h("dd", {}, sess.roles.map((r) => r.replace("SaarthiERP ", "")).join(", ")),
            h("dt", {}, "Companies"),
            h("dd", {}, (sess.companies || []).join(", ") || "None assigned"),
            h("dt", {}, "Application"),
            h("dd", {}, "SaarthiERP " + sess.version)
          )
        )),
        panel("Appearance", h(
          "div",
          { style: "display:grid;gap:10px" },
          h("div", { class: "sx-muted" }, "Theme preference is saved to your account."),
          segment([["light", "Light"], ["dark", "Dark"], ["system", "System"]], sess.theme || "system", (id) => {
            app.setTheme(id);
            profilePage(app, root);
          })
        ))
      )
    );
  }
  function notFoundPage(app, root) {
    app.crumbs(["Not found"]);
    mount(root, emptyState("Page not found", "This address does not exist in SaarthiERP.", h("a", { class: "sx-btn primary", href: path("overview"), "data-link": "1" }, "Go to overview"), "search"));
  }

  // ../saarthierp_payment_management/saarthierp_payment_management/public/js/saarthierp_app/payment.js
  var VERIFIED_PRINT_STAGES = /* @__PURE__ */ new Set(["Pending Approval", "Approved", "Submitted", "Accounting Submission Failed"]);
  function printViewUrl(name, format, triggerPrint) {
    const q = new URLSearchParams({ doctype: "Payment Entry", name, format: format || "Standard", no_letterhead: "0" });
    if (triggerPrint)
      q.set("trigger_print", "1");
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
  function openPrintPreview(p, res) {
    const formats = res.print_formats && res.print_formats.length ? res.print_formats : [res.default_print_format || "Standard"];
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
    const body = h(
      "div",
      { style: "display:grid;gap:12px" },
      h(
        "div",
        { style: "display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap" },
        h(
          "div",
          { style: "display:flex;align-items:center;gap:8px;min-width:240px" },
          h("span", { class: "sx-muted", style: "white-space:nowrap" }, "Print format:"),
          sel
        ),
        h("span", { class: "sx-muted", style: "font-size:12px" }, "Default: " + (res.default_print_format || "Standard"))
      ),
      frame
    );
    return modal({
      title: "Print payment: " + p.name,
      wide: true,
      body,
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
          } catch (e) {
          }
          if (env.window && env.window.open)
            env.window.open(printViewUrl(p.name, fmt, true), "_blank", "noopener");
        } })
      ]
    });
  }
  var ACTIONS = {
    submit_for_verification: {
      label: "Submit for verification",
      endpoint: "submit_for_verification",
      variant: "primary",
      icon: "send",
      confirm: "Send this payment to a verifier? It is locked against unreviewed changes: any later edit restarts the review."
    },
    verify: {
      label: "Verify and forward",
      endpoint: "verify",
      variant: "primary",
      icon: "verification",
      comment: true,
      confirm: "Confirm that you have checked this payment. It goes to an approver next."
    },
    return: {
      label: "Return for correction",
      endpoint: "return_to_creator",
      variant: "danger",
      icon: "return",
      reason: true,
      confirm: "The payment goes back to its creator with your reason."
    },
    approve: {
      label: "Approve",
      endpoint: "approve",
      variant: "primary",
      icon: "approval",
      comment: true,
      confirm: "Approve this payment. Approval and posting to accounts are recorded as separate events."
    },
    reject: {
      label: "Reject",
      endpoint: "reject",
      variant: "danger",
      icon: "rejected",
      reason: true,
      confirm: "Rejection is final for this Payment Entry. A new Payment Entry is needed to pay again."
    },
    retry_submission: {
      label: "Retry posting to accounts",
      endpoint: "retry_submission",
      variant: "primary",
      icon: "refresh",
      confirm: "Try posting this approved payment to accounts again. It can never be posted twice."
    }
  };
  function actionOutcome(r) {
    if (r && r.ok)
      return "done";
    if (r && (r.session_ended || r.auth_problem))
      return "auth";
    if (r && r.outcome_unknown)
      return "unknown";
    return "failed";
  }
  async function runAction(app, actionId, payment, wf, opts = {}) {
    const spec = ACTIONS[actionId];
    if (!spec)
      return null;
    const answer = await (opts.confirm || confirmDialog)({
      title: spec.label + ": " + payment,
      text: spec.confirm,
      confirmLabel: spec.label,
      danger: spec.variant === "danger",
      reason: spec.reason,
      comment: spec.comment
    });
    if (!answer)
      return null;
    const args = { payment_entry: payment, expected_version: wf.version || 0, idempotency_key: newKey() };
    if (spec.reason)
      args.reason = answer.reason;
    if (spec.comment && answer.comment)
      args.comment = answer.comment;
    const r = await apiPost(ACTION_API + spec.endpoint, args);
    const outcome = actionOutcome(r);
    if (outcome === "auth")
      app.handleAuth(r);
    else if (outcome === "done")
      toast(spec.label + ": done", "success");
    else if (outcome === "unknown") {
      modal({
        title: "Result not confirmed",
        body: h("p", { style: "margin:0" }, "The server did not confirm the result. The action may already have been saved. The payment has been reloaded: check its current status before trying again. A repeated click cannot act twice."),
        actions: (close) => [button("OK", { variant: "primary", onClick: close })]
      });
    } else {
      const e = r.error || {};
      toast([e.what, e.why, e.action].filter(Boolean).join(" ") || "The action was not done.", "danger", 7e3);
    }
    return outcome;
  }
  var STEPS = [
    ["Submitted", ["Pending Verification", "Verification Completed", "Returned by Verifier", "Pending Approval", "Approved", "Rejected by Approver", "Accounting Submission Failed", "Submitted"]],
    ["Verified", ["Pending Approval", "Approved", "Rejected by Approver", "Accounting Submission Failed", "Submitted"]],
    ["Approved", ["Approved", "Accounting Submission Failed", "Submitted"]],
    ["Posted", ["Submitted"]]
  ];
  function progress(stage) {
    const failedAt = stage === "Rejected by Approver" ? 2 : stage === "Accounting Submission Failed" ? 3 : stage === "Returned by Verifier" ? 1 : -1;
    return h("div", { class: "sx-steps", "aria-label": "Workflow progress" }, STEPS.map(([label, done], i) => {
      const isDone = done.includes(stage) && i !== failedAt;
      const isCurrent = !isDone && (i === failedAt || i > 0 && STEPS[i - 1][1].includes(stage) || i === 0 && stage === "Draft");
      const cls = i === failedAt ? "failed" : isDone ? "done" : isCurrent ? "current" : null;
      return h("div", { class: ["sx-step", cls] }, h("div", { class: "sx-step-bar" }), label);
    }));
  }
  async function paymentPage(app, root, name) {
    const back = env.window.history.length > 1 ? null : path("payments");
    app.crumbs([["Payments", back || path("payments")], name]);
    mount(root, skeletonBlock(12));
    const res = await apiGet(APP_API + "get_payment_workspace", { payment_entry: name });
    if (app.handleAuth(res))
      return;
    if (!res.ok) {
      const nf = res.error && (res.error.code === "NOT_FOUND" || res.status === 404);
      return mount(root, nf ? emptyState("Payment not found", "It does not exist or you do not have access to it.", h("a", { class: "sx-btn", href: path("payments"), "data-link": "1" }, "Back to payments"), "search") : errorState(res, () => paymentPage(app, root, name)));
    }
    renderPayment(app, root, res);
  }
  function renderPayment(app, root, res) {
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
      const b = button(spec.label, {
        variant: spec.variant,
        icon: spec.icon,
        disabled,
        tip: disabled ? "Posting to accounts is disabled on this site." : null,
        onClick: async () => {
          setLoading(b, true);
          const outcome = await runAction(app, a, p.name, wf);
          setLoading(b, false);
          if (outcome && outcome !== "auth")
            reload();
        }
      });
      actionBar.appendChild(b);
    }
    const canPrint = res.can_print === true || res.can_print === void 0 && VERIFIED_PRINT_STAGES.has(wf.stage);
    if (canPrint) {
      actionBar.appendChild(button("Print", { icon: "print", variant: "ghost", onClick: () => openPrintPreview(p, res) }));
    }
    if (p.party_type === "Supplier" && p.party && p.company) {
      actionBar.appendChild(button("Supplier Ledger", { icon: "file", variant: "ghost", onClick: () => openLedgerReport("supplier") }));
      actionBar.appendChild(button("General Ledger", { icon: "file", variant: "ghost", onClick: () => openLedgerReport("general") }));
    }
    const canEditInErp = p.docstatus === 0 && (wf.stage === "Draft" || wf.stage === "Returned by Verifier");
    if (canEditInErp && (wf.creator ? wf.creator === app.session.user : p.owner === app.session.user)) {
      actionBar.appendChild(h("a", { class: "sx-btn ghost", href: res.desk_url, target: "_blank", rel: "noopener", "data-tip": "Payment details are edited on the SaarthiERP Payment Entry. Any edit restarts the review." }, icon("external"), "Edit in SaarthiERP"));
    }
    const hero = h(
      "div",
      { class: "sx-detail-hero" },
      h(
        "div",
        { style: "min-width:0" },
        h("div", { class: "sx-actions", style: "margin-bottom:6px" }, h("span", { class: "sx-muted" }, p.name), stageBadge(wf.stage, wf.display_status), p.docstatus === 1 ? badge("Posted", "success", true) : p.docstatus === 2 ? badge("Cancelled", "", true) : badge("Not posted", "", true)),
        h("div", { class: "sx-amount-xl sx-num" }, money(p.paid_amount, cur)),
        h("div", { class: "sx-sub", style: "margin-top:2px" }, "to ", h("a", { href: path("supplier", p.party), "data-link": "1" }, p.party_name || p.party), ` \xB7 ${p.company} \xB7 ${fmtDate(p.posting_date)}`)
      ),
      actionBar
    );
    const banners = [];
    if (wf.stage === "Approved" && !res.financial_writes_enabled)
      banners.push(alertBox("info", "Approved, not posted.", "Posting to accounts is disabled on this site, so the approval is recorded but nothing is posted to the ledger."));
    if (wf.stage === "Accounting Submission Failed" && wf.submission_error) {
      const e = wf.submission_error;
      banners.push(alertBox("danger", e.what || "Posting to accounts failed.", [e.why, e.action].filter(Boolean).join(" ")));
    }
    if (wf.stage === "Returned by Verifier" && wf.return_reason)
      banners.push(alertBox("warning", "Returned for correction:", wf.return_reason));
    if (wf.stage === "Rejected by Approver")
      banners.push(alertBox("danger", "Rejected by " + personName(ppl, wf.rejected_by) + ":", wf.rejection_reason || ""));
    if (wf.stage === "Closed - Not Eligible")
      banners.push(alertBox("warning", "Review closed.", "This Payment Entry is no longer an outgoing supplier payment. The original creator can resubmit it once it is eligible again."));
    let tab = "details";
    const tabBar = h("div", {});
    const tabBody = h("div", {});
    const events = (res.events || []).slice();
    let nextStart = res.events_next_start;
    const open = openItemsTables(res.open_items || {});
    const ledgerDates = { from: dateOneMonthBefore(p.posting_date), to: p.posting_date };
    const ledgerPages = {
      supplier: { columns: [], items: [], start: 0, limit: 50, matching: 0, has_more: false, loaded: false, loading: false, error: null },
      general: { columns: [], items: [], start: 0, limit: 50, matching: 0, has_more: false, loaded: false, loading: false, error: null }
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
      if (renderLedgerModal)
        renderLedgerModal();
      const result = await apiGet(APP_API + "get_payment_ledger_page", {
        payment_entry: p.name,
        report_type: type,
        from_date: ledgerDates.from,
        to_date: ledgerDates.to,
        start,
        limit: 50,
        refresh: start === 0 ? 1 : 0
      });
      if (request !== ledgerRequests[type])
        return;
      if (app.handleAuth(result)) {
        page.loading = false;
        return;
      }
      page.loading = false;
      page.loaded = true;
      if (!result.ok)
        page.error = result;
      else
        Object.assign(page, result);
      if (renderLedgerModal)
        renderLedgerModal();
    }
    function ledgerTableColumns(columns, rows) {
      const reportColumns = (columns || []).filter((column) => column.fieldname && !column.hidden);
      const visibleColumns = reportColumns.length ? reportColumns : [...new Set(rows.flatMap((row) => Object.keys(row)))].map((fieldname) => ({ fieldname, label: fieldname }));
      return visibleColumns.map((column) => {
        const numeric = ["Currency", "Float", "Int", "Percent"].includes(column.fieldtype);
        return {
          key: column.fieldname,
          label: column.label || column.fieldname,
          num: numeric,
          render: (row) => {
            const value = row[column.fieldname];
            if (value === null || value === void 0 || value === "")
              return "\u2014";
            if (column.fieldtype === "Currency") {
              return money(value, row[column.options] || row.currency || row.presentation_currency || row.account_currency);
            }
            if (column.fieldtype === "Date")
              return fmtDate(value) || String(value);
            return String(value);
          }
        };
      });
    }
    function ledgerReport(type, updateFullLink) {
      const page = ledgerPages[type];
      const reportName = type === "supplier" ? "Supplier Ledger Summary" : "General Ledger";
      const from = input({ type: "date", value: ledgerDates.from });
      from.setAttribute("aria-label", "From date");
      from.addEventListener("change", () => {
        ledgerDates.from = from.value;
        updateFullLink();
      });
      const to = input({ type: "date", value: ledgerDates.to });
      to.setAttribute("aria-label", "To date");
      to.addEventListener("change", () => {
        ledgerDates.to = to.value;
        updateFullLink();
      });
      const filters = h(
        "div",
        { class: "sx-toolbar" },
        field("From date", from),
        field("To date", to),
        button("Run report", { size: "sm", variant: "primary", onClick: () => loadLedger(type, 0) })
      );
      let reportRows;
      if (page.error)
        reportRows = errorState(page.error, () => loadLedger(type, page.start));
      else if (page.loading)
        reportRows = skeletonBlock(8);
      else if (!page.loaded)
        reportRows = emptyState("Choose a date range", "Run the report to see ledger activity for this payment's supplier and company.", null, "overview");
      else if (!page.items.length)
        reportRows = emptyState("No ledger entries", `No ${reportName} rows were found for this date range.`, null, "overview");
      else {
        const rows = table(ledgerTableColumns(page.columns, page.items), page.items);
        reportRows = h(
          "div",
          { style: "display:grid;gap:12px" },
          rows,
          pager(__spreadProps(__spreadValues({}, page), { count: page.items.length }), (next) => loadLedger(type, next), "ledger rows")
        );
      }
      return h("div", { style: "display:grid;gap:12px" }, filters, reportRows);
    }
    function openLedgerReport(type) {
      if (ledgerDialog)
        ledgerDialog.close();
      const reportName = type === "supplier" ? "Supplier Ledger Summary" : "General Ledger";
      const body = h("div", {});
      const fullReportHref = () => {
        const params = new URLSearchParams({ company: p.company, from_date: ledgerDates.from, to_date: ledgerDates.to });
        if (type === "supplier")
          params.set("party", p.party);
        else {
          params.set("party_type", "Supplier");
          params.set("party", JSON.stringify([p.party]));
        }
        return `/app/query-report/${encodeURIComponent(reportName)}?${params}`;
      };
      const fullReport = h("a", { class: "sx-btn ghost", href: fullReportHref(), target: "_blank", rel: "noopener" }, "SaarthiERP report");
      const render = () => mount(body, ledgerReport(type, () => fullReport.setAttribute("href", fullReportHref())));
      renderLedgerModal = render;
      ledgerDialog = modal({
        title: reportName,
        body,
        wide: true,
        onClose: () => {
          renderLedgerModal = null;
          ledgerDialog = null;
        },
        actions: (close) => [
          fullReport,
          button("Download CSV", { variant: "primary", onClick: (e) => downloadLedger(type, e.currentTarget) }),
          button("Close", { onClick: close })
        ]
      });
      render();
      if (!ledgerPages[type].loaded)
        loadLedger(type, 0);
    }
    async function downloadLedger(type, downloadButton) {
      setLoading(downloadButton, true);
      const rows = [];
      let columns = [];
      let start = 0;
      while (true) {
        const result = await apiGet(APP_API + "get_payment_ledger_page", {
          payment_entry: p.name,
          report_type: type,
          from_date: ledgerDates.from,
          to_date: ledgerDates.to,
          start,
          limit: 50,
          refresh: start === 0 ? 1 : 0
        });
        if (app.handleAuth(result)) {
          setLoading(downloadButton, false);
          return;
        }
        if (!result.ok) {
          setLoading(downloadButton, false);
          const error = result.error || {};
          toast([error.what, error.why, error.action].filter(Boolean).join(" ") || "Could not download the ledger report.", "danger", 9e3);
          return;
        }
        if (!Array.isArray(result.items)) {
          setLoading(downloadButton, false);
          toast("The server returned an invalid ledger report page.", "danger", 9e3);
          return;
        }
        if (Array.isArray(result.columns))
          columns = result.columns;
        rows.push(...result.items);
        if (!result.has_more)
          break;
        if (!result.items.length) {
          setLoading(downloadButton, false);
          toast("The ledger report returned an empty page before completion.", "danger", 9e3);
          return;
        }
        start = result.start + result.items.length;
      }
      setLoading(downloadButton, false);
      if (!rows.length) {
        toast("There are no ledger rows to download.", "warning");
        return;
      }
      const visibleColumns = columns.filter((column) => column.fieldname && !column.hidden);
      const fields = visibleColumns.length ? visibleColumns.map((column) => column.fieldname) : [...new Set(rows.flatMap((row) => Object.keys(row)))];
      const headers = visibleColumns.length ? visibleColumns.map((column) => column.label || column.fieldname) : fields;
      const csvCell = (value) => {
        const text = value && typeof value === "object" ? JSON.stringify(value) : String(value != null ? value : "");
        return `"${text.replaceAll('"', '""')}"`;
      };
      const csv = [headers, ...rows.map((row) => fields.map((key) => row[key]))].map((row) => row.map(csvCell).join(",")).join("\r\n");
      const urlApi = env.window.URL;
      if (!urlApi || !urlApi.createObjectURL) {
        toast("This browser cannot download the CSV file.", "danger");
        return;
      }
      const url = urlApi.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
      const link = h("a", { href: url, download: `${type === "supplier" ? "supplier-ledger-summary" : "general-ledger"}-${p.name}-${ledgerDates.from}-${ledgerDates.to}.csv` });
      env.document.body.appendChild(link);
      link.click();
      link.parentNode.removeChild(link);
      urlApi.revokeObjectURL(url);
      toast(`Downloaded ${rows.length} ledger rows.`, "success");
    }
    const renderTab = () => {
      mount(tabBar, tabs([
        ["details", "Details"],
        ["allocation", "Invoices", (p.references || []).length],
        ["supplier", "Supplier"],
        ["documents", "Documents", (res.attachments || []).length],
        ["activity", "Activity", events.length + (nextStart ? "+" : "")]
      ], tab, (id) => {
        tab = id;
        renderTab();
      }));
      if (tab === "details")
        mount(tabBody, detailsTab(p, res));
      else if (tab === "allocation")
        mount(tabBody, allocationTab(p, res));
      else if (tab === "supplier")
        mount(tabBody, supplierTab(app, res, open));
      else if (tab === "documents")
        mount(tabBody, documentsTab(res));
      else {
        const more = nextStart ? button("Show more history", { onClick: async (e) => {
          const btn = e.currentTarget;
          setLoading(btn, true);
          const r = await apiGet(ACTION_API + "get_audit_history", { payment_entry: p.name, start: nextStart, limit: 200 });
          setLoading(btn, false);
          if (app.handleAuth(r))
            return;
          if (!r.ok || !Array.isArray(r.events))
            return toast("Could not load more history.", "danger");
          events.push(...r.events);
          nextStart = r.events.length === 200 ? nextStart + 200 : null;
          renderTab();
        } }) : null;
        mount(tabBody, timeline(events.slice().reverse(), ppl), more ? h("div", { style: "margin-top:8px" }, more) : null);
      }
    };
    const side = h(
      "div",
      { style: "display:grid;gap:16px" },
      panel("Workflow", h("div", { style: "display:grid;gap:14px" }, progress(wf.stage), h(
        "dl",
        { class: "sx-dl", style: "grid-template-columns:110px 1fr" },
        h("dt", {}, "Creator"),
        h("dd", {}, personName(ppl, wf.creator || p.owner)),
        h("dt", {}, "Submitted"),
        h("dd", {}, wf.last_submitted_on ? fmtDateTime(wf.last_submitted_on) : "\u2014"),
        h("dt", {}, "Verifier"),
        h("dd", {}, wf.verifier ? `${personName(ppl, wf.verifier)} \xB7 ${relTime(wf.verified_on)}` : wf.stage === "Pending Verification" ? "Any eligible verifier" : "\u2014"),
        h("dt", {}, "Approver"),
        h("dd", {}, wf.approver ? `${personName(ppl, wf.approver)} \xB7 ${relTime(wf.approved_on)}` : wf.stage === "Pending Approval" ? "Any eligible approver (not the creator, verifier or an editor)" : "\u2014"),
        h("dt", {}, "Posting"),
        h("dd", {}, wf.submission_status || "\u2014"),
        h("dt", {}, "Review cycle"),
        h("dd", {}, String(wf.cycle || 0)),
        wf.verification_comment ? [h("dt", {}, "Verifier note"), h("dd", {}, wf.verification_comment)] : null,
        wf.approval_comment ? [h("dt", {}, "Approver note"), h("dd", {}, wf.approval_comment)] : null
      ))),
      panel("Recent payments to this supplier", (res.supplier_history || []).length ? h("ul", { class: "sx-list-plain" }, res.supplier_history.slice(0, 5).map((r) => h(
        "li",
        {},
        h("a", { href: path("payment", r.payment_entry), "data-link": "1" }, r.payment_entry),
        h("span", { class: "sx-num" }, money(r.payment.paid_amount, r.payment.currency))
      ))) : h("p", { class: "sx-muted", style: "margin:0" }, "No other payments in your scope."))
    );
    mount(
      root,
      hero,
      banners.length ? h("div", { style: "display:grid;gap:10px;margin-bottom:16px" }, banners) : null,
      h("div", { class: "sx-grid main-side" }, h("section", { class: "sx-panel" }, h("div", { class: "sx-panel-body" }, tabBar, tabBody)), side)
    );
    renderTab();
  }
  function detailsTab(p, res) {
    const cur = p.paid_from_account_currency;
    return h(
      "div",
      { class: "sx-grid cols-2", style: "align-items:start" },
      h("div", {}, h("h3", { class: "sx-h3" }, "Payment"), h(
        "dl",
        { class: "sx-dl" },
        h("dt", {}, "Payment type"),
        h("dd", {}, p.payment_type === "Pay" ? "Outgoing (Pay)" : p.payment_type),
        h("dt", {}, "Payment date"),
        h("dd", {}, fmtDate(p.posting_date)),
        h("dt", {}, "Amount"),
        h("dd", { class: "sx-num" }, money(p.paid_amount, cur)),
        h("dt", {}, "Allocated"),
        h("dd", { class: "sx-num" }, money(p.total_allocated_amount, cur)),
        h("dt", {}, "Unallocated (advance)"),
        h("dd", { class: "sx-num" }, money(p.unallocated_amount, cur)),
        h("dt", {}, "Currency"),
        h("dd", {}, cur || "\u2014"),
        h("dt", {}, "Remarks"),
        h("dd", {}, p.remarks || "\u2014")
      )),
      h(
        "div",
        {},
        h("h3", { class: "sx-h3" }, "Bank"),
        h(
          "dl",
          { class: "sx-dl" },
          h("dt", {}, "Mode of payment"),
          h("dd", {}, p.mode_of_payment || "\u2014"),
          h("dt", {}, "Paid from"),
          h("dd", {}, p.paid_from || "\u2014"),
          h("dt", {}, "Paid to (payable)"),
          h("dd", {}, p.paid_to || "\u2014"),
          h("dt", {}, "Reference / UTR"),
          h("dd", {}, p.reference_no || "\u2014"),
          h("dt", {}, "Reference date"),
          h("dd", {}, fmtDate(p.reference_date)),
          h("dt", {}, "Company"),
          h("dd", {}, p.company)
        ),
        (p.deductions || []).length ? [h("h3", { class: "sx-h3", style: "margin-top:18px" }, "Deductions"), h("ul", { class: "sx-list-plain" }, p.deductions.map((d) => h("li", {}, h("span", {}, d.account), h("span", { class: "sx-num" }, money(d.amount, cur)))))] : null
      )
    );
  }
  function allocationTab(p, res) {
    const refs = p.references || [];
    const proc = {};
    for (const x of res.procurement || [])
      proc[x.invoice] = x;
    if (!refs.length)
      return emptyState("No invoice allocation", "This payment is an advance: the full amount stays unallocated until it is matched to invoices.", null, "file");
    return table([
      { key: "r", label: "Document", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.reference_name), h("div", { class: "sx-cell-sub" }, r.reference_doctype)) },
      { key: "po", label: "PO / receipt", render: (r) => {
        const x = proc[r.reference_name];
        return x ? h("div", { class: "sx-cell-sub" }, [...x.purchase_orders, ...x.purchase_receipts].join(", ") || (x.bill_no ? "Bill " + x.bill_no : "\u2014")) : "\u2014";
      } },
      { key: "d", label: "Due", render: (r) => fmtDate(r.due_date) },
      { key: "t", label: "Invoice total", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.total_amount, p.paid_from_account_currency)) },
      { key: "o", label: "Outstanding", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.outstanding_amount, p.paid_from_account_currency)) },
      { key: "a", label: "Allocated", num: true, render: (r) => h("strong", { class: "sx-num" }, money(r.allocated_amount, p.paid_from_account_currency)) }
    ], refs);
  }
  function supplierTab(app, res, open) {
    const s2 = res.supplier || {};
    return h(
      "div",
      { style: "display:grid;gap:18px" },
      h(
        "div",
        { style: "display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap" },
        h(
          "dl",
          { class: "sx-dl" },
          h("dt", {}, "Supplier"),
          h("dd", {}, s2.supplier_name || res.payment.party_name || res.payment.party),
          h("dt", {}, "Group"),
          h("dd", {}, s2.supplier_group || "\u2014"),
          h("dt", {}, "Type"),
          h("dd", {}, s2.supplier_type || "\u2014"),
          h("dt", {}, "Country"),
          h("dd", {}, s2.country || "\u2014")
        ),
        h("a", { class: "sx-btn sm", href: path("supplier", res.payment.party), "data-link": "1" }, "Supplier profile")
      ),
      h("div", {}, h("h3", { class: "sx-h3" }, "Outstanding invoices (this company)"), open.invoices),
      h("div", {}, h("h3", { class: "sx-h3" }, "Previous advances with unallocated balance"), open.advances)
    );
  }
  function documentsTab(res) {
    const files = res.attachments || [];
    if (!files.length)
      return emptyState("No supporting documents", "Files attached to the Payment Entry in SaarthiERP appear here.", null, "file");
    return h("div", { style: "display:grid;gap:8px" }, files.map((f) => {
      const safe = typeof f.file_url === "string" && /^\/(private\/)?files\//.test(f.file_url);
      const isImg = safe && /\.(png|jpe?g|gif|webp)$/i.test(f.file_url);
      return h(
        "div",
        { class: "sx-file" },
        icon("file"),
        h("div", { style: "flex:1;min-width:0" }, h("div", { class: "sx-cell-main", style: "overflow:hidden;text-overflow:ellipsis" }, f.file_name || f.file_url), h("div", { class: "sx-cell-sub" }, `${f.is_private ? "Private" : "Public"} \xB7 ${fmtDateTime(f.creation)}`)),
        isImg ? h("img", { src: f.file_url, alt: "", style: "width:44px;height:44px;object-fit:cover;border-radius:6px;border:1px solid var(--sx-border)" }) : null,
        safe ? h("a", { class: "sx-btn sm", href: f.file_url, target: "_blank", rel: "noopener" }, "Open") : null
      );
    }));
  }
  function allocationTotals(rows) {
    let total = 0;
    for (const r of rows)
      if (r.selected)
        total += Number(r.allocated || 0);
    return Math.round(total * 100) / 100;
  }
  function referenceRequired(modes, modeName, company) {
    const mode = (modes || []).find((m) => m.name === modeName);
    return Boolean(mode && mode.reference_required && company && mode.reference_required[company]);
  }
  function accountMissing(modes, modeName, company) {
    const mode = (modes || []).find((m) => m.name === modeName);
    return Boolean(mode && mode.account_configured && company && mode.account_configured[company] === false);
  }
  function validateDraft(st, extraSpecs = [], modes = []) {
    const errs = {};
    if (referenceRequired(modes, st.mode_of_payment, st.company)) {
      if (!st.reference_no)
        errs.reference_no = "Required: this mode pays from a bank account.";
      if (!st.reference_date)
        errs.reference_date = "Required: this mode pays from a bank account.";
    }
    for (const spec of extraSpecs) {
      const v = (st.extra || {})[spec.fieldname];
      if (v === void 0 || v === null || v === "")
        errs["extra:" + spec.fieldname] = "Required by your organisation.";
    }
    if (!st.company)
      errs.company = "Choose a company.";
    if (!st.supplier)
      errs.supplier = "Choose a supplier.";
    if (!st.mode_of_payment)
      errs.mode_of_payment = "Choose a mode of payment.";
    else if (accountMissing(modes, st.mode_of_payment, st.company))
      errs.mode_of_payment = "This mode of payment has no default account for the company.";
    if (!st.posting_date)
      errs.posting_date = "Enter the payment date.";
    const amount = Number(st.paid_amount);
    if (!(amount > 0))
      errs.paid_amount = "Enter an amount greater than zero.";
    const selected = st.rows.filter((r) => r.selected);
    if (st.kind === "invoice" && !selected.length)
      errs.allocations = "Select at least one invoice, or choose an advance payment.";
    for (const r of selected) {
      const a = Number(r.allocated);
      if (!(a > 0))
        errs.allocations = `Enter an amount for ${r.name}.`;
      else if (a > Number(r.outstanding_amount) + 1e-3)
        errs.allocations = `${r.name}: allocation exceeds the outstanding amount.`;
    }
    if (amount > 0 && allocationTotals(st.rows) > amount + 1e-3)
      errs.allocations = "Allocated total exceeds the payment amount.";
    return errs;
  }
  async function newPaymentPage(app, root) {
    app.crumbs([["Payments", path("payments")], "New payment"]);
    mount(root, skeletonBlock(8));
    const ctx = await apiGet(APP_API + "get_creation_context");
    if (app.handleAuth(ctx))
      return;
    if (!ctx.ok)
      return mount(root, errorState(ctx, () => newPaymentPage(app, root)));
    if (!ctx.companies.length)
      return mount(root, emptyState("No company assigned", "You need a Company permission to create payments. Ask your administrator.", null, "lock"));
    const st = {
      company: ctx.companies.length === 1 ? ctx.companies[0].name : "",
      supplier: "",
      supplier_name: "",
      mode_of_payment: "",
      posting_date: ctx.today,
      kind: "invoice",
      paid_amount: "",
      reference_no: "",
      reference_date: "",
      remarks: "",
      rows: [],
      advances: [],
      debit_notes: [],
      paid_invoices: [],
      purchase_orders: [],
      purchase_orders_has_more: false,
      purchase_orders_available: false,
      purchase_orders_loading: false,
      purchase_orders_error: null,
      purchase_order_request: 0,
      extra: {}
    };
    const extraSpecs = ctx.extra_fields || [];
    if ((ctx.unsupported_fields || []).length) {
      return mount(root, emptyState(
        "Create this payment in SaarthiERP",
        `Your organisation requires fields this application cannot collect yet: ${ctx.unsupported_fields.join(", ")}.`,
        h("a", { class: "sx-btn", href: "/desk/payment-entry/new", target: "_blank", rel: "noopener" }, icon("external"), "Open SaarthiERP"),
        "file"
      ));
    }
    const currency = () => (ctx.companies.find((c) => c.name === st.company) || {}).default_currency || "";
    const companySel = select([["", "Choose company"], ...ctx.companies.map((c) => [c.name, c.name])], st.company, { on: { change: (e) => {
      st.company = e.target.value;
      refreshReference();
      loadOpen();
    } } });
    const modeSel = select([["", "Choose mode of payment"], ...ctx.modes_of_payment.map((m) => [m.name, m.name])], "", { on: { change: (e) => {
      st.mode_of_payment = e.target.value;
      refreshReference();
    } } });
    const supInput = input({ placeholder: "Search supplier by name or ID" });
    supInput.setAttribute("role", "combobox");
    supInput.setAttribute("aria-autocomplete", "list");
    const supList = h("div", { class: "sx-menu", style: "display:none;left:0;right:auto;width:100%;max-height:260px;overflow-y:auto", role: "listbox" });
    const supWrap = h("div", { class: "sx-rel" }, supInput, supList);
    const dateIn = input({ type: "date", value: st.posting_date });
    dateIn.addEventListener("change", () => {
      st.posting_date = dateIn.value;
    });
    const amountIn = input({ num: true, placeholder: "0.00" });
    amountIn.addEventListener("input", () => {
      st.paid_amount = amountIn.value.trim();
      renderSummary();
    });
    const refNo = input({ placeholder: "Cheque / UTR number", maxlength: 140 });
    refNo.addEventListener("input", () => {
      st.reference_no = refNo.value.trim();
    });
    const refDate = input({ type: "date" });
    refDate.addEventListener("change", () => {
      st.reference_date = refDate.value;
    });
    const remarks = textarea({ placeholder: "Optional remarks" });
    remarks.addEventListener("input", () => {
      st.remarks = remarks.value;
    });
    const fields = {
      company: field("Company", companySel, { required: true }),
      supplier: field("Supplier", supWrap, { required: true }),
      mode_of_payment: field("Mode of payment", modeSel, { required: true, hint: "Its default account for the company is used as the paying bank account." }),
      posting_date: field("Payment date", dateIn, { required: true }),
      paid_amount: field("Payment amount", amountIn, { required: true }),
      reference_no: field("Reference / UTR no.", refNo, { hint: "Required when the payment is made from a bank account." }),
      reference_date: field("Reference date", refDate)
    };
    function refreshReference() {
      const missing = accountMissing(ctx.modes_of_payment, st.mode_of_payment, st.company);
      fields.mode_of_payment.setError(missing ? "This mode of payment has no default account for the company." : "");
      const req = referenceRequired(ctx.modes_of_payment, st.mode_of_payment, st.company);
      fields.reference_no.setRequired(req, req ? "Required: this mode pays from a bank account." : "Not required for this mode of payment.");
      fields.reference_date.setRequired(req);
      if (!req) {
        fields.reference_no.setError("");
        fields.reference_date.setError("");
      }
    }
    const extraFields = extraSpecs.map((spec) => {
      let ctl;
      const set = (v) => {
        st.extra[spec.fieldname] = v;
      };
      if (spec.fieldtype === "Select")
        ctl = select([["", "Choose\u2026"], ...spec.options.map((o) => [o, o])], "", { on: { change: (e) => set(e.target.value) } });
      else if (spec.fieldtype === "Link" && spec.has_more) {
        const linkIn = input({ placeholder: `Search ${spec.label}\u2026`, maxlength: 140 });
        linkIn.setAttribute("role", "combobox");
        linkIn.setAttribute("aria-autocomplete", "list");
        const linkList = h("div", { class: "sx-menu", style: "display:none;left:0;right:auto;width:100%;max-height:240px;overflow-y:auto", role: "listbox" });
        const searchLink = debounce(async () => {
          const qv = linkIn.value.trim();
          const r = await apiGet(APP_API + "search_extra_link", { fieldname: spec.fieldname, query: qv || null });
          if (app.handleAuth(r))
            return;
          if (!r.ok)
            return;
          linkList.style.display = r.items.length ? "block" : "none";
          mount(linkList, r.items.map((opt) => h("button", { type: "button", class: "sx-menu-item", role: "option", on: { click: () => {
            set(opt);
            linkIn.value = opt;
            linkList.style.display = "none";
          } } }, opt)));
        }, 250);
        linkIn.addEventListener("input", () => {
          set("");
          searchLink();
        });
        linkIn.addEventListener("focus", () => searchLink());
        ctl = h("div", { class: "sx-rel" }, linkIn, linkList);
        const closeLink = (e) => {
          if (!ctl.parentNode) {
            env.document.removeEventListener("click", closeLink);
            return;
          }
          if (!(e.target && ctl.contains && ctl.contains(e.target)))
            linkList.style.display = "none";
        };
        env.document.addEventListener("click", closeLink);
      } else if (spec.fieldtype === "Link" && (spec.choices || []).length)
        ctl = select([["", "Choose\u2026"], ...spec.choices.map((o) => [o, o])], "", { on: { change: (e) => set(e.target.value) } });
      else if (spec.fieldtype === "Check")
        ctl = select([["", "Choose\u2026"], ["1", "Yes"], ["0", "No"]], "", { on: { change: (e) => set(e.target.value) } });
      else if (spec.fieldtype === "Date") {
        ctl = input({ type: "date" });
        ctl.addEventListener("change", () => set(ctl.value));
      } else if (["Int", "Float", "Currency"].includes(spec.fieldtype)) {
        ctl = input({ num: true });
        ctl.addEventListener("input", () => set(ctl.value.trim()));
      } else if (spec.fieldtype === "Small Text" || spec.fieldtype === "Text") {
        ctl = textarea({});
        ctl.addEventListener("input", () => set(ctl.value));
      } else {
        ctl = input({ maxlength: 140 });
        ctl.addEventListener("input", () => set(ctl.value.trim()));
      }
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
        st.rows.forEach((r) => {
          r.selected = false;
        });
        if (st.supplier && st.company && !st.purchase_orders_available)
          loadPurchaseOrders();
      } else {
        st.purchase_order_request++;
        st.purchase_orders_loading = false;
      }
      renderKind();
      renderInvoices();
      renderSummary();
    }));
    const searchSup = debounce(async () => {
      const qv = supInput.value.trim();
      const r = await apiGet(APP_API + "search_suppliers", { query: qv || null });
      if (app.handleAuth(r))
        return;
      if (!r.ok)
        return;
      supList.style.display = r.items.length ? "block" : "none";
      mount(supList, r.items.map((s2) => h("button", { type: "button", class: "sx-menu-item", role: "option", on: { click: () => {
        st.supplier = s2.name;
        st.supplier_name = s2.supplier_name;
        supInput.value = `${s2.supplier_name} (${s2.name})`;
        supList.style.display = "none";
        loadOpen();
      } } }, h("span", {}, s2.supplier_name, h("span", { class: "sx-muted" }, " \xB7 " + s2.name)), s2.on_hold ? badge("On hold", "warning") : null)));
    }, 300);
    supInput.addEventListener("input", () => {
      st.supplier = "";
      searchSup();
    });
    supInput.addEventListener("focus", () => searchSup());
    const closeSup = (e) => {
      if (!supWrap.parentNode) {
        env.document.removeEventListener("click", closeSup);
        return;
      }
      if (!(e.target && supWrap.contains && supWrap.contains(e.target)))
        supList.style.display = "none";
    };
    env.document.addEventListener("click", closeSup);
    async function loadOpen() {
      st.rows = [];
      st.advances = [];
      st.debit_notes = [];
      st.paid_invoices = [];
      st.purchase_order_request++;
      st.purchase_orders = [];
      st.purchase_orders_has_more = false;
      st.purchase_orders_available = false;
      st.purchase_orders_loading = false;
      st.purchase_orders_error = null;
      if (!st.supplier || !st.company) {
        renderInvoices();
        renderSummary();
        return;
      }
      mount(invHost, skeletonBlock(3));
      mount(paidHost, skeletonBlock(3));
      const r = await apiGet(APP_API + "get_supplier_open_items", { supplier: st.supplier, company: st.company });
      if (app.handleAuth(r))
        return;
      if (!r.ok) {
        mount(paidHost);
        return mount(invHost, errorState(r, loadOpen));
      }
      st.rows = r.invoices.map((i) => __spreadProps(__spreadValues({}, i), { selected: false, allocated: i.outstanding_amount }));
      st.advances = r.advances;
      st.debit_notes = r.debit_notes || [];
      st.paid_invoices = r.paid_invoices || [];
      renderInvoices();
      renderSummary();
      if (st.kind === "advance")
        loadPurchaseOrders();
    }
    async function loadPurchaseOrders(start = 0) {
      if (!st.supplier || !st.company)
        return;
      const request = ++st.purchase_order_request;
      const append2 = start > 0;
      st.purchase_orders_loading = true;
      st.purchase_orders_error = null;
      if (!append2) {
        st.purchase_orders = [];
        st.purchase_orders_has_more = false;
        st.purchase_orders_available = false;
      }
      renderInvoices();
      const r = await apiGet(APP_API + "get_supplier_open_items", {
        supplier: st.supplier,
        company: st.company,
        include_purchase_orders: 1,
        purchase_order_start: start,
        purchase_order_limit: 50
      });
      if (request !== st.purchase_order_request || st.kind !== "advance")
        return;
      if (app.handleAuth(r))
        return;
      st.purchase_orders_loading = false;
      if (!r.ok) {
        st.purchase_orders_error = r;
        renderInvoices();
        return;
      }
      st.purchase_orders = append2 ? st.purchase_orders.concat(r.purchase_orders || []) : r.purchase_orders || [];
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
      const invoiceList = st.kind === "advance" ? alertBox("info", "Advance payment.", "The full amount is recorded as an unallocated advance to the supplier. It can be matched to invoices later in SaarthiERP.") : !st.rows.length ? emptyState("No outstanding invoices", "This supplier has no submitted purchase invoices with a balance in this company. Use an advance payment instead.", null, "file") : table([
        { key: "sel", label: "Pay", render: (r) => {
          const cb = h("input", { type: "checkbox", checked: r.selected, "aria-label": "Pay " + r.name });
          cb.addEventListener("change", () => {
            r.selected = cb.checked;
            renderSummary();
          });
          return cb;
        } },
        { key: "n", label: "Invoice", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), h("div", { class: "sx-cell-sub" }, (r.bill_no ? "Bill " + r.bill_no + " \xB7 " : "") + "due " + fmtDate(r.due_date))) },
        { key: "o", label: "Outstanding", num: true, render: (r) => h("span", { class: "sx-num" }, money(r.outstanding_amount, r.currency)) },
        { key: "a", label: "Allocate", num: true, render: (r) => {
          const i = input({ num: true, value: r.allocated });
          i.setAttribute("aria-label", "Allocate to " + r.name);
          i.style.width = "130px";
          i.addEventListener("input", () => {
            r.allocated = i.value;
            if (Number(i.value) > 0)
              r.selected = true;
            renderSummary();
          });
          return i;
        } }
      ], st.rows, { cards: false });
      const debitNotes = st.debit_notes.length ? h(
        "div",
        { style: "margin-top:16px" },
        h("h3", { class: "sx-h3" }, "Supplier debit notes"),
        table([
          { key: "name", label: "Debit note", render: (r) => h("div", {}, h("div", { class: "sx-cell-main" }, r.name), r.bill_no ? h("div", { class: "sx-cell-sub" }, "Bill " + r.bill_no) : null) },
          { key: "date", label: "Date", render: (r) => fmtDate(r.posting_date) },
          { key: "against", label: "Return against", render: (r) => r.return_against || "\u2014" },
          { key: "total", label: "Amount", num: true, render: (r) => money(r.grand_total, r.currency) },
          { key: "outstanding", label: "Outstanding", num: true, render: (r) => money(r.outstanding_amount, r.currency) }
        ], st.debit_notes, { cards: false }),
        h("p", { class: "sx-muted", style: "font-size:12px;margin:8px 0 0" }, "Debit notes are shown for reference and are not selectable as payment allocations.")
      ) : null;
      const purchaseOrders = st.kind === "advance" ? renderPurchaseOrders() : null;
      mount(invHost, invoiceList, debitNotes, purchaseOrders);
      mount(advHost, st.advances.length ? h(
        "div",
        { style: "margin-top:16px" },
        h("h3", { class: "sx-h3" }, "Previous advances with unallocated balance"),
        h("ul", { class: "sx-list-plain" }, st.advances.map((a) => h("li", {}, h("span", {}, a.name, h("span", { class: "sx-muted" }, " \xB7 " + fmtDate(a.posting_date))), h("strong", { class: "sx-num" }, money(a.unallocated_amount, a.paid_from_account_currency))))),
        h("p", { class: "sx-muted", style: "font-size:12px" }, "Shown for reference. Allocating existing advances to invoices is done in SaarthiERP (Payment Reconciliation).")
      ) : null);
      mount(paidHost, paidInvoicesTable(st.paid_invoices));
    }
    function renderPurchaseOrders() {
      if (st.purchase_orders_error)
        return h(
          "div",
          { style: "margin-top:16px" },
          h("h3", { class: "sx-h3" }, "Supplier purchase orders"),
          errorState(st.purchase_orders_error, () => loadPurchaseOrders(st.purchase_orders.length))
        );
      if (st.purchase_orders_loading && !st.purchase_orders.length)
        return h(
          "div",
          { style: "margin-top:16px" },
          h("h3", { class: "sx-h3" }, "Supplier purchase orders"),
          skeletonBlock(3)
        );
      if (!st.purchase_orders_available && !st.purchase_orders_loading)
        return null;
      const content = st.purchase_orders.length ? table([
        { key: "name", label: "Purchase order", render: (r) => r.name },
        { key: "date", label: "Date", render: (r) => fmtDate(r.transaction_date) },
        { key: "schedule", label: "Schedule date", render: (r) => fmtDate(r.schedule_date) },
        { key: "status", label: "Status", render: (r) => r.status || "\u2014" },
        { key: "total", label: "Amount", num: true, render: (r) => money(r.grand_total, r.currency) }
      ], st.purchase_orders, { cards: false }) : emptyState("No submitted purchase orders", "No purchase orders for this supplier are available in the selected company.", null, "file");
      return h(
        "div",
        { style: "margin-top:16px" },
        h("h3", { class: "sx-h3" }, "Supplier purchase orders"),
        content,
        st.purchase_orders_loading && st.purchase_orders.length ? h("p", { class: "sx-muted", style: "font-size:12px" }, "Loading more purchase orders\u2026") : null,
        st.purchase_orders_has_more && !st.purchase_orders_loading ? button("Load more purchase orders", { size: "sm", variant: "ghost", onClick: () => loadPurchaseOrders(st.purchase_orders.length) }) : null
      );
    }
    function renderSummary() {
      const alloc = allocationTotals(st.rows);
      const amount = Number(st.paid_amount) || 0;
      const c = currency();
      mount(
        summary,
        h(
          "ul",
          { class: "sx-list-plain" },
          h("li", {}, h("span", {}, "Payment amount"), h("strong", { class: "sx-num" }, money(amount, c))),
          h("li", {}, h("span", {}, "Allocated to invoices"), h("span", { class: "sx-num" }, money(alloc, c))),
          h("li", {}, h("span", {}, "Unallocated (advance)"), h("span", { class: "sx-num", style: amount - alloc < 0 ? "color:var(--sx-danger)" : null }, money(amount - alloc, c)))
        ),
        st.kind === "invoice" && alloc > 0 && Math.abs(alloc - amount) > 1e-3 ? button("Set amount to allocated total", { size: "sm", variant: "ghost", onClick: () => {
          st.paid_amount = String(alloc);
          amountIn.value = String(alloc);
          renderSummary();
        } }) : null
      );
    }
    const createBtn = button("Create draft payment", { variant: "primary", icon: "check", onClick: async () => {
      const errs = validateDraft(st, extraSpecs, ctx.modes_of_payment);
      for (const [k, f] of Object.entries(fields))
        f.setError(errs[k] || "");
      mount(allocErr, errs.allocations || "");
      if (Object.keys(errs).length) {
        toast("Check the highlighted fields.", "warning");
        return;
      }
      setLoading(createBtn, true);
      const payload = {
        company: st.company,
        kind: st.kind,
        supplier: st.supplier,
        mode_of_payment: st.mode_of_payment,
        posting_date: st.posting_date,
        paid_amount: st.paid_amount,
        reference_no: st.reference_no || null,
        reference_date: st.reference_date || null,
        remarks: st.remarks || null,
        extra: st.extra,
        allocations: st.kind === "invoice" ? st.rows.filter((r2) => r2.selected).map((r2) => ({ invoice: r2.name, allocated_amount: r2.allocated })) : []
      };
      const r = await apiPost(APP_API + "create_payment", { data: payload });
      setLoading(createBtn, false);
      if (app.handleAuth(r))
        return;
      if (r.ok) {
        toast("Draft payment " + r.payment_entry + " created. Submit it for verification when ready.");
        app.go(path("payment", r.payment_entry));
        return;
      }
      if (r.outcome_unknown) {
        modal({ title: "Result not confirmed", body: h("p", { style: "margin:0" }, "The server did not confirm whether the draft was created. Check your drafts in Payments before creating it again."), actions: (close) => [button("Open payments", { variant: "primary", onClick: () => {
          close();
          app.go(path("payments"));
        } })] });
        return;
      }
      const e = r.error || {};
      toast([e.what, e.why, e.action].filter(Boolean).join(" "), "danger", 9e3);
    } });
    mount(
      root,
      h("div", { class: "sx-page-head" }, h("div", {}, h("h1", {}, "New payment"), h("p", {}, "Create a draft supplier payment. It is reviewed by a verifier and an approver before anything is posted."))),
      !ctx.financial_writes_enabled ? h("div", { style: "margin-bottom:16px" }, alertBox("info", "Posting to accounts is disabled on this site.", "Payments can be created and reviewed; approved payments are not posted to the ledger.")) : null,
      h(
        "div",
        { class: "sx-grid main-side" },
        h(
          "div",
          { style: "display:grid;gap:16px" },
          panel("Payment", h(
            "div",
            { class: "sx-form-grid" },
            fields.company,
            fields.supplier,
            fields.mode_of_payment,
            fields.posting_date,
            h("div", { class: "sx-field full" }, h("label", {}, "Payment type"), kindHost),
            fields.paid_amount,
            fields.reference_no,
            fields.reference_date,
            field("Remarks", remarks, { full: true })
          )),
          extraFields.length ? panel("Additional details required by your organisation", h("div", { class: "sx-form-grid" }, extraFields)) : null,
          panel("Invoice allocation & supplier documents", h("div", {}, invHost, allocErr, advHost)),
          panel("Previous 5 paid invoices & aging", paidHost)
        ),
        h(
          "div",
          { style: "display:grid;gap:16px;position:sticky;top:76px" },
          panel("Summary", h("div", { style: "display:grid;gap:12px" }, summary, createBtn, h("p", { class: "sx-muted", style: "margin:0;font-size:12px" }, "Creates a draft Payment Entry with SaarthiERP's standard validation. Nothing is submitted or posted.")))
        )
      )
    );
    renderKind();
    renderInvoices();
    renderSummary();
    refreshReference();
  }

  // ../saarthierp_payment_management/saarthierp_payment_management/public/js/saarthierp_app/app.js
  var ROUTE_NAV = {
    overview: "overview",
    payments: "payments",
    payment: "payments",
    new: "new",
    history: "history",
    verification: "verification",
    approval: "approval",
    rejected: "rejected",
    audit: "audit",
    suppliers: "suppliers",
    supplier: "suppliers",
    roles: "roles",
    settings: "settings"
  };
  var NAV_ICON = {
    overview: "overview",
    payments: "payments",
    new: "new",
    history: "history",
    verification: "verification",
    approval: "approval",
    rejected: "rejected",
    audit: "audit",
    suppliers: "suppliers",
    roles: "roles",
    settings: "settings"
  };
  var SECTIONS = { workspace: "Workspace", suppliers: "Suppliers", admin: "Administration" };
  function readBoot(doc) {
    const el = doc.getElementById("sx-boot");
    if (!el)
      return { is_guest: true };
    try {
      return JSON.parse(el.textContent || "{}") || {};
    } catch (e) {
      return { is_guest: true };
    }
  }
  var App = class {
    constructor(root, boot2) {
      this.root = root;
      this.boot = boot2;
      this.session = null;
      this.navOpen = false;
      this.collapsed = false;
      try {
        this.collapsed = env.storage && env.storage.getItem("saarthierp.nav") === "collapsed";
      } catch (e) {
      }
    }
    async start() {
      applyTheme(storedTheme() || this.boot.theme || "system");
      if (this.boot.is_guest)
        return this.renderLogin();
      const s2 = await apiGet(APP_API + "get_app_session");
      if (s2.session_ended)
        return this.renderLogin("Your session has ended. Sign in again.");
      if (!s2.ok)
        return this.renderNoAccess(s2);
      this.session = s2;
      applyTheme(storedTheme() || s2.theme || "system");
      this.renderShell();
      env.window.addEventListener("popstate", () => this.route());
      env.document.addEventListener("click", (e) => this.intercept(e));
      await this.route();
    }
    brandHeader(onDark, subtitle) {
      const wordmarkDark = "/assets/saarthierp_payment_management/images/saarthierp-wordmark-dark.svg";
      const wordmarkLight = "/assets/saarthierp_payment_management/images/saarthierp-wordmark.svg";
      const iconSrc = "/assets/saarthierp_payment_management/images/saarthierp-favicon.png";
      const logo = onDark ? h("img", { class: "sx-logo-wordmark", src: wordmarkDark, alt: "SaarthiERP" }) : [
        h("img", { class: "sx-logo-wordmark sx-logo-light", src: wordmarkLight, alt: "SaarthiERP" }),
        h("img", { class: "sx-logo-wordmark sx-logo-dark", src: wordmarkDark, alt: "SaarthiERP" })
      ];
      return h(
        "div",
        { class: "sx-brand" },
        onDark ? h("img", { class: "sx-logo-icon", src: iconSrc, alt: "SaarthiERP" }) : null,
        h("div", { class: "sx-brand-stack" }, logo, subtitle ? h("span", { class: "sx-brand-sub" }, subtitle) : null)
      );
    }
    renderLogin(message) {
      const usr = input({ type: "email", placeholder: "name@company.com", autocomplete: "username", name: "usr" });
      const pwd = input({ type: "password", placeholder: "Enter your password", autocomplete: "current-password", name: "pwd" });
      const togglePwd = h("button", {
        type: "button",
        class: "sx-pass-toggle",
        "aria-label": "Show password",
        title: "Show password",
        on: { click: () => {
          const hidden = pwd.getAttribute("type") === "password";
          pwd.setAttribute("type", hidden ? "text" : "password");
          togglePwd.setAttribute("aria-label", hidden ? "Hide password" : "Show password");
          togglePwd.setAttribute("title", hidden ? "Hide password" : "Show password");
          mount(togglePwd, icon(hidden ? "eyeOff" : "eye"));
        } }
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
      const form = h(
        "form",
        { class: "sx-auth-card", novalidate: true },
        h(
          "div",
          { class: "sx-auth-head-row" },
          h("span", { class: "sx-pill" }, h("span", { class: "sx-pill-dot" }), "Payment Operations Platform"),
          authThemeBtn
        ),
        h("div", { style: "padding:4px 0 6px" }, this.brandHeader(false, "Payments & Controls")),
        h("div", {}, h("h2", {}, "Sign in"), h("p", { class: "sx-muted", style: "margin:4px 0 0" }, "Access your dedicated payment operations workspace.")),
        message ? alertBox("info", null, message) : null,
        err,
        field("Work email or username", usr),
        field("Password", pwdWrap),
        submit,
        h(
          "div",
          { class: "sx-auth-foot" },
          h("a", { href: "/login#forgot", style: "font-size:12.5px" }, "Forgot password?"),
          h("span", { class: "sx-muted", style: "font-size:12px" }, "Role-enforced access")
        )
      );
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        mount(err);
        if (!usr.value.trim() || !pwd.value)
          return mount(err, alertBox("danger", null, "Enter your username and password."));
        submit.disabled = true;
        let resp;
        let body = {};
        try {
          resp = await env.fetch("/api/method/login", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", Accept: "application/json" },
            body: JSON.stringify({ usr: usr.value.trim(), pwd: pwd.value })
          });
          try {
            body = await resp.json() || {};
          } catch (x) {
            body = {};
          }
        } catch (x) {
          submit.disabled = false;
          return mount(err, alertBox("danger", null, "The server could not be reached. Check your connection."));
        }
        submit.disabled = false;
        if (resp.ok && body && (body.message === "Logged In" || body.message === "No App" || body.home_page)) {
          if (body.message === "No App")
            return env.window.location.assign(body.home_page || "/");
          const session = await apiGet(APP_API + "get_app_session");
          if (!session.ok)
            return env.window.location.assign("/desk");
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
        ["04", "Posted", "Immutable ledger & audit trail", "success"]
      ];
      const hero = h(
        "div",
        { class: "sx-auth-side" },
        this.brandHeader(true, "Payment Platform"),
        h(
          "div",
          { class: "sx-auth-hero-copy" },
          h("span", { class: "sx-auth-kicker" }, "B2B Treasury & Payout Controls"),
          h("h1", {}, "Every vendor payout, verified and governed."),
          h("p", {}, "Purpose-built payment operations with strict maker-checker-approver separation, live ERP reconciliation, and tamper-evident audit trails."),
          h(
            "div",
            { class: "sx-auth-flow", "aria-hidden": "true" },
            h(
              "div",
              { class: "sx-auth-flow-head" },
              h("span", {}, "Approval Pipeline"),
              h("span", { class: "sx-auth-flow-status" }, "Live Controls")
            ),
            stages.map(([num, title, desc, tone]) => h(
              "div",
              { class: "sx-auth-flow-row" },
              h("span", { class: "sx-auth-step-num sx-num" }, num),
              h("div", { class: "sx-auth-step-body" }, h("strong", {}, title), h("span", {}, desc)),
              h("span", { class: ["sx-badge", tone] }, tone === "plain" ? "Stage" : title)
            ))
          )
        ),
        h(
          "div",
          { class: "sx-auth-hero-foot" },
          h("span", {}, "Dedicated Payment Portal \xB7 Separate from back-office admin"),
          h("span", {}, "SaarthiERP by Xoloteq Labs")
        )
      );
      mount(this.root, h("div", { class: "sx-auth" }, hero, h("div", { class: "sx-auth-main" }, h("div", { class: "sx-auth-panel" }, form))));
      usr.focus && usr.focus();
    }
    renderSignedInAtLogin(root) {
      const s2 = this.session;
      this.crumbs(["Sign in"]);
      mount(root, h("div", { class: "sx-auth-inline" }, h("div", { class: "sx-auth-panel" }, h(
        "div",
        { class: "sx-auth-card" },
        h("span", { class: "sx-pill" }, h("span", { class: "sx-pill-dot success" }), "Active Session"),
        h(
          "div",
          { style: "display:flex;align-items:center;gap:12px" },
          avatar({ name: s2.user, full_name: s2.full_name, image: s2.user_image }),
          h("div", {}, h("h2", { style: "margin:0" }, s2.full_name || s2.user), h("p", { class: "sx-muted", style: "margin:2px 0 0" }, s2.user))
        ),
        h("div", { style: "display:flex;gap:6px;flex-wrap:wrap" }, (s2.roles || []).map((r) => h("span", { class: "sx-badge accent plain" }, r.replace("SaarthiERP ", "")))),
        h(
          "div",
          { class: "sx-actions", style: "margin-top:4px" },
          h("a", { class: "sx-btn primary", href: path("overview"), "data-link": "1" }, "Continue to Payment Platform"),
          button("Sign out & switch account", { icon: "logout", onClick: () => this.logout() })
        )
      ))));
    }
    renderNoAccess(res) {
      const e = res && res.error || {};
      mount(this.root, h("div", { class: "sx-auth-main", style: "min-height:100vh" }, h(
        "div",
        { class: "sx-auth-card" },
        emptyState("No access to SaarthiERP", e.what || "Your account does not have a SaarthiERP role.", h("div", { class: "sx-actions", style: "justify-content:center" }, button("Sign out", { icon: "logout", onClick: () => this.logout() })), "lock")
      )));
    }
    renderSessionEnded() {
      mount(this.root, h("div", { class: "sx-auth-main", style: "min-height:100vh" }, h(
        "div",
        { class: "sx-auth-card" },
        emptyState("Your session has ended", "Sign in again to continue. Nothing was changed by the last request.", h(
          "div",
          { class: "sx-actions", style: "justify-content:center" },
          button("Sign in", { variant: "primary", onClick: () => env.window.location.assign(safeAppPath(env.window.location.pathname)) })
        ), "lock")
      )));
    }
    handleAuth(res) {
      if (res && res.session_ended) {
        this.renderSessionEnded();
        return true;
      }
      return false;
    }
    async logout() {
      try {
        await env.fetch("/api/method/logout", { method: "POST", credentials: "same-origin", headers: { Accept: "application/json", "X-Frappe-CSRF-Token": csrfToken() } });
      } catch (e) {
      }
      try {
        env.storage && env.storage.removeItem("saarthierp.nav");
      } catch (e) {
      }
      env.window.location.assign(BASE);
    }
    setTheme(pref) {
      applyTheme(pref);
      this.session.theme = pref;
      apiPost(APP_API + "set_theme", { theme: pref });
    }
    renderShell() {
      const s2 = this.session;
      this.sidebar = h("nav", { class: "sx-sidebar", "aria-label": "Main navigation" });
      this.crumbsEl = h("div", { class: "sx-crumbs" });
      this.content = h("main", { class: "sx-content", id: "sx-main", tabindex: "-1" });
      this.bellWrap = h("div", { class: "sx-rel" });
      this.profileWrap = h("div", { class: "sx-rel" });
      const search = h(
        "form",
        { class: "sx-search sx-hide-mobile", role: "search", on: { submit: (e) => {
          e.preventDefault();
          const v = q.value.trim();
          this.go(path("payments") + (v ? "?search=" + encodeURIComponent(v) : ""));
        } } },
        icon("search")
      );
      const q = h("input", { type: "search", placeholder: "Search payments\u2026", "aria-label": "Search payments" });
      search.appendChild(q);
      this.themeBtn = iconButton(this.themeIcon(), "Toggle theme", () => this.toggleTheme());
      const entities = (s2.companies || []).length;
      const envPill = h(
        "span",
        { class: "sx-pill sx-hide-mobile" },
        h("span", { class: ["sx-pill-dot", s2.financial_writes_enabled ? "success" : "info"] }),
        s2.financial_writes_enabled ? "Posting Active" : "Review Mode",
        entities ? ` \xB7 ${entities} ${entities === 1 ? "Entity" : "Entities"}` : ""
      );
      const topbar = h(
        "header",
        { class: "sx-topbar" },
        h("div", { class: "sx-only-mobile" }, iconButton("menu", "Open navigation", () => this.setNav(true))),
        this.crumbsEl,
        h("div", { class: "sx-topbar-spacer" }),
        envPill,
        s2.payment_access ? search : null,
        this.themeBtn,
        this.bellWrap,
        this.profileWrap
      );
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
      try {
        env.storage && env.storage.setItem("saarthierp.nav", this.collapsed ? "collapsed" : "open");
      } catch (e) {
      }
      const cls = this.shell.getAttribute("class").replace(/\s*collapsed/g, "");
      this.shell.setAttribute("class", this.collapsed ? cls + " collapsed" : cls);
    }
    renderNav(activeId) {
      const s2 = this.session;
      const groups = {};
      for (const item of s2.nav)
        (groups[item.section] = groups[item.section] || []).push(item);
      mount(
        this.sidebar,
        this.brandHeader(true, "Payment Platform"),
        Object.entries(groups).map(([sec, items]) => [
          h("div", { class: "sx-nav-section" }, SECTIONS[sec] || sec),
          items.map((it) => h(
            "a",
            { href: path(it.id), "data-link": "1", class: ["sx-nav-item", it.id === activeId ? "active" : null], "aria-current": it.id === activeId ? "page" : null, title: it.label },
            icon(NAV_ICON[it.id] || "info"),
            h("span", { class: "sx-nav-label" }, it.label)
          ))
        ]),
        h(
          "div",
          { class: "sx-sidebar-foot" },
          h("button", { type: "button", class: "sx-nav-item sx-hide-mobile", on: { click: () => this.toggleCollapse() }, "aria-label": "Collapse navigation" }, icon("collapse"), h("span", { class: "sx-nav-label" }, "Collapse")),
          h(
            "div",
            { class: "sx-env" },
            h(
              "div",
              { class: "sx-env-status" },
              h("span", { class: ["sx-pill-dot", s2.financial_writes_enabled ? "success" : "info"] }),
              s2.financial_writes_enabled ? "Accounts posting: on" : "Accounts posting: off"
            ),
            "Platform v" + s2.version
          )
        )
      );
    }
    renderBell() {
      const unread = this.session.unread_notifications || 0;
      const btn = iconButton("bell", unread ? `Notifications, ${unread} unread` : "Notifications", () => this.openBell(), unread ? h("span", { class: "sx-dot" }, unread > 9 ? "9+" : String(unread)) : null);
      mount(this.bellWrap, btn);
    }
    async openBell() {
      const loading = h("div", { style: "padding:10px" }, h("div", { class: "sx-skel" }));
      const menu = dropdown(this.bellWrap, [loading], h("div", { style: "display:flex;justify-content:space-between;align-items:center" }, h("strong", {}, "Notifications"), h("a", { href: path("notifications"), "data-link": "1", style: "font-size:12px" }, "View all")));
      if (!menu)
        return;
      menu.el.style.width = "360px";
      const res = await apiGet(APP_API + "get_notifications", { limit: 8 });
      if (this.handleAuth(res))
        return;
      const list = h("ul", { class: "sx-list-plain", style: "max-height:380px;overflow-y:auto;padding:0 6px" });
      if (!res.ok)
        mount(list, h("li", {}, (res.error || {}).what || "Could not load notifications."));
      else if (!res.items.length)
        mount(list, h("li", { class: "sx-muted" }, "You're all caught up."));
      else
        mount(list, res.items.map((n) => notificationRow(this, n, res.people)));
      if (loading.parentNode)
        loading.parentNode.replaceChild(list, loading);
    }
    async refreshUnread() {
      const res = await apiGet(APP_API + "get_notifications", { limit: 1, unread_only: 1 });
      if (res && res.ok) {
        this.session.unread_notifications = res.unread;
        this.renderBell();
      }
    }
    renderProfile() {
      const s2 = this.session;
      const btn = h(
        "button",
        { type: "button", class: "sx-profile-btn", "aria-label": "Account menu", "aria-haspopup": "menu", on: { click: () => this.openProfile() } },
        avatar({ name: s2.user, full_name: s2.full_name, image: s2.user_image }),
        h("span", { class: "sx-hide-mobile", style: "font-weight:550" }, (s2.full_name || s2.user).split(" ")[0]),
        icon("chevronDown")
      );
      mount(this.profileWrap, btn);
    }
    openProfile() {
      const s2 = this.session;
      dropdown(this.profileWrap, [
        { label: "Profile and preferences", icon: "user", onClick: () => this.go(path("profile")) },
        { label: "Notifications", icon: "bell", onClick: () => this.go(path("notifications")) },
        { label: "Sign out", icon: "logout", onClick: () => this.logout() },
        { label: "SaarthiERP Desk", icon: "external", href: "/desk" }
      ], h(
        "div",
        {},
        h("strong", {}, s2.full_name),
        h("div", { class: "sx-muted", style: "font-size:12px" }, s2.user),
        h("div", { class: "sx-muted", style: "font-size:12px;margin-top:6px" }, (s2.companies || []).join(", ") || "No company assigned"),
        h("div", { style: "margin-top:6px;display:flex;gap:4px;flex-wrap:wrap" }, s2.roles.map((r) => h("span", { class: "sx-badge plain" }, r.replace("SaarthiERP ", "").replace("Payment ", ""))))
      ));
    }
    crumbs(items) {
      const out = [];
      items.forEach((it, i) => {
        if (i)
          out.push(icon("chevron"));
        if (Array.isArray(it))
          out.push(h("a", { href: it[1], "data-link": "1" }, it[0]));
        else
          out.push(i === items.length - 1 ? h("strong", {}, it) : h("span", {}, it));
      });
      mount(this.crumbsEl, out);
      env.document.title = (typeof items[items.length - 1] === "string" ? items[items.length - 1] : "SaarthiERP") + " \xB7 SaarthiERP Payments";
    }
    intercept(e) {
      const a = e.target && e.target.closest ? e.target.closest("a[data-link]") : null;
      if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)
        return;
      const href = a.getAttribute("href");
      if (!href || !href.startsWith(BASE))
        return;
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
      if (!navId)
        return true;
      return this.session.nav.some((n) => n.id === navId);
    }
    async route() {
      const { name, param } = parseRoute(env.window.location.pathname);
      this.setNav(false);
      let target = name;
      if (name === "overview" && !this.allowed("overview"))
        target = this.session.nav.length ? this.session.nav[0].id : "notfound";
      if (target !== name)
        return this.go(path(target));
      this.renderNav(ROUTE_NAV[name] || (name === "notifications" ? null : name));
      const root = h("div", {});
      mount(this.content, root);
      if (this.content.focus && this.routed)
        this.content.focus();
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
        profile: () => profilePage(this, root)
      };
      try {
        await (pages[name] || (() => notFoundPage(this, root)))();
      } catch (err) {
        mount(root, emptyState("This page could not be displayed", "Reload the page. If it happens again, report it to your administrator.", button("Reload", { icon: "refresh", onClick: () => env.window.location.reload() }), "alert"));
        if (env.window.console)
          env.window.console.error(err);
      }
    }
  };
  function boot() {
    setEnv({ document: window.document, window, fetch: window.fetch.bind(window), storage: (() => {
      try {
        return window.localStorage;
      } catch (e) {
        return null;
      }
    })() });
    const root = document.getElementById("sx-root");
    const app = new App(root, readBoot(document));
    app.start();
    return app;
  }

  // ../saarthierp_payment_management/saarthierp_payment_management/public/js/saarthierp_app.bundle.js
  boot();
})();
//# sourceMappingURL=saarthierp_app.bundle.LZI6Q2R6.js.map
