/* Unitpool-Umgebung – Oberfläche ohne Build-Schritt, aufgeteilt nach Bereichen (siehe index.html für die Reihenfolge).
   core.js: Grundlagen, die alle Bereiche nutzen.
   Chat-Nachrichten sind ebenfalls fremder Inhalt und werden nur als Text eingesetzt.
   Daten aus Mails sind fremder Inhalt: immer als Text einsetzen (textContent), nie als HTML.
   Mail-Vorschauen laufen in einem iframe mit sandbox (keine Skripte). */
"use strict";

const root = document.getElementById("root");
let ME = null;
let refreshTimer = null;

// Design: System (folgt Windows), Hell oder Dunkel. Nur eine Vorliebe dieses Browsers.
const THEMES = { system: ["Design: wie Windows", "monitor"], light: ["Design: Hell", "sun"], dark: ["Design: Dunkel", "moon"] };
function getTheme() { try { return localStorage.getItem("unitpool-theme") || "system"; } catch (e) { return "system"; } }
function applyTheme(t) {
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
}
applyTheme(getTheme());
function setTheme(t) {
  try { localStorage.setItem("unitpool-theme", t); } catch (e) { /* ohne Speicher gilt es nur bis zum Neuladen */ }
  applyTheme(t);
}
function themeButton() {
  const order = ["system", "light", "dark"];
  const cur = getTheme();
  const next = order[(order.indexOf(cur) + 1) % order.length];
  return iconBtn(THEMES[cur][1], THEMES[cur][0] + " (wechseln zu " + THEMES[next][0].replace("Design: ", "") + ")", () => {
    setTheme(next); render(true);
  }, "tip-left tip-down");
}

// ------------------------------------------------------------ Grundlagen
async function api(method, path, body) {
  const opt = { method, headers: { "X-Requested-With": "unitpool" }, credentials: "same-origin" };
  if (body !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  let data = {};
  try { data = await r.json(); } catch (e) { /* leer */ }
  if (r.status === 401 && path !== "/api/login") { ME = null; render(); throw new Error(data.error || "Bitte anmelden."); }
  if (!r.ok) throw new Error(data.error || ("Fehler " + r.status));
  return data;
}

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const ICONS = {
  panel: "M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM9 4v16",
  chevd: "m6 9 6 6 6-6",
  chevud: "m7 15 5 5 5-5M7 9l5-5 5 5",
  flag: "M5 21V4M5 4h11l-2 4 2 4H5",
  reply: "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 6 6v5",
  briefcase: "M4 7h16v12H4zM9 7V5h6v2M4 12h16",
  receipt: "M6 2h12v20l-3-2-3 2-3-2-3 2zM9 7h6M9 11h6M9 15h4",
  megaphone: "M3 11v2a1 1 0 0 0 1 1h2l5 4V6L6 10H4a1 1 0 0 0-1 1zM15 9a3 3 0 0 1 0 6M18 6a7 7 0 0 1 0 12",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0",
  server: "M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01",
  sliders: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M16 4v4M10 10v4M18 16v4",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-4.3-4.3",
  home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z",
  repeat: "M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3",
  inbox: "M22 12h-6l-2 3h-4l-2-3H2M5.5 5h13l3.5 7v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z",
  play: "M6 4l14 8-14 8z",
  pause: "M7 4h3v16H7zM14 4h3v16h-3z",
  file: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M8 13h8M8 17h5",
  users: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
  book: "M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5zM4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
  stop: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9 9h6v6H9z",
  plus: "M12 5v14M5 12h14",
  spark: "M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  send: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",
  grid: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  chat: "M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.9A8 8 0 1 1 21 12z",
  mail: "M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM3 7l9 6 9-6",
  calendar: "M5 5h14a1 1 0 0 1 1 1v14H4V6a1 1 0 0 1 1-1zM4 10h16M8 3v4M16 3v4",
  database: "M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
  lock: "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4",
  clip: "M21 11.5l-8.6 8.6a5 5 0 0 1-7.1-7.1l8.6-8.6a3.3 3.3 0 0 1 4.7 4.7l-8.6 8.6a1.7 1.7 0 0 1-2.4-2.4l8-8",
  download: "M12 4v11M7 10l5 5 5-5M5 20h14",
  check: "M20 6 9 17l-5-5",
  x: "M18 6 6 18M6 6l12 12",
  chevl: "M15 18l-6-6 6-6",
  chevr: "M9 18l6-6-6-6",
  bell: "M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  monitor: "M3 4h18v12H3zM8 20h8M12 16v4",
  logout: "M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l5-5-5-5M15 12H3",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16v-4.5M12 8h.01",
};
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.8"); svg.setAttribute("stroke-linecap", "round"); svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(ns, "path"); p.setAttribute("d", ICONS[name] || ""); svg.append(p);
  return svg;
}

function toast(msg, bad) {
  const t = h("div", { class: "toast" + (bad ? " bad" : ""), role: "status" }, msg);
  document.body.append(t);
  setTimeout(() => t.remove(), bad ? 6000 : 3200);
}

async function act(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); return r; }
  catch (e) { toast(e.message, true); throw e; }
}

const pad = (n) => String(n).padStart(2, "0");
function fmtDate(ts) { if (!ts) return "–"; const d = new Date(ts * 1000); return pad(d.getDate()) + "." + pad(d.getMonth() + 1) + "." + d.getFullYear(); }
function fmtTime(ts) { const d = new Date(ts * 1000); return pad(d.getHours()) + ":" + pad(d.getMinutes()); }
function fmtDT(ts) { return ts ? fmtDate(ts) + ", " + fmtTime(ts) + " Uhr" : "–"; }
function fmtRel(ts) {
  if (!ts) return "–";
  const s = ts - Date.now() / 1000, a = Math.abs(s);
  const f = a < 60 ? "gleich" : a < 3600 ? Math.round(a / 60) + " Min." : a < 86400 ? Math.round(a / 3600) + " Std." : Math.round(a / 86400) + " Tagen";
  if (a < 60) return s > 0 ? "gleich" : "gerade eben";
  return s > 0 ? "in " + f : "vor " + f;
}
const ROLE = { dev: "Entwickler", admin: "Admin", staff: "Mitarbeiter", viewer: "Leser", gast: "Gast" };
// Rechte kommen vom Server (Verwaltung → Rechte). can() übersetzt die alten Stufen in das Recht des aktuellen Bereichs.
const perm = (p) => !!(ME && ME.user && (ME.user.role === "dev" || (ME.perms || []).includes(p)));
let CUR_APP = "hub";
const AREA_WRITE = { mail: "mail.bearbeiten", cal: "kalender.bearbeiten", db: "datenbank.bearbeiten", chat: "chat.kanaele", hub: "kalender.bearbeiten", admin: "einstellungen" };
const AREA_ADMIN = { db: "datenbank.loeschen", admin: "team", mail: "einstellungen", cal: "kalender.bearbeiten" };
const can = (role) => {
  if (!ME || !ME.user) return false;
  if (role === "viewer") return true;
  if (role === "dev") return ME.user.role === "dev";
  if (role === "staff") return perm(AREA_WRITE[CUR_APP] || "mail.bearbeiten");
  if (role === "admin") return CUR_APP === "chat" ? ["admin", "dev"].includes(ME.user.role) : perm(AREA_ADMIN[CUR_APP] || "einstellungen");
  return false;
};

const RUN_STATUS = { running: ["läuft", "acc pulse"], done: ["fertig", "ok"], error: ["Fehler", "bad"], stopped: ["gestoppt", "warn"] };
const OUT_STATUS = { pending: ["wartet", "warn"], sent: ["gesendet", "ok"], draft: ["Entwurf abgelegt", "acc"], discarded: ["verworfen", ""], error: ["Fehler", "bad"], approved: ["freigegeben", "acc"], claude: ["wartet auf Claude", "acc"] };
function badge(map, key) { const [t, c] = map[key] || [key, ""]; return h("span", { class: "badge " + c }, h("span", { class: "dot" }), t); }
function routineBadge(r) {
  if (r.running) return h("span", { class: "badge acc pulse" }, h("span", { class: "dot" }), "läuft gerade");
  if (r.status === "proposed") return h("span", { class: "badge warn" }, "nicht freigegeben");
  if (r.status === "paused") return h("span", { class: "badge" }, "pausiert");
  return h("span", { class: "badge ok" }, h("span", { class: "dot" }), "aktiv");
}
function modeBadge(mode) {
  const m = { review: ["Freigabe", ""], draft: ["Entwurf", "acc"], auto: ["autonom", "warn"] }[mode] || [mode, ""];
  return h("span", { class: "badge " + m[1] }, m[0]);
}

function mailPreview(mail) {
  const frame = h("iframe", { sandbox: "", title: "Vorschau der Mail", loading: "lazy" });
  frame.srcdoc = mail.html || "";
  return h("div", { class: "mail" },
    h("div", { class: "mail-head" },
      mail.to_label || mail.to ? h("div", {}, h("b", {}, "An"), h("span", {}, mail.to_label || (mail.to || []).map((t) => t[1]).join(", "))) : null,
      h("div", {}, h("b", {}, "Betreff"), h("span", {}, mail.subject || ""))),
    frame);
}

function field(label, input, hint) {
  const err = h("span", { class: "ferr", role: "alert" });
  const wrap = h("label", { class: "f" }, h("span", {}, label, hint ? tip(hint) : null), input, err);
  if (input && input.required && input.matches && input.matches("input, textarea")) {
    input.addEventListener("blur", () => { if (!input.value.trim()) { wrap.classList.add("invalid"); err.textContent = label.replace(/ \(.*\)$/, "") + " fehlt."; } });
    input.addEventListener("input", () => { wrap.classList.remove("invalid"); err.textContent = ""; });
  }
  return wrap;
}
function emptyState(title, text, action) { return h("div", { class: "empty" }, h("b", {}, title), h("div", {}, text), action ? h("div", { style: { marginTop: "12px" } }, action) : null); }
// sub: Text bleibt sichtbar (z. B. Zahlen), tip("…") steckt eine Erklärung in den Info-Knopf neben dem Titel.
function pageHead(title, sub, ...actions) {
  const isTip = sub instanceof Node;
  return h("div", { class: "head" }, h("div", {}, h("h1", {}, title, isTip ? sub : null), sub && !isTip ? h("p", {}, sub) : null), h("div", { class: "row" }, actions));
}

// Erklärungen liegen hinter einem kleinen Info-Knopf (Kreis mit i): Klick zeigt den Text, Klick daneben oder Esc schließt.
// Das Fenster liegt in der obersten Ebene (Popover), damit es auch über offenen Dialogen erscheint.
let TIP_OPEN = null;
function closeTip() {
  if (!TIP_OPEN) return;
  const { btn, pop } = TIP_OPEN;
  TIP_OPEN = null;
  btn.setAttribute("aria-expanded", "false"); btn.removeAttribute("aria-describedby");
  try { pop.hidePopover(); } catch (e) { /* ohne Popover-Unterstützung */ }
  pop.remove();
}
function tip(...content) {
  const b = h("button", { type: "button", class: "tip", "aria-label": "Erklärung anzeigen", "aria-expanded": "false" }, icon("info"));
  b.addEventListener("click", (e) => {
    e.preventDefault(); e.stopPropagation();
    const same = TIP_OPEN && TIP_OPEN.btn === b;
    closeTip();
    if (same) return;
    const pop = h("div", { class: "tip-pop", id: "tip-pop", role: "tooltip", popover: "manual" }, ...content);
    (b.closest("dialog[open]") || document.body).append(pop);
    try { pop.showPopover(); } catch (err) { /* älterer Browser: liegt trotzdem fest positioniert oben */ }
    const r = b.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = window.innerHeight;
    const left = Math.max(16, Math.min(r.left + r.width / 2 - pop.offsetWidth / 2, vw - 16 - pop.offsetWidth));
    let top = r.bottom + 6;
    if (top + pop.offsetHeight > vh - 8 && r.top - 6 - pop.offsetHeight > 8) top = r.top - 6 - pop.offsetHeight;
    pop.style.left = left + "px"; pop.style.top = top + "px";
    b.setAttribute("aria-expanded", "true"); b.setAttribute("aria-describedby", "tip-pop");
    TIP_OPEN = { btn: b, pop };
  });
  return b;
}
document.addEventListener("click", (e) => { if (TIP_OPEN && !TIP_OPEN.pop.contains(e.target)) closeTip(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && TIP_OPEN) { const b = TIP_OPEN.btn; e.stopPropagation(); e.preventDefault(); closeTip(); b.focus(); }
}, true);
window.addEventListener("scroll", () => closeTip(), true);
window.addEventListener("resize", () => closeTip());
window.addEventListener("hashchange", () => closeTip());
