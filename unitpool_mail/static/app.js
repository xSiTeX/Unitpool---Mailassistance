/* Unitpool-Umgebung (Start, Chat, Mail-Assistant, Verwaltung) – Oberfläche ohne Build-Schritt.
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
function themeButton() {
  const order = ["system", "light", "dark"];
  const cur = getTheme();
  const next = order[(order.indexOf(cur) + 1) % order.length];
  return iconBtn(THEMES[cur][1], THEMES[cur][0] + " (wechseln zu " + THEMES[next][0].replace("Design: ", "") + ")", () => {
    try { localStorage.setItem("unitpool-theme", next); } catch (e) { /* ohne Speicher gilt es nur bis zum Neuladen */ }
    applyTheme(next); render(true);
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
  x: "M18 6 6 18M6 6l12 12",
  chevl: "M15 18l-6-6 6-6",
  chevr: "M9 18l6-6-6-6",
  bell: "M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z",
  monitor: "M3 4h18v12H3zM8 20h8M12 16v4",
  logout: "M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l5-5-5-5M15 12H3",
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
const OUT_STATUS = { pending: ["wartet", "warn"], sent: ["gesendet", "ok"], draft: ["Entwurf abgelegt", "acc"], discarded: ["verworfen", ""], error: ["Fehler", "bad"], approved: ["freigegeben", "acc"] };
function badge(map, key) { const [t, c] = map[key] || [key, ""]; return h("span", { class: "badge " + c }, h("span", { class: "dot" }), t); }
function routineBadge(r) {
  if (r.running) return h("span", { class: "badge acc pulse" }, h("span", { class: "dot" }), "läuft gerade");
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
  const wrap = h("label", { class: "f" }, h("span", {}, label), input, hint ? h("small", {}, hint) : null, err);
  if (input && input.required && input.matches && input.matches("input, textarea")) {
    input.addEventListener("blur", () => { if (!input.value.trim()) { wrap.classList.add("invalid"); err.textContent = label.replace(/ \(.*\)$/, "") + " fehlt."; } });
    input.addEventListener("input", () => { wrap.classList.remove("invalid"); err.textContent = ""; });
  }
  return wrap;
}
function emptyState(title, text, action) { return h("div", { class: "empty" }, h("b", {}, title), h("div", {}, text), action ? h("div", { style: { marginTop: "12px" } }, action) : null); }
function pageHead(title, sub, ...actions) { return h("div", { class: "head" }, h("div", {}, h("h1", {}, title), sub ? h("p", {}, sub) : null), h("div", { class: "row" }, actions)); }

// ------------------------------------------------------------ Anmeldung
function authPage(kind) {
  const err = h("div", { class: "err", role: "alert" });
  const inputs = {};
  const inp = (name, type, label, attrs) => { inputs[name] = h("input", Object.assign({ type, name, id: "f-" + name, required: true }, attrs || {})); return field(label, inputs[name]); };
  const brand = h("img", { src: "/static/logo.png", alt: "Unitpool", class: "logo", width: 152, height: 32 });
  let title, sub, body, btn, path, switcher;
  if (kind === "setup") {
    title = "Einrichtung"; sub = "Lege das erste Admin-Konto an. Den Einrichtungs-Code zeigt das Server-Fenster beim Start.";
    body = [inp("token", "text", "Einrichtungs-Code", { autocomplete: "off" }), inp("name", "text", "Dein Name", { autocomplete: "name" }),
      inp("email", "email", "E-Mail-Adresse (= Postfach)", { autocomplete: "email" }), inp("password", "password", "Passwort (mind. 10 Zeichen)", { autocomplete: "new-password", minlength: 10 })];
    btn = "Admin-Konto anlegen"; path = "/api/setup";
  } else if (kind === "redeem") {
    title = "Zugangscode einlösen"; sub = "Den Code hast du vom Admin bekommen. Er gilt einmal und 7 Tage.";
    body = [inp("code", "text", "Zugangscode", { placeholder: "UP-XXXX-XXXX-XXXX", autocomplete: "off" }), inp("name", "text", "Dein Name", { autocomplete: "name" }),
      inp("email", "email", "Deine E-Mail-Adresse", { autocomplete: "email" }), inp("password", "password", "Passwort festlegen (mind. 10 Zeichen)", { autocomplete: "new-password", minlength: 10 })];
    btn = "Konto anlegen"; path = "/api/redeem";
    switcher = h("div", { class: "switch" }, "Schon ein Konto? ", h("a", { href: "#/" }, "Anmelden"));
  } else if (kind === "admin") {
    title = "Anmelden mit Passwort"; sub = "Für Konten mit E-Mail und Passwort (zum Beispiel das Admin-Konto aus der Einrichtung).";
    body = [inp("email", "email", "E-Mail-Adresse", { autocomplete: "username" }), inp("password", "password", "Passwort", { autocomplete: "current-password" })];
    btn = "Anmelden"; path = "/api/login";
    switcher = h("div", { class: "switch" }, h("a", { href: "#/" }, "Mit Unitpool-Zugangs-ID anmelden"));
  } else {
    title = "Anmelden"; sub = "Gib deine persönliche Unitpool-Zugangs-ID ein. Du bekommst sie von deinem Admin.";
    const idInput = h("input", { type: "password", name: "access_id", id: "f-access_id", required: true, autocomplete: "current-password",
      placeholder: "UP-XXXX-XXXX-XXXX-XXXX", spellcheck: "false", autocapitalize: "characters", class: "mono access-input", "aria-describedby": "id-hint" });
    idInput.addEventListener("input", () => {   // beim Tippen in Blöcke gliedern
      let c = idInput.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
      if (c.startsWith("UP")) c = c.slice(2);
      c = c.slice(0, 16);
      idInput.value = c ? "UP-" + c.match(/.{1,4}/g).join("-") : "";
    });
    const show = h("button", { type: "button", class: "btn sm ghost", "aria-label": "Zugangs-ID anzeigen", onclick: () => {
      const vis = idInput.type === "text"; idInput.type = vis ? "password" : "text"; show.textContent = vis ? "Anzeigen" : "Verbergen"; } }, "Anzeigen");
    inputs.access_id = idInput;
    body = [h("label", { class: "f" }, h("span", {}, "Unitpool-Zugangs-ID"), h("div", { class: "row", style: { flexWrap: "nowrap" } }, idInput, show),
      h("small", { id: "id-hint" }, "Die ID ist dein persönlicher Zugang. Gib sie nicht weiter, sie gilt wie ein Passwort."))];
    btn = "Anmelden"; path = "/api/login/id";
    switcher = h("div", { class: "switch" }, h("a", { href: "#/admin" }, "Mit E-Mail und Passwort anmelden"));
  }
  const submit = h("button", { class: "btn primary", type: "submit" }, btn);
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; submit.disabled = true;
      const data = {}; for (const [k, el] of Object.entries(inputs)) data[k] = el.value;
      try { await api("POST", path, data); location.hash = "#/"; await boot(); }
      catch (ex) { err.textContent = ex.message; submit.disabled = false; }
    },
  }, body, err, submit);
  return h("div", { class: "auth" }, h("div", { class: "card" }, brand, h("h1", {}, title), h("p", { class: "muted" }, sub), h("div", { style: { height: "14px" } }), form, switcher));
}

// ------------------------------------------------------------ Rahmen: Umgebung mit Tabs
const APPS = [
  { id: "hub", short: "Start", label: "Start", icon: "grid", href: "#/", role: "viewer", desc: "Überblick über alles" },
  { id: "mail", perm: "mail", short: "Mail", label: "Mail-Assistant", icon: "mail", href: "#/mail", role: "viewer", desc: "Routinen, Erinnerungen und Freigaben" },
  { id: "chat", perm: "chat", short: "Chat", label: "Chat", icon: "chat", href: "#/chat", role: "viewer", desc: "Kanäle, Gruppen, Dateien und Claude" },
  { id: "db", perm: "datenbank", short: "Daten", label: "Datenbank", icon: "database", href: "#/datenbank", role: "viewer", desc: "Kandidaten, Kunden und Aufträge" },
  { id: "cal", perm: "kalender", short: "Kalender", label: "Kalender", icon: "calendar", href: "#/kalender", role: "viewer", desc: "Termine für dich und das Team" },
  { id: "admin", short: "Mehr", label: "Verwaltung", icon: "gear", href: "#/einstellungen", role: "viewer", desc: "Team, Zugänge, Protokoll, Einstellungen" },
];
const SUBNAV = {
  mail: [["#/mail", "Übersicht", "viewer"], ["#/mail/routinen", "Routinen", "viewer"], ["#/mail/freigaben", "Freigaben", "viewer"],
    ["#/mail/laeufe", "Läufe", "viewer"], ["#/mail/vorlagen", "Vorlagen", "viewer"], ["#/mail/kontakte", "Kontakte", "viewer"]],
  db: [["#/datenbank", "Übersicht", "viewer"], ["#/datenbank/kandidaten", "Kandidaten", "viewer"], ["#/datenbank/auftraege", "Aufträge", "viewer"],
    ["#/datenbank/kunden", "Kunden", "viewer"]],
  admin: [["#/team", "Team und Zugänge", "team"], ["#/rechte", "Rechte", "rechte"], ["#/protokoll", "Protokoll", "protokoll"], ["#/einstellungen", "Einstellungen", "viewer"]],
};
const countBadge = (n, label) => n ? h("span", { class: "count", "aria-label": n + " " + label }, n > 99 ? "99+" : n) : null;
function appCount(id) { return id === "chat" ? countBadge(ME.unread, "ungelesen") : id === "mail" ? countBadge(ME.pending, "offen") : null; }

function iconBtn(name, label, onclick, cls) {
  return h("button", { type: "button", class: "btn ghost icon-btn " + (cls || ""), "aria-label": label, "data-tip": label, onclick }, icon(name));
}

// Seitenpanel (slide) für kurze Aufgaben, kleiner Dialog für Bestätigungen. Esc und Klick daneben schließen,
// danach geht der Fokus zurück auf den auslösenden Knopf.
function openDialog(title, body, actions, opts) {
  opts = opts || {};
  const trigger = document.activeElement;
  const dlg = h("dialog", { class: "dlg " + (opts.cls || "slide"), "aria-label": title },
    h("div", { class: "dlg-h" }, h("h2", {}, title), iconBtn("x", "Schließen", () => dlg.close(), "sm tip-left tip-down")),
    h("div", { class: "dlg-b" }, body), actions ? h("div", { class: "dlg-f" }, actions) : null);
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener("close", () => { dlg.remove(); if (trigger && trigger.isConnected) trigger.focus(); });
  document.body.append(dlg);
  dlg.showModal();
  return dlg;
}

// Bestätigung mit genanntem Objekt und eindeutigem Verb. "Abbrechen" hat den Fokus.
function confirmDanger(title, body, verb, safe) {
  return new Promise((resolve) => {
    let ok = false;
    const cancel = h("button", { type: "button", class: "btn", onclick: () => dlg.close() }, "Abbrechen");
    const go = h("button", { type: "button", class: "btn " + (safe ? "primary" : "danger-solid"), onclick: () => { ok = true; dlg.close(); } }, verb);
    const dlg = openDialog(title, h("p", {}, body), [cancel, go], { cls: "confirm" });
    dlg.addEventListener("close", () => resolve(ok));
    cancel.focus();
  });
}

function shell(content, active, app) {
  const tabs = h("nav", { class: "tabsbar", "aria-label": "Bereiche" }, APPS.filter((a) => !a.perm || perm(a.perm)).map((a) =>
    h("a", { href: a.href, class: "tab" + (a.id === app ? " on" : ""), "data-app": a.id, "aria-current": a.id === app ? "page" : null },
      icon(a.icon), h("span", { class: "lbl" }, a.label), h("span", { class: "lbl-s", "aria-hidden": "true" }, a.short), appCount(a.id))));
  const notices = app === "mail" ? [
    ME.test_mode ? h("span", { class: "notice", "data-tip": "Alle Mails gehen an die Testadresse, nicht an Kunden", tabindex: "0" }, h("span", { class: "dot" }), "Testmodus") : null,
    ME.provider === "demo" ? h("span", { class: "notice tip-left", "data-tip": "Postfach und Versand sind simuliert", tabindex: "0" }, "Demo-Daten") : null] : [];
  const sub = SUBNAV[app] ? h("nav", { class: "subbar", "aria-label": "Unterbereiche" }, SUBNAV[app].filter((n) => n[2] === "viewer" || perm(n[2])).map(([href, label]) =>
    h("a", { href, class: active === href ? "on" : null, "aria-current": active === href ? "page" : null }, label,
      href === "#/mail/freigaben" ? countBadge(ME.pending, "offen") : null)), notices.filter(Boolean).length ? h("div", { class: "notices" }, notices) : null) : null;
  const kill = ME.kill_switch
    ? (perm("notaus") ? h("button", { class: "btn sm", onclick: () => toggleKill(false) }, "Not-Aus lösen") : null)
    : (perm("notaus") ? h("button", { class: "btn sm danger tip-down tip-left", onclick: () => toggleKill(true), "aria-label": "Not-Aus: alle Routinen und jeden Mail-Versand anhalten", "data-tip": "Alle Routinen und Mails sofort anhalten" }, icon("stop"), h("span", { class: "lbl" }, "Not-Aus")) : null);
  const top = h("header", { class: "topbar" },
    h("a", { href: "#/", class: "brand", "aria-label": "Zur Startseite" }, h("img", { src: "/static/logo.png", alt: "Unitpool", class: "logo", width: 124, height: 26 }), h("span", { class: "brand-env" }, "Umgebung")),
    tabs,
    h("div", { class: "top-r" }, bellButton(), themeButton(), kill,
      h("div", { class: "me" }, h("b", { title: ROLE[ME.user.role] }, ME.user.name),
        h("a", { href: "#", onclick: (e) => { e.preventDefault(); logout(); } }, "Abmelden")),
      iconBtn("logout", "Abmelden (" + ME.user.name + ")", logout, "only-narrow tip-left tip-down")));
  const banners = [];
  if (ME.kill_switch) banners.push(h("div", { class: "banner bad", role: "alert" }, icon("stop"), "Not-Aus ist aktiv: Keine Routine läuft, keine Mail wird verschickt."));
  return h("div", { class: "env" + (app === "chat" ? " is-chat" : "") }, top, sub, banners, h("main", { class: "main" }, h("div", { class: "page" + (app === "cal" || app === "db" ? " wide" : "") }, content)));
}

// ------------------------------------------------------------ Benachrichtigungen (Glocke)
let notifLast = 0, notifTimer = null;
function bellButton() {
  const n = ME.notifications || 0;
  const b = iconBtn("bell", n ? n + " neue Benachrichtigungen" : "Benachrichtigungen", openNotifications, "tip-left tip-down bell");
  b.append(h("span", { class: "count bell-count", hidden: !n }, n > 99 ? "99+" : n));
  return b;
}
function setBellCount(n) {
  ME.notifications = n;
  document.querySelectorAll(".bell-count").forEach((c) => { c.textContent = n > 99 ? "99+" : n; c.hidden = !n; });
}
async function openNotifications() {
  const d = await api("GET", "/api/notifications");
  const items = d.items.length ? h("ul", { class: "list notif-list" }, d.items.map((n) => h("li", { class: n.read_at ? "" : "unread" },
    h("span", { class: "ev-dot " + (n.kind === "erinnerung" ? "k-kunde" : n.kind === "claude" ? "k-intern" : ""), "aria-hidden": "true" }),
    h("div", { class: "grow" }, n.link ? h("a", { href: n.link, class: "title", onclick: () => dlg.close() }, n.title) : h("b", { class: "title" }, n.title),
      n.body ? h("div", { class: "sub", style: { whiteSpace: "normal" } }, n.body) : null),
    h("span", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(n.created)))))
    : h("div", { class: "empty" }, h("b", {}, "Keine Benachrichtigungen"), h("div", {}, "Erinnerungen an Termine und Calls erscheinen hier."));
  const perm = "Notification" in window ? Notification.permission : "denied";
  const desk = perm === "default" ? h("button", { type: "button", class: "btn", onclick: async () => {
    const r = await Notification.requestPermission(); toast(r === "granted" ? "Desktop-Hinweise sind an" : "Desktop-Hinweise bleiben aus"); dlg.close(); } }, icon("bell"), "Desktop-Hinweise einschalten") : null;
  const dlg = openDialog("Benachrichtigungen", [h("p", { class: "small muted" }, "Erinnerungen kommen standardmäßig 15 Minuten vor einem Termin, auch als Nachricht von Claude."), items],
    desk ? [desk] : null);
  if (d.unread) { const r = await api("POST", "/api/notifications/read", {}); setBellCount(r.unread); }
}
async function pollNotifications(first) {
  if (!ME || !ME.user) return;
  try {
    const d = await api("GET", "/api/notifications?after=" + notifLast);
    const fresh = d.items.filter((n) => n.id > notifLast);
    if (!first) fresh.reverse().forEach((n) => {
      toast(n.title);
      if ("Notification" in window && Notification.permission === "granted") {
        try { const x = new Notification(n.title, { body: n.body || "", tag: "unitpool-" + n.id }); x.onclick = () => { window.focus(); if (n.link) location.hash = n.link; }; } catch (e) { /* egal */ }
      }
    });
    if (d.items.length) notifLast = Math.max(notifLast, ...d.items.map((n) => n.id));
    setBellCount(d.unread);
  } catch (e) { /* nächster Versuch */ }
}
function startNotifications() {
  clearInterval(notifTimer);
  pollNotifications(true);
  notifTimer = setInterval(() => { if (!document.hidden) pollNotifications(false); }, 30000);
}

// ------------------------------------------------------------ Datum
const WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const startOfWeek = (d) => addDays(startOfDay(d), -((d.getDay() + 6) % 7));
const dayKey = (d) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
const parseDay = (s) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ""); return m ? new Date(+m[1], +m[2] - 1, +m[3]) : startOfDay(new Date()); };
const sec = (d) => Math.floor(d.getTime() / 1000);
const wdName = (d) => WD[(d.getDay() + 6) % 7];
function fmtSize(n) { return n < 1024 ? n + " B" : n < 1048576 ? Math.round(n / 1024) + " KB" : (n / 1048576).toFixed(1).replace(".", ",") + " MB"; }
function evTime(e) { return e.all_day ? "ganztägig" : fmtTime(e.start) + "–" + fmtTime(e.end); }

// ------------------------------------------------------------ Start (Hub)
async function pageHub() {
  const d = await api("GET", "/api/hub");
  ME.unread = d.unread; ME.pending = d.mail.pending;
  const now = new Date();
  const hour = now.getHours();
  const hello = (hour < 11 ? "Guten Morgen" : hour < 18 ? "Hallo" : "Guten Abend") + ", " + ME.user.name.split(" ")[0];
  const days = ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"];
  const dateLine = days[now.getDay()] + ", " + now.getDate() + ". " + MONTHS[now.getMonth()] + " " + now.getFullYear();
  const today = dayKey(now);
  const todayCount = d.events.filter((e) => dayKey(new Date(e.start * 1000)) === today).length;
  const stat = (v, l, href, alert) => h("a", { class: "stat" + (alert && v ? " alert" : ""), href }, h("div", { class: "v" }, v), h("div", { class: "l" }, l));

  const events = d.events.length ? h("ul", { class: "list" }, d.events.map((e) => {
    const s = new Date(e.start * 1000);
    const isToday = dayKey(s) === today;
    return h("li", {},
      h("div", { class: "when" }, h("b", {}, isToday ? "Heute" : wdName(s) + " " + s.getDate() + "."), h("span", {}, e.all_day ? "ganztägig" : fmtTime(e.start))),
      h("span", { class: "ev-dot k-" + e.kind, "aria-hidden": "true" }),
      h("div", { class: "grow" }, h("a", { href: "#/kalender?d=" + dayKey(s), class: "title" }, e.title),
        h("div", { class: "sub" }, [e.location, e.people.map((p) => p.name.split(" ")[0]).join(", ")].filter(Boolean).join(", "))));
  }))
    : h("div", { class: "empty" }, h("b", {}, "Keine Termine"), h("div", {}, "Neue Termine für dich erscheinen hier."));

  const latest = d.latest.length ? h("ul", { class: "list" }, d.latest.map((m) => h("li", {},
    h("span", { class: "av" + (m.bot ? " ai" : ""), "aria-hidden": "true" }, m.bot ? icon("spark") : (m.author || "?").slice(0, 1).toUpperCase()),
    h("div", { class: "grow" }, h("a", { href: "#/chat/" + m.channel_id, class: "title" }, m.author || "?"),
      h("div", { class: "sub" }, m.body || "Datei abgelegt")),
    h("span", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(m.created)))))
    : h("div", { class: "empty" }, h("b", {}, "Noch keine Nachrichten"), h("div", {}, "Schreib die erste Nachricht in #allgemein."));

  scheduleRefresh(20000);
  return h("div", {},
    h("div", { class: "hub-head" },
      h("div", {}, h("h1", {}, hello), h("p", {}, dateLine)),
      h("div", { class: "row" }, perm("claude") && perm("chat") ? h("a", { class: "btn", href: "#/chat/claude" }, icon("spark"), "Claude fragen") : null,
        can("staff") ? h("a", { class: "btn primary", href: "#/kalender/termin/neu?d=" + today }, icon("plus"), "Termin anlegen") : null)),
    h("div", { class: "stats" },
      perm("mail") ? stat(d.mail.pending, "Warten auf Freigabe", "#/mail/freigaben") : null,
      perm("chat") ? stat(d.unread, "Ungelesen im Chat", "#/chat") : null,
      perm("kalender") ? stat(todayCount, "Deine Termine heute", "#/kalender") : null,
      perm("mail") ? stat(d.mail.active, "Aktive Mail-Routinen", "#/mail/routinen") : null),
    h("div", { class: "hub-grid" },
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Deine nächsten Termine"), h("a", { href: "#/kalender" }, "Kalender öffnen")),
        h("div", { class: "card flush" }, events)),
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Neu im Chat"), h("a", { href: "#/chat" }, "Chat öffnen")),
        h("div", { class: "card flush" }, latest))));
}

// ------------------------------------------------------------ Chat
let chatState = { id: null, last: 0, timer: null };
function stopChatPoll() { clearInterval(chatState.timer); chatState.timer = null; }
const IMG_TYPES = new Set(["image/png", "image/jpeg", "image/gif", "image/webp"]);

async function uploadFile(cid, file, caption) {
  if (file.size > 25 * 1024 * 1024) throw new Error(file.name + " ist größer als 25 MB.");
  const r = await fetch("/api/chat/" + cid + "/files", { method: "POST", credentials: "same-origin", body: file,
    headers: { "X-Requested-With": "unitpool", "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(file.name), "X-Caption": encodeURIComponent(caption || "") } });
  let d = {}; try { d = await r.json(); } catch (e) { /* leer */ }
  if (!r.ok) throw new Error(d.error || ("Fehler " + r.status));
  return d;
}

function fileChip(f) {
  const url = "/api/files/" + f.id;
  return h("div", { class: "file" },
    IMG_TYPES.has(f.type) ? h("a", { href: url, download: f.name, class: "file-img" }, h("img", { src: url + "?inline=1", alt: f.name, loading: "lazy" })) : null,
    h("a", { href: url, download: f.name, class: "file-chip", "aria-label": f.name + " herunterladen" }, icon("file"), h("span", { class: "clip" }, f.name), h("span", { class: "small muted" }, fmtSize(f.size || 0)), icon("download")));
}

function peoplePicker(people, selected, disabled) {
  const box = h("div", { class: "pick" }, people.map((p) => h("label", { class: "pick-i" },
    h("input", { type: "checkbox", value: p.id, checked: selected.has(p.id), disabled: !!disabled }), h("span", {}, p.name))));
  box.values = () => [...box.querySelectorAll("input:checked")].map((i) => Number(i.value));
  return box;
}

function newChannelDialog(isPrivate, people) {
  const name = h("input", { type: "text", placeholder: isPrivate ? "bewerber-team" : "kandidaten", maxlength: 40, required: true });
  const topic = h("input", { type: "text", placeholder: "Worum geht es hier?", maxlength: 200 });
  const pick = isPrivate ? peoplePicker(people, new Set()) : null;
  const err = h("div", { class: "err", role: "alert" });
  const ok = h("button", { class: "btn primary", onclick: async () => {
    err.textContent = "";
    try {
      const r = await api("POST", "/api/chat/channels", { name: name.value, topic: topic.value, private: isPrivate, members: pick ? pick.values() : [] });
      dlg.close(); toast(isPrivate ? "Gruppe angelegt" : "Kanal angelegt"); location.hash = "#/chat/" + r.id;
    } catch (e) { err.textContent = e.message; }
  } }, isPrivate ? "Gruppe anlegen" : "Kanal anlegen");
  const dlg = openDialog(isPrivate ? "Neue Gruppe" : "Neuer Kanal für alle", [
    h("p", { class: "small muted" }, isPrivate ? "Nur die Mitglieder sehen die Gruppe, ihre Nachrichten und Dateien. Du bist automatisch dabei." : "Alle im Team sehen den Kanal."),
    field("Name", name), field("Beschreibung (freiwillig)", topic), pick ? field("Mitglieder", pick) : null, err], [ok]);
  name.focus();
}

async function membersDialog(cid, people, onChange) {
  const m = await api("GET", "/api/chat/" + cid + "/members");
  const pick = peoplePicker([{ id: ME.user.id, name: ME.user.name + " (du)" }, ...people], new Set(m.members.map((x) => x.id)), !m.can_edit);
  const err = h("div", { class: "err", role: "alert" });
  const save = m.can_edit ? h("button", { class: "btn primary", onclick: async () => {
    err.textContent = "";
    try { await api("PUT", "/api/chat/" + cid + "/members", { members: pick.values() }); dlg.close(); toast("Mitglieder gespeichert"); onChange(); }
    catch (e) { err.textContent = e.message; }
  } }, "Speichern") : null;
  const dlg = openDialog("Mitglieder der Gruppe", [h("p", { class: "small muted" }, m.can_edit ? "Wer nicht mehr angehakt ist, sieht die Gruppe nicht mehr." : "Mitglieder ändert, wer die Gruppe angelegt hat, oder ein Admin."), pick, err], save ? [save] : null);
}

async function filesDialog(cid) {
  const d = await api("GET", "/api/chat/" + cid + "/files");
  openDialog("Dateien in diesem Chat", d.files.length ? h("ul", { class: "list", style: { margin: "0 -18px" } }, d.files.map((f) => h("li", {},
    h("div", { class: "grow" }, h("a", { href: "/api/files/" + f.id, download: f.name, class: "title" }, f.name), h("div", { class: "sub" }, fmtSize(f.size), " · ", f.author || "?", " · ", fmtDT(f.created))))))
    : emptyState("Noch keine Dateien", "Mit der Büroklammer oder per Ziehen ins Fenster legst du Dateien ab."));
}

async function pageChat(m) {
  const want = m && m[1];
  let list = await api("GET", "/api/chat");
  let cid = null;
  if (want === "claude") { cid = (await api("POST", "/api/chat/claude")).id; history.replaceState(null, "", "#/chat/" + cid); list = await api("GET", "/api/chat"); }
  else if (want) cid = Number(want);
  else { const first = list.channels.find((c) => c.kind === "channel"); cid = first ? first.id : null; }

  const chanLink = (c) => h("a", { href: "#/chat/" + c.id, class: "ch" + (c.id === cid ? " on" : "") + (c.unread ? " unread" : ""), "aria-current": c.id === cid ? "page" : null },
    c.private ? icon("lock") : null, h("span", { class: "ch-n" }, c.kind === "channel" && !c.private ? "# " + c.name : c.name), c.unread && c.id !== cid ? h("span", { class: "count" }, c.unread) : null);
  const plus = (label, fn) => iconBtn("plus", label, fn, "sm tip-left");
  const people = h("select", { "aria-label": "Direktnachricht an", onchange: async (e) => {
    if (!e.target.value) return; const r = await act(() => api("POST", "/api/chat/dm", { user_id: Number(e.target.value) })); location.hash = "#/chat/" + r.id; } },
    h("option", { value: "" }, "Neue Nachricht an …"), list.people.map((p) => h("option", { value: p.id }, p.name)));
  const claudeCh = list.channels.find((c) => c.kind === "claude");
  const rail = h("div", { class: "chat-rail" },
    h("a", { href: claudeCh ? "#/chat/" + claudeCh.id : "#/chat/claude", class: "ch claude" + (claudeCh && claudeCh.id === cid ? " on" : "") },
      icon("spark"), h("span", { class: "ch-n" }, "Claude"), claudeCh && claudeCh.unread && claudeCh.id !== cid ? h("span", { class: "count" }, claudeCh.unread) : null),
    h("div", { class: "rail-h" }, h("span", {}, "Kanäle"), can("staff") ? plus("Neuen Kanal anlegen", () => newChannelDialog(false, list.people)) : null),
    list.channels.filter((c) => c.kind === "channel" && !c.private).map(chanLink),
    h("div", { class: "rail-h" }, h("span", {}, "Gruppen"), plus("Neue Gruppe anlegen", () => newChannelDialog(true, list.people))),
    list.channels.filter((c) => c.kind === "channel" && c.private).map(chanLink),
    h("div", { class: "rail-h" }, h("span", {}, "Direkt")), list.channels.filter((c) => c.kind === "dm").map(chanLink),
    h("div", { class: "rail-pick" }, people));

  if (!cid) return h("div", { class: "chat" }, rail, h("div", { class: "chat-main" }, emptyState("Kein Kanal", "Lege einen Kanal an.")));
  const data = await api("GET", "/api/chat/" + cid + "/messages");
  const ch = data.channel;
  const feed = h("div", { class: "feed", role: "log", "aria-live": "polite", "aria-label": "Nachrichten" });
  const typing = h("div", { class: "typing small muted", "aria-live": "polite" });
  let lastDay = "", lastAuthor = null, lastAt = 0;
  const addMsg = (msg) => {
    const day = fmtDate(msg.created);
    if (day !== lastDay) { feed.append(h("div", { class: "day" }, h("span", {}, day === fmtDate(Date.now() / 1000) ? "Heute" : day))); lastDay = day; lastAuthor = null; }
    const who = (msg.author || "?") + (msg.bot ? "#bot" : "");
    const grouped = lastAuthor === who && msg.created - lastAt < 300;
    feed.append(h("div", { class: "msg" + (grouped ? " cont" : "") + (msg.bot ? " bot" : "") },
      grouped ? null : h("div", { class: "msg-h" }, h("span", { class: "av" + (msg.bot ? " ai" : ""), "aria-hidden": "true" }, msg.bot ? icon("spark") : (msg.author || "?").slice(0, 1).toUpperCase()),
        h("b", {}, msg.author || "?"), msg.bot ? h("span", { class: "badge acc" }, "KI") : null, h("span", { class: "small muted" }, fmtTime(msg.created))),
      msg.body ? h("div", { class: "msg-b" }, msg.body) : null,
      msg.file_id ? h("div", { class: "msg-f" }, fileChip({ id: msg.file_id, name: msg.file_name, size: msg.file_size, type: msg.file_type })) : null));
    lastAuthor = who; lastAt = msg.created; chatState.last = Math.max(chatState.last, msg.id);
  };
  stopChatPoll();
  chatState = { id: cid, last: 0, timer: null };
  data.messages.forEach(addMsg);
  if (!data.messages.length) feed.append(emptyState(ch.kind === "claude" ? "Frag Claude etwas" : "Noch keine Nachrichten",
    ch.kind === "claude" ? "Zum Beispiel: Formuliere eine freundliche Erinnerung an einen Kunden. Claude sieht hier auch das Lagebild des Mail-Assistenten." : "Schreib die erste Nachricht oder leg eine Datei ab. Mit @claude holst du Claude dazu."));
  const setBusy = (b) => { typing.textContent = b ? "Claude schreibt …" : ""; };
  setBusy(data.claude_busy);

  const target = ch.kind === "claude" ? "Claude" : ch.kind === "channel" ? "#" + ch.name : ch.name;
  const box = h("textarea", { rows: 1, placeholder: "Nachricht an " + target + (ch.kind === "claude" ? "" : " (@claude holt Claude dazu)"), "aria-label": "Nachricht", maxlength: 4000 });
  const grow = () => { box.style.height = "auto"; box.style.height = Math.min(box.scrollHeight, 180) + "px"; };
  const sendBtn = h("button", { class: "btn primary icon-btn tip-left", type: "submit", "aria-label": "Nachricht senden", "data-tip": "Nachricht senden (Enter)" }, icon("send"));
  const poll = async () => {
    if (document.hidden || chatState.id !== cid) return;
    try {
      const r = await api("GET", "/api/chat/" + cid + "/messages?after=" + chatState.last);
      const atBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
      if (r.messages.length) { const e = feed.querySelector(".empty"); if (e) e.remove(); r.messages.forEach(addMsg); if (atBottom) feed.scrollTop = feed.scrollHeight; }
      setBusy(r.claude_busy);
    } catch (e) { /* nächster Versuch */ }
  };
  const sendFiles = async (files) => {
    for (const f of files) {
      try { typing.textContent = "Lade " + f.name + " hoch …"; await uploadFile(cid, f, ""); }
      catch (e) { toast(e.message, true); }
    }
    typing.textContent = ""; await poll(); feed.scrollTop = feed.scrollHeight;
  };
  const fileIn = h("input", { type: "file", multiple: true, hidden: true, onchange: () => { sendFiles([...fileIn.files]); fileIn.value = ""; } });
  const attach = ch.kind === "claude" ? null : iconBtn("clip", "Datei ablegen (bis 25 MB)", () => fileIn.click());
  const form = h("form", { class: "composer", onsubmit: async (e) => {
    e.preventDefault(); const body = box.value.trim(); if (!body) return;
    sendBtn.disabled = true;
    try { await api("POST", "/api/chat/" + cid + "/messages", { body }); box.value = ""; grow(); await poll(); feed.scrollTop = feed.scrollHeight; }
    catch (ex) { toast(ex.message, true); }
    sendBtn.disabled = false; box.focus();
  } }, attach, fileIn, box, sendBtn);
  box.addEventListener("input", grow);
  box.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  chatState.timer = setInterval(poll, 3000);

  const actions = [];
  if (ch.private) actions.push(h("button", { class: "btn sm", onclick: () => membersDialog(cid, list.people, () => render()) }, icon("users"), "Mitglieder"));
  if (ch.kind !== "claude") actions.push(h("button", { class: "btn sm", onclick: () => filesDialog(cid) }, icon("file"), "Dateien"));
  if (ch.kind === "channel" && can("admin")) actions.push(h("button", { class: "btn sm ghost", onclick: async () => {
    const what = ch.private ? "Gruppe" : "Kanal";
    if (!(await confirmDanger(what + " „" + ch.name + "“ archivieren?", "Der " + what + " verschwindet für alle aus der Liste, samt Nachrichten und Dateien. Zurückholen kann ihn nur ein Admin direkt in der Datenbank.", what + " archivieren"))) return;
    await act(() => api("DELETE", "/api/chat/" + cid), "Archiviert"); location.hash = "#/chat"; } }, "Archivieren"));
  const sub = ch.kind === "claude" ? "Privat. Claude liest mit, versendet aber nichts und speichert nichts." : ch.kind === "dm" ? "Direktnachricht" : ch.private ? "Gruppe, nur für Mitglieder" + (ch.topic ? " · " + ch.topic : "") : ch.topic || "Kanal für alle";
  const head = h("div", { class: "chat-head" }, h("div", { class: "grow" }, h("h1", {}, ch.kind === "channel" && !ch.private ? "# " + ch.name : ch.name), h("div", { class: "small muted" }, sub)), h("div", { class: "row" }, actions));
  const main = h("div", { class: "chat-main" }, head, feed, typing, form);
  if (attach) {
    main.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("Files")) { e.preventDefault(); main.classList.add("drop"); } });
    main.addEventListener("dragleave", (e) => { if (e.target === main) main.classList.remove("drop"); });
    main.addEventListener("drop", (e) => { e.preventDefault(); main.classList.remove("drop"); if (e.dataTransfer.files.length) sendFiles([...e.dataTransfer.files]); });
  }
  setTimeout(() => { feed.scrollTop = feed.scrollHeight; box.focus(); }, 0);
  ME.unread = Math.max(0, (ME.unread || 0) - ((list.channels.find((c) => c.id === cid) || {}).unread || 0));
  return h("div", { class: "chat" }, rail, main);
}

// ------------------------------------------------------------ Kalender
let KIND_LABEL = { termin: "Termin", kunde: "Kundengespräch", intern: "Intern", abwesend: "Abwesend" };
const REMIND = [[0, "Keine"], [5, "5 Minuten vorher"], [10, "10 Minuten vorher"], [15, "15 Minuten vorher"], [30, "30 Minuten vorher"],
  [60, "1 Stunde vorher"], [120, "2 Stunden vorher"], [1440, "1 Tag vorher"]];
const hm = (t) => fmtTime(t);
function conflictView(c, onPick) {
  const box = h("div", {});
  if (c.conflicts.length) box.append(h("div", { class: "warnline", role: "status" }, h("span", { class: "dot" }),
    h("div", {}, h("b", {}, "Überschneidung: "), c.conflicts.map((x) => x.person.split(" ")[0] + " hat " + x.title + " (" + hm(x.start) + "–" + hm(x.end) + ")").join("; "))));
  if (c.conflicts.length && c.free.length) box.append(h("div", { class: "row", style: { marginTop: "8px" } }, h("span", { class: "small muted" }, "Frei wären:"),
    c.free.map((f) => h("button", { type: "button", class: "btn sm", onclick: () => onPick(f) }, wdName(new Date(f.start * 1000)) + " " + fmtDate(f.start).slice(0, 6) + " " + hm(f.start)))));
  if (!c.conflicts.length) box.append(h("div", { class: "okline" }, h("span", { class: "dot" }), "Alle Teilnehmer sind frei."));
  return box;
}

// Draft-Format des Termin-Formulars (siehe pageEventForm), damit "Anpassen" das Formular vorbefüllt
function proposalToDraft(p) {
  const s = new Date(p.start * 1000), e = new Date(p.end * 1000), eShown = p.all_day ? addDays(e, -1) : e;
  return { title: p.title, kind: p.kind, date: dayKey(s), endDate: dayKey(eShown), from: pad(s.getHours()) + ":" + pad(s.getMinutes()),
    to: pad(e.getHours()) + ":" + pad(e.getMinutes()), allDay: !!p.all_day, loc: p.location || "", people: p.people, vis: "team", note: "", remind: "15" };
}

function smartBox(onDone) {
  const inp = h("input", { type: "text", id: "smart-in", placeholder: "Morgen 14 Uhr Call mit Lisa wegen Angebot Müller", maxlength: 300, autocomplete: "off" });
  const go = h("button", { type: "submit", class: "btn" }, icon("spark"), "Vorschlag");
  const form = h("form", { class: "smart", onsubmit: async (e) => {
    e.preventDefault(); if (!inp.value.trim()) { inp.focus(); return; }
    go.disabled = true;
    try { const p = await api("POST", "/api/calendar/smart", { text: inp.value }); smartPreview(p, inp, onDone); }
    catch (ex) { toast(ex.message, true); }
    go.disabled = false;
  } }, h("label", { for: "smart-in", class: "smart-l" }, "Termin per Satz"), h("div", { class: "smart-row" }, inp, go));
  return form;
}

function smartPreview(p, inp, onDone) {
  const names = (ids) => ids.map((id) => (ME.people || []).find((x) => x.id === id)).filter(Boolean).map((x) => x.name);
  const render_ = () => {
    const s = new Date(p.start * 1000);
    const endShown = p.all_day ? addDays(new Date(p.end * 1000), -1) : new Date(p.end * 1000);
    const when = p.all_day ? wdName(s) + ", " + fmtDate(p.start) + (dayKey(s) !== dayKey(endShown) ? " bis " + fmtDate(sec(endShown)) : "") + ", ganztägig"
      : wdName(s) + ", " + fmtDate(p.start) + ", " + hm(p.start) + "–" + hm(p.end) + " Uhr";
    body.replaceChildren(h("dl", { class: "ev-view" },
      h("dt", {}, "Titel"), h("dd", {}, h("b", {}, p.title)),
      h("dt", {}, "Wann"), h("dd", {}, when),
      h("dt", {}, "Für wen"), h("dd", {}, names(p.people).join(", ") || "dich"),
      h("dt", {}, "Art"), h("dd", {}, h("span", { class: "ev-kind" }, h("span", { class: "ev-dot k-" + p.kind }), KIND_LABEL[p.kind] || p.kind)),
      p.location ? [h("dt", {}, "Ort"), h("dd", {}, p.location)] : null),
      ...(p.notes.length ? [h("ul", { class: "notes" }, p.notes.map((n) => h("li", {}, n)))] : []),
      h("div", { style: { marginTop: "16px" } }, conflictView(p, (f) => { const d = p.end - p.start; p.start = f.start; p.end = f.start + d; p.conflicts = []; render_(); })));
  };
  const body = h("div", {});
  render_();
  const create = h("button", { type: "button", class: "btn primary", onclick: async () => {
    create.disabled = true;
    try {
      await api("POST", "/api/calendar", { title: p.title, start: p.start, end: p.end, all_day: p.all_day, kind: p.kind, location: p.location, people: p.people, visibility: "team", remind: 15 });
      dlg.close(); inp.value = ""; toast("Termin angelegt"); onDone();
    } catch (ex) { toast(ex.message, true); create.disabled = false; }
  } }, "Termin anlegen");
  const adjust = h("button", { type: "button", class: "btn", onclick: () => {
    try { sessionStorage.setItem("unitpool-termin-neu", JSON.stringify(proposalToDraft(p))); } catch (e) { /* egal */ }
    dlg.close(); location.hash = "#/kalender/termin/neu?d=" + dayKey(new Date(p.start * 1000));
  } }, "Anpassen");
  const dlg = openDialog("Vorschlag prüfen", body, [create, adjust]);
  create.focus();
}

// Muster "Kalender": Raster bleibt immer sichtbar. Klick auf einen Termin = Vorschau im Seitenpanel,
// Anlegen und Bearbeiten = eigene Seite (Formular), weil das länger als 10 Sekunden dauert.
function eventPreview(e, onChange) {
  const s = new Date(e.start * 1000);
  const endShown = e.all_day ? addDays(new Date(e.end * 1000), -1) : new Date(e.end * 1000);
  const multi = dayKey(s) !== dayKey(endShown);
  const when = e.all_day ? (multi ? fmtDate(sec(s)) + " bis " + fmtDate(sec(endShown)) : wdName(s) + ", " + fmtDate(e.start)) + ", ganztägig"
    : wdName(s) + ", " + fmtDate(e.start) + ", " + fmtTime(e.start) + " bis " + (multi ? fmtDate(e.end) + " " : "") + fmtTime(e.end) + " Uhr";
  const row = (k, v) => v ? [h("dt", {}, k), h("dd", {}, v)] : null;
  const actions = [];
  if (e.can_edit) {
    actions.push(h("a", { class: "btn primary", href: "#/kalender/termin/" + e.id, onclick: () => dlg.close() }, "Termin bearbeiten"));
    actions.push(h("button", { type: "button", class: "btn danger", onclick: async () => {
      dlg.close();   // keine zwei Dialoge übereinander: erst das Panel schließen, dann bestätigen
      if (!(await confirmDanger("Termin „" + e.title + "“ löschen?", "Der Termin verschwindet für alle Teilnehmer. Das lässt sich nicht rückgängig machen.", "Termin löschen"))) return;
      try { await api("DELETE", "/api/calendar/" + e.id); dlg.close(); toast("Termin gelöscht"); onChange(); } catch (ex) { toast(ex.message, true); }
    } }, "Löschen"));
  }
  const dlg = openDialog(e.title, h("dl", { class: "ev-view" },
    h("div", { class: "ev-kind" }, h("span", { class: "ev-dot k-" + e.kind }), e.kind_label || ""),
    row("Wann", when), row("Ort", e.location), row("Für wen", e.people.map((p) => p.name).join(", ")),
    row("Sichtbar für", e.visibility === "privat" ? "Nur Teilnehmer" : "Das ganze Team"),
    row("Erinnerung", (REMIND.find((r) => r[0] === (e.remind ?? 15)) || [0, ""])[1]), row("Notiz", e.note),
    row("Angelegt von", e.creator)), actions.length ? actions : null);
  if (!e.can_edit) dlg.querySelector(".dlg-b").append(h("p", { class: "small muted", style: { marginTop: "16px" } }, "Ändern kann nur, wer den Termin angelegt hat, oder ein Admin."));
}

async function pageEventForm(m) {
  const isNew = m[1] === "neu";
  const qs = new URLSearchParams(location.hash.split("?")[1] || "");
  const meta = await api("GET", "/api/calendar?start=0&end=1");
  const ev = isNew ? null : await api("GET", "/api/calendar/" + m[1]);
  if (ev && !ev.can_edit) throw new Error("Ändern kann nur, wer den Termin angelegt hat, oder ein Admin.");
  if (isNew && !can("staff")) throw new Error("Leser können keine Termine anlegen.");
  const day = parseDay(qs.get("d"));
  const s = ev ? new Date(ev.start * 1000) : new Date(day.getFullYear(), day.getMonth(), day.getDate(), 9);
  let e = ev ? new Date(ev.end * 1000) : new Date(day.getFullYear(), day.getMonth(), day.getDate(), 10);
  if (ev && ev.all_day) e = addDays(e, -1);

  const title = h("input", { type: "text", value: ev ? ev.title : "", placeholder: "Vorstellungsgespräch Anne M.", maxlength: 120, required: true });
  const kind = h("select", {}, Object.entries(meta.kinds).map(([k, v]) => h("option", { value: k, selected: (ev ? ev.kind : qs.get("art") || "termin") === k ? "" : null }, v)));
  const date = h("input", { type: "date", value: dayKey(s), required: true });
  const endDate = h("input", { type: "date", value: dayKey(e) });
  const from = h("input", { type: "time", value: pad(s.getHours()) + ":" + pad(s.getMinutes()) });
  const to = h("input", { type: "time", value: pad(e.getHours()) + ":" + pad(e.getMinutes()) });
  const allDay = h("input", { type: "checkbox", checked: ev && ev.all_day });
  const timeRow = h("div", { class: "inline" }, field("Von", from), field("Bis", to));
  const syncAll = () => { timeRow.style.display = allDay.checked ? "none" : ""; };
  allDay.addEventListener("change", syncAll); syncAll();
  date.addEventListener("change", () => { if (endDate.value < date.value) endDate.value = date.value; });
  const loc = h("input", { type: "text", value: ev ? ev.location || "" : "", placeholder: "Büro, Telefon oder Adresse", maxlength: 200 });
  const pick = peoplePicker(meta.people, new Set(ev ? ev.people.map((p) => p.id) : [ME.user.id]));
  const vis = h("select", {}, h("option", { value: "team" }, "Das ganze Team"), h("option", { value: "privat", selected: ev && ev.visibility === "privat" ? "" : null }, "Nur Teilnehmer"));
  const note = h("textarea", { rows: 4, maxlength: 4000, placeholder: "Agenda, Telefonnummer, Unterlagen" }, ev ? ev.note || "" : "");
  const remind = h("select", {}, REMIND.map(([v, l]) => h("option", { value: v, selected: (ev ? (ev.remind ?? 15) : 15) === v ? "" : null }, l)));
  const checkBox = h("div", { class: "check-box", "aria-live": "polite" });
  const err = h("div", { class: "err", role: "alert" });

  // Entwurf: wird beim Tippen gemerkt (nur in diesem Browser-Tab), beim Speichern gelöscht
  const key = "unitpool-termin-" + (isNew ? "neu" : ev.id);
  const read = () => ({ title: title.value, kind: kind.value, date: date.value, endDate: endDate.value, from: from.value, to: to.value,
    allDay: allDay.checked, loc: loc.value, people: pick.values(), vis: vis.value, note: note.value, remind: remind.value });
  const write = (d) => { title.value = d.title; kind.value = d.kind; date.value = d.date; endDate.value = d.endDate; from.value = d.from; to.value = d.to;
    allDay.checked = d.allDay; loc.value = d.loc; vis.value = d.vis; note.value = d.note; if (d.remind != null) remind.value = d.remind;
    pick.querySelectorAll("input").forEach((i) => { i.checked = d.people.includes(Number(i.value)); }); syncAll(); };
  const original = JSON.stringify(read());
  let draftNote = null;
  try {
    const saved = sessionStorage.getItem(key);
    if (saved && saved !== original) {
      const before = read();
      write(JSON.parse(saved));
      draftNote = h("div", { class: "draft-note", role: "status" }, h("span", { class: "grow" }, "Dein ungespeicherter Entwurf ist wiederhergestellt."),
        h("button", { type: "button", class: "btn sm", onclick: () => { write(before); try { sessionStorage.removeItem(key); } catch (x) { /* egal */ } draftNote.remove(); } }, "Entwurf verwerfen"));
    }
  } catch (x) { /* ohne Speicher geht es auch */ }
  let saveTimer = null;
  const times = () => {
    const d0 = parseDay(date.value), d1 = parseDay(endDate.value || date.value);
    if (allDay.checked) return [sec(d0), sec(addDays(d1, 1))];
    const [fh, fm] = (from.value || "09:00").split(":").map(Number), [th, tm] = (to.value || "10:00").split(":").map(Number);
    return [sec(new Date(d0.getFullYear(), d0.getMonth(), d0.getDate(), fh, fm)), sec(new Date(d1.getFullYear(), d1.getMonth(), d1.getDate(), th, tm))];
  };
  let checkTimer = null;
  const runCheck = () => { clearTimeout(checkTimer); checkTimer = setTimeout(async () => {
    const [start, end] = times(); if (end <= start) { checkBox.replaceChildren(); return; }
    try {
      const c = await api("POST", "/api/calendar/check", { start, end, people: pick.values(), exclude: ev ? ev.id : null });
      checkBox.replaceChildren(conflictView(c, (f) => { const s2 = new Date(f.start * 1000), e2 = new Date(f.end * 1000);
        date.value = endDate.value = dayKey(s2); from.value = pad(s2.getHours()) + ":" + pad(s2.getMinutes()); to.value = pad(e2.getHours()) + ":" + pad(e2.getMinutes()); runCheck(); remember(); }));
    } catch (x) { /* Prüfung ist nur ein Hinweis */ }
  }, 350); };
  const remember = () => { runCheck(); clearTimeout(saveTimer); saveTimer = setTimeout(() => { try { sessionStorage.setItem(key, JSON.stringify(read())); } catch (x) { /* egal */ } }, 300); };
  setTimeout(runCheck, 0);

  const back = "#/kalender?d=" + date.value;
  const save = h("button", { type: "submit", class: "btn primary" }, isNew ? "Termin anlegen" : "Änderungen speichern");
  const form = h("form", { class: "card", style: { maxWidth: "720px" }, oninput: remember, onchange: remember, onsubmit: async (x) => {
    x.preventDefault(); err.textContent = "";
    if (!title.value.trim()) { title.focus(); title.blur(); title.focus(); err.textContent = "Der Termin braucht einen Titel."; return; }
    const d0 = parseDay(date.value), d1 = parseDay(endDate.value || date.value);
    let start, end;
    if (allDay.checked) { start = sec(d0); end = sec(addDays(d1, 1)); }
    else {
      const [fh, fm] = (from.value || "09:00").split(":").map(Number), [th, tm] = (to.value || "10:00").split(":").map(Number);
      start = sec(new Date(d0.getFullYear(), d0.getMonth(), d0.getDate(), fh, fm));
      end = sec(new Date(d1.getFullYear(), d1.getMonth(), d1.getDate(), th, tm));
    }
    save.disabled = true;
    try {
      await api(isNew ? "POST" : "PUT", "/api/calendar" + (isNew ? "" : "/" + ev.id),
        { title: title.value, kind: kind.value, start, end, all_day: allDay.checked, location: loc.value, note: note.value, visibility: vis.value, people: pick.values(), remind: Number(remind.value) });
      try { sessionStorage.removeItem(key); } catch (y) { /* egal */ }
      toast(isNew ? "Termin angelegt" : "Termin gespeichert");
      location.hash = "#/kalender?d=" + date.value;
    } catch (ex) { err.textContent = ex.message; }
    save.disabled = false;
  } },
    draftNote,
    field("Titel", title), h("div", { class: "inline" }, field("Art", kind), field("Ort", loc)),
    h("div", { class: "inline" }, field("Datum", date), field("Bis Datum", endDate, "Nur bei mehrtägigen Terminen ändern.")),
    h("label", { class: "check" }, allDay, h("span", {}, "Ganztägig")), timeRow,
    field("Für wen", pick, "Du kannst Termine auch für Kollegen eintragen, zum Beispiel ein Kundengespräch."), checkBox,
    h("div", { class: "inline" }, field("Erinnerung", remind), field("Sichtbar für", vis)), field("Notiz", note), err,
    h("div", { class: "row", style: { marginTop: "6px" } }, save, h("a", { class: "btn ghost", href: back }, "Abbrechen")));
  setTimeout(() => title.focus(), 0);
  return h("div", {}, pageHead(isNew ? "Neuer Termin" : "Termin bearbeiten", isNew ? "Trag einen Termin für dich oder für Kollegen ein." : "Angelegt von " + (ev.creator || "?") + "."), form);
}

async function pageCalendar() {
  const qs = new URLSearchParams(location.hash.split("?")[1] || "");
  const view = qs.get("view") === "monat" ? "monat" : "woche";
  const base = parseDay(qs.get("d"));
  const person = qs.get("p") || "";
  const go = (p) => { const n = new URLSearchParams({ view, d: dayKey(base), p: person }); for (const [k, v] of Object.entries(p)) n.set(k, v); if (!n.get("p")) n.delete("p"); location.hash = "#/kalender?" + n.toString(); };
  const from = view === "woche" ? startOfWeek(base) : startOfWeek(new Date(base.getFullYear(), base.getMonth(), 1));
  const days = view === "woche" ? 7 : 42;
  const to = addDays(from, days);
  const d = await api("GET", "/api/calendar?start=" + sec(from) + "&end=" + sec(to) + (person ? "&person=" + person : ""));
  ME.people = d.people; KIND_LABEL = d.kinds;
  d.events.forEach((e) => { e.kind_label = d.kinds[e.kind]; });
  const today = dayKey(new Date());
  const reload = () => render(true);
  const onDay = (day) => d.events.filter((e) => e.start < sec(addDays(day, 1)) && e.end > sec(day));
  const chip = (e, short) => h("button", { type: "button", class: "ev k-" + e.kind + (e.mine ? " mine" : ""), "aria-label": e.title + ", " + evTime(e),
    onclick: (x) => { x.stopPropagation(); eventPreview(e, reload); } },
    short ? null : h("span", { class: "ev-t" }, evTime(e)), h("span", { class: "ev-n" }, e.title),
    short ? null : h("span", { class: "ev-p" }, e.people.map((p) => p.name.split(" ")[0]).join(", "), e.location ? ", " + e.location : ""));
  const newOn = (day) => { if (can("staff")) location.hash = "#/kalender/termin/neu?d=" + dayKey(day); };

  let grid;
  if (view === "woche") {
    grid = h("div", { class: "week" }, [...Array(7)].map((_, i) => {
      const day = addDays(from, i), evs = onDay(day);
      return h("div", { class: "wday" + (dayKey(day) === today ? " today" : "") + (i > 4 ? " weekend" : "") },
        h("div", { class: "wday-h" }, h("span", {}, WD[i]), h("b", {}, day.getDate() + "."), can("staff") ? iconBtn("plus", "Termin am " + fmtDate(sec(day)) + " anlegen", () => newOn(day), "sm tip-left") : null),
        h("div", { class: "wday-b" }, evs.length ? evs.map((e) => chip(e)) : h("div", { class: "small faint", style: { padding: "6px 2px" } }, "Keine Termine")));
    }));
  } else {
    grid = h("div", { class: "month" }, WD.map((w) => h("div", { class: "mhead" }, w)), [...Array(42)].map((_, i) => {
      const day = addDays(from, i), evs = onDay(day), other = day.getMonth() !== base.getMonth();
      return h("div", { class: "mday" + (other ? " other" : "") + (dayKey(day) === today ? " today" : ""), onclick: () => newOn(day) },
        h("div", { class: "mnum" }, day.getDate()), evs.slice(0, 3).map((e) => chip(e, true)),
        evs.length > 3 ? h("button", { type: "button", class: "more", onclick: (x) => { x.stopPropagation(); go({ view: "woche", d: dayKey(day) }); } }, "+", evs.length - 3, " weitere") : null);
    }));
  }
  const empty = !d.events.length ? h("p", { class: "small muted", style: { margin: "10px 0 0" } }, person ? "In diesem Zeitraum hat diese Person keine Termine." : "In diesem Zeitraum gibt es noch keine Termine. Klick auf einen Tag, um einen anzulegen.") : null;
  const step = view === "woche";
  const prev = () => go({ d: dayKey(step ? addDays(base, -7) : new Date(base.getFullYear(), base.getMonth() - 1, 1)) });
  const next = () => go({ d: dayKey(step ? addDays(base, 7) : new Date(base.getFullYear(), base.getMonth() + 1, 1)) });
  const last = addDays(to, -1);
  const label = view === "woche" ? fmtDate(sec(from)).slice(0, 6) + " bis " + fmtDate(sec(last)) : MONTHS[base.getMonth()] + " " + base.getFullYear();
  const who = h("select", { id: "cal-who", onchange: (e) => go({ p: e.target.value }) },
    h("option", { value: "" }, "Alle sichtbaren Termine"), h("option", { value: ME.user.id, selected: person === String(ME.user.id) ? "" : null }, "Nur meine"),
    d.people.filter((p) => p.id !== ME.user.id).map((p) => h("option", { value: p.id, selected: person === String(p.id) ? "" : null }, p.name)));
  const quick = can("staff") ? smartBox(reload) : null;
  const legend = h("div", { class: "legend", "aria-label": "Farben" }, Object.entries(d.kinds).map(([k, v]) => h("span", {}, h("span", { class: "ev-dot k-" + k }), v)));
  return h("div", {},
    pageHead("Kalender", "Termine für dich und für Kollegen. Private Termine sehen nur die Teilnehmer.",
      can("staff") ? h("a", { class: "btn primary", href: "#/kalender/termin/neu?d=" + (today >= dayKey(from) && today < dayKey(to) ? today : dayKey(from)) }, icon("plus"), "Termin anlegen") : null),
    quick,
    h("div", { class: "cal-bar" },
      h("div", { class: "row" }, iconBtn("chevl", view === "woche" ? "Vorherige Woche" : "Vorheriger Monat", prev), h("button", { class: "btn sm", onclick: () => go({ d: dayKey(new Date()) }) }, "Heute"),
        iconBtn("chevr", view === "woche" ? "Nächste Woche" : "Nächster Monat", next), h("b", { class: "cal-label", "aria-live": "polite" }, label)),
      h("div", { class: "row" }, h("div", { class: "cal-filter" }, h("label", { for: "cal-who" }, "Zeigen"), who),
        h("div", { class: "seg", role: "group", "aria-label": "Ansicht" },
          h("button", { class: view === "woche" ? "on" : null, "aria-pressed": view === "woche" ? "true" : "false", onclick: () => go({ view: "woche" }) }, "Woche"),
          h("button", { class: view === "monat" ? "on" : null, "aria-pressed": view === "monat" ? "true" : "false", onclick: () => go({ view: "monat" }) }, "Monat")))),
    grid, empty, legend);
}

async function logout() { await api("POST", "/api/logout"); ME = null; location.hash = "#/"; render(); }

async function toggleKill(on) {
  if (on && !(await confirmDanger("Not-Aus aktivieren?", "Alle Routinen und jeder Mail-Versand halten sofort an, bis ein Admin den Not-Aus löst.", "Not-Aus aktivieren"))) return;
  await act(() => api("POST", "/api/killswitch", { on }), on ? "Not-Aus aktiviert" : "Not-Aus gelöst");
  await boot();
}

// ------------------------------------------------------------ Übersicht
async function pageOverview() {
  const d = await api("GET", "/api/overview");
  const s = d.stats;
  const stat = (v, l, alert) => h("div", { class: "stat" + (alert && v ? " alert" : "") }, h("div", { class: "v" }, v), h("div", { class: "l" }, l));
  const routines = d.routines.length ? h("ul", { class: "list" }, d.routines.map((r) => h("li", {},
    h("div", { class: "grow" }, h("a", { href: "#/mail/routinen/" + r.id, class: "title" }, r.name),
      h("div", { class: "sub" }, r.schedule_label, " · von ", r.owner || "?", r.next_run ? " · nächster Lauf " + fmtRel(r.next_run) : "")),
    modeBadge(r.mode), routineBadge(r),
    can("staff") ? h("button", { class: "btn sm", disabled: r.running || ME.kill_switch, onclick: () => runNow(r.id) }, icon("play"), "Starten") : null)))
    : emptyState("Noch keine Routine", "Lege die erste an, zum Beispiel eine Erinnerung nach 3 Wochen ohne Antwort.", can("staff") ? h("a", { class: "btn primary", href: "#/mail/routinen/neu" }, icon("plus"), "Neue Routine") : null);
  const runs = d.runs.length ? h("ul", { class: "list" }, d.runs.map((r) => h("li", {},
    h("div", { class: "grow" }, h("a", { href: "#/mail/laeufe/" + r.id, class: "title" }, r.routine || "Routine"),
      h("div", { class: "sub" }, fmtDT(r.started), " · ", r.started_by, " · ", r.found, " gefunden, ", r.queued, " zur Freigabe, ", r.sent, " gesendet")),
    badge(RUN_STATUS, r.status))))
    : emptyState("Noch keine Läufe", "Sobald eine Routine läuft, steht sie hier.");
  const act_ = d.activity.length ? h("ul", { class: "list" }, d.activity.map((a) => h("li", {},
    h("div", { class: "grow" }, h("div", { class: "title", style: { fontWeight: 520 } }, a.action, a.detail ? h("span", { class: "muted" }, " · ", a.detail) : null),
      h("div", { class: "sub" }, a.user_name, " · ", fmtRel(a.at))))))
    : emptyState("Noch nichts passiert", "");
  scheduleRefresh(15000);
  return h("div", {},
    pageHead("Mail-Assistant", "Was läuft, was wartet, was passiert ist.",
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/routinen/neu" }, icon("plus"), "Neue Routine") : null),
    h("div", { class: "stats" }, stat(s.active, "aktive Routinen"), stat(s.pending, "warten auf Freigabe"),
      stat(s.sent_today + " / " + s.limit, "heute gesendet (Tageslimit)"), stat(s.errors, "Fehler (7 Tage)", true)),
    h("div", { class: "grid g3" },
      h("div", { class: "stack" }, h("div", { class: "card flush" }, h("h2", {}, "Routinen"), routines),
        h("div", { class: "card flush" }, h("h2", {}, "Letzte Läufe"), runs)),
      h("div", { class: "card flush" }, h("h2", {}, "Aktivität"), act_)));
}

async function runNow(id) {
  const r = await act(() => api("POST", "/api/routines/" + id + "/run"));
  const run = r.run;
  toast(run.status === "done" ? "Lauf fertig: " + run.found + " gefunden, " + run.queued + " zur Freigabe, " + run.sent + " gesendet" : "Lauf: " + (run.error || run.status), run.status === "error");
  await boot();
}

function scheduleRefresh(ms) {
  clearInterval(refreshTimer);
  const hash = location.hash;
  refreshTimer = setInterval(() => { if (location.hash === hash && !document.hidden && !document.activeElement.matches("input,textarea,select")) render(true); }, ms);
}

// ------------------------------------------------------------ Routinen
async function pageRoutines() {
  const d = await api("GET", "/api/routines");
  const list = d.routines.length ? h("div", { class: "card flush scroll-x" }, h("table", {},
    h("thead", {}, h("tr", {}, ["Routine", "Zeitplan", "Modus", "Status", "Letzter Lauf", "Von"].map((t) => h("th", {}, t)))),
    h("tbody", {}, d.routines.map((r) => h("tr", { class: "click", onclick: () => { location.hash = "#/mail/routinen/" + r.id; } },
      h("td", {}, h("b", {}, r.name), h("div", { class: "small muted" }, "Nach ", r.params.days, " Tagen ohne Antwort · Vorlage ", r.template || "?")),
      h("td", {}, r.schedule_label), h("td", {}, modeBadge(r.mode)), h("td", {}, routineBadge(r)),
      h("td", { class: "small" }, fmtDT(r.last_run)), h("td", { class: "small" }, r.owner || "–"))))))
    : h("div", { class: "card" }, emptyState("Noch keine Routine", "Beschreib oben in einem Satz, was passieren soll, oder lege sie von Hand an."));
  return h("div", {},
    pageHead("Routinen", "Wiederkehrende Abläufe. Feste Regeln suchen die Fälle, Claude hilft beim Anlegen.",
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/routinen/neu" }, icon("plus"), "Neue Routine") : null),
    can("staff") ? claudeBox() : null, h("div", { style: { height: "16px" } }), list);
}

function claudeBox() {
  const ta = h("textarea", { placeholder: "z. B. „Schreib jeden Montag um 9 Uhr allen eine Erinnerung, die seit 3 Wochen nicht auf ein Angebot geantwortet haben. Erst zur Freigabe.“", "aria-label": "Routine beschreiben" });
  const out = h("div", {});
  const btn = h("button", { class: "btn primary", disabled: !ME.assistant.ok }, icon("spark"), "Vorschlag erstellen");
  btn.onclick = async () => {
    btn.disabled = true; btn.textContent = "Claude denkt …"; out.replaceChildren();
    try {
      const p = await api("POST", "/api/assistant", { text: ta.value });
      if (!p.understood) out.append(h("div", { class: "proposal" }, h("p", {}, p.explanation)));
      else {
        sessionStorage.setItem("proposal", JSON.stringify(p));
        out.append(h("div", { class: "proposal" }, h("h3", {}, "Vorschlag: ", p.name), h("p", { class: "muted" }, p.explanation),
          p.new_template ? h("p", { class: "small" }, "Dazu wird eine neue Vorlage „", p.new_template.name, "“ angelegt.") : null,
          h("a", { class: "btn primary", href: "#/mail/routinen/neu?vorschlag" }, "Prüfen und übernehmen")));
      }
    } catch (e) { out.append(h("div", { class: "err" }, e.message)); }
    btn.disabled = false; btn.replaceChildren(icon("spark"), "Vorschlag erstellen");
  };
  return h("div", { class: "card claude" }, h("h2", {}, icon("spark"), " Mit Claude anlegen"),
    h("p", { class: "muted small" }, "Claude macht aus deinem Satz einen Vorschlag. Gespeichert wird erst, wenn du ihn prüfst und übernimmst."),
    ta, h("div", { class: "row", style: { marginTop: "10px" } }, btn, ME.assistant.ok ? null : h("span", { class: "small muted" }, ME.assistant.info)), out);
}

async function pageRoutineForm(id) {
  const [rs, ts] = await Promise.all([api("GET", "/api/routines"), api("GET", "/api/templates")]);
  let r;
  let newTemplate = null;
  if (id) r = (await api("GET", "/api/routines/" + id)).routine;
  else if (location.hash.includes("vorschlag") && sessionStorage.getItem("proposal")) {
    r = JSON.parse(sessionStorage.getItem("proposal")); newTemplate = r.new_template;
  } else r = { name: "", mode: "review", daily_limit: 20, params: Object.assign({}, rs.defaults.params), schedule: { days: [0, 1, 2, 3, 4], time: "09:00" }, template_id: ts.templates[0] && ts.templates[0].id };
  r.schedule = r.schedule || { days: [], time: "09:00" };
  const P = r.params;
  const name = h("input", { type: "text", value: r.name, placeholder: "z. B. Erinnerung Angebote", required: true });
  const tplSel = h("select", {}, newTemplate ? h("option", { value: "new" }, "Neu: " + newTemplate.name + " (von Claude)") : null,
    ts.templates.map((t) => h("option", { value: t.id, selected: t.id === r.template_id ? "" : null }, t.name)));
  if (newTemplate) tplSel.value = "new";
  const days = h("input", { type: "number", min: 1, max: 365, value: P.days });
  const maxAge = h("input", { type: "number", min: 2, max: 730, value: P.max_age_days });
  const only = h("input", { type: "text", value: (P.only_domains || []).join(", "), placeholder: "leer = alle" });
  const excl = h("input", { type: "text", value: (P.exclude_domains || []).join(", "), placeholder: "z. B. gmail.com" });
  const exclMails = h("input", { type: "text", value: (P.exclude_emails || []).join(", "), placeholder: "einzelne Adressen" });
  const subj = h("input", { type: "text", value: P.subject_contains || "", placeholder: "z. B. Angebot" });
  const subjNot = h("input", { type: "text", value: P.subject_excludes || "", placeholder: "z. B. Newsletter" });
  const limit = h("input", { type: "number", min: 1, max: 500, value: r.daily_limit });
  const mailbox = h("input", { type: "email", value: r.mailbox || rs.defaults.mailbox || "", disabled: !can("admin") });
  const time = h("input", { type: "time", value: r.schedule.time || "09:00", style: { width: "120px" } });
  const dayOn = new Set(r.schedule.days || []);
  const dayBtns = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((lbl, i) => {
    const b = h("button", { type: "button", class: dayOn.has(i) ? "on" : null, "aria-pressed": dayOn.has(i) ? "true" : "false" }, lbl);
    b.onclick = () => { dayOn.has(i) ? dayOn.delete(i) : dayOn.add(i); b.classList.toggle("on"); b.setAttribute("aria-pressed", dayOn.has(i)); };
    return b;
  });
  let mode = r.mode;
  const modes = [["review", "Zur Freigabe", "Mails warten, bis jemand sie freigibt."], ["draft", "Entwurf ablegen", "Mails landen als Entwurf im Postfach."], ["auto", "Autonom senden", "Geht ohne Freigabe raus. Nur Admin."]];
  const modeWrap = h("div", { class: "radio-cards", role: "radiogroup", "aria-label": "Modus" });
  const drawModes = () => modeWrap.replaceChildren(...modes.map(([v, t, s]) => {
    const dis = v === "auto" && !can("admin");
    return h("label", { class: (mode === v ? "on" : "") + (dis ? " disabled" : "") },
      h("input", { type: "radio", name: "mode", value: v, checked: mode === v, disabled: dis, onchange: () => { mode = v; drawModes(); } }), h("b", {}, t), h("span", {}, s));
  }));
  drawModes();
  const err = h("div", { class: "err", role: "alert" });
  const previewBox = h("div", {});

  const collect = () => ({
    name: name.value, kind: "no_reply", template_id: tplSel.value === "new" ? null : Number(tplSel.value), mode, daily_limit: Number(limit.value),
    mailbox: mailbox.value, schedule: dayOn.size ? { days: [...dayOn].sort(), time: time.value } : null,
    params: { days: Number(days.value), max_age_days: Number(maxAge.value), only_domains: only.value, exclude_domains: excl.value,
      exclude_emails: exclMails.value, subject_contains: subj.value, subject_excludes: subjNot.value },
  });
  async function ensureTemplate(data) {
    if (tplSel.value !== "new") return data;
    const t = await api("POST", "/api/templates", newTemplate);
    newTemplate = null; tplSel.replaceChildren(...[h("option", { value: t.id }, t.name)]); tplSel.value = t.id;
    return Object.assign(data, { template_id: t.id });
  }
  const previewBtn = h("button", { type: "button", class: "btn" }, icon("eye"), "Vorschau: wen würde es treffen?");
  previewBtn.onclick = async () => {
    err.textContent = ""; previewBox.replaceChildren(h("p", { class: "muted" }, "Suche im Postfach …"));
    try {
      const data = await ensureTemplate(collect());
      const p = await api("POST", "/api/routines/preview", data);
      previewBox.replaceChildren(previewView(p));
    } catch (e) { previewBox.replaceChildren(); err.textContent = e.message; }
  };
  const save = h("button", { type: "submit", class: "btn primary" }, id ? "Änderungen speichern" : "Routine anlegen");
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; save.disabled = true;
      try {
        const data = await ensureTemplate(collect());
        const saved = await api(id ? "PUT" : "POST", id ? "/api/routines/" + id : "/api/routines", data);
        sessionStorage.removeItem("proposal"); toast(id ? "Gespeichert" : "Routine angelegt");
        location.hash = "#/mail/routinen/" + saved.id;
      } catch (ex) { err.textContent = ex.message; save.disabled = false; }
    },
  },
  h("div", { class: "grid g2" },
    h("div", { class: "card" }, h("h2", {}, "Was und wen"),
      field("Name", name), field("Vorlage", tplSel, newTemplate ? "Claude hat aus deinem Text eine Vorlage gemacht. Sie wird beim Speichern angelegt." : h("a", { href: "#/mail/vorlagen" }, "Vorlagen bearbeiten")),
      h("div", { class: "inline" }, field("Erinnern nach (Tagen)", days, "ohne Antwort"), field("Ältere ignorieren ab (Tagen)", maxAge)),
      h("div", { class: "inline" }, field("Nur diese Domains", only), field("Domains ausschließen", excl)),
      field("Adressen ausschließen", exclMails),
      h("div", { class: "inline" }, field("Betreff enthält", subj), field("Betreff enthält nicht", subjNot))),
    h("div", { class: "card" }, h("h2", {}, "Wann und wie"),
      h("div", { class: "f" }, h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "5px" } }, "Zeitplan"),
        h("div", { class: "row" }, h("div", { class: "seg", role: "group", "aria-label": "Wochentage" }, dayBtns), time),
        h("small", { class: "muted", style: { display: "block", marginTop: "4px" } }, "Keine Tage gewählt = nur von Hand starten.")),
      h("div", { style: { height: "12px" } }),
      h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "6px" } }, "Modus"), modeWrap,
      h("div", { class: "inline" }, field("Tageslimit", limit, "höchstens so viele Mails pro Tag"), field("Postfach", mailbox, can("admin") ? "aus dem gesendet wird" : "dein eigenes Postfach")))),
  err, h("div", { class: "row", style: { marginTop: "16px" } }, save, previewBtn, h("a", { class: "btn ghost", href: id ? "#/mail/routinen/" + id : "#/mail/routinen" }, "Abbrechen")),
  h("div", { style: { marginTop: "16px" } }, previewBox));
  return h("div", {}, pageHead(id ? "Routine bearbeiten" : "Neue Routine", r.explanation || "Erinnerung an alle, die auf eine gesendete Mail nicht geantwortet haben."), form);
}

function previewView(p) {
  return h("div", { class: "grid g2" },
    h("div", { class: "card flush" }, h("h2", {}, p.hits.length, " Treffer"),
      p.hits.length ? h("ul", { class: "list" }, p.hits.map((x) => h("li", {}, h("div", { class: "grow" }, h("div", { class: "title" }, x.to),
        h("div", { class: "sub" }, x.subject, " · gesendet ", fmtDate(x.sent_at)), x.error ? h("div", { class: "err" }, x.error) : null)))) : emptyState("Keine Treffer", "Mit diesen Regeln gäbe es gerade nichts zu tun."),
      p.skipped.length ? h("details", { style: { padding: "0 18px 14px" } }, h("summary", { class: "small muted" }, p.skipped.length, " übersprungen (mit Grund)"),
        h("ul", { class: "small muted" }, p.skipped.map((s) => h("li", {}, s.to, " – ", s.subject, ": ", h("b", {}, s.reason))))) : null),
    h("div", { class: "card" }, h("h2", {}, "So sieht die erste Mail aus"), p.sample ? [mailPreview(p.sample),
      (p.sample.fixes || []).length ? h("ul", { class: "notes" }, p.sample.fixes.map((f) => h("li", {}, f))) : null] : h("p", { class: "muted" }, "Keine Mail zum Anzeigen.")));
}

async function pageRoutineDetail(id) {
  const d = await api("GET", "/api/routines/" + id);
  const r = d.routine;
  const P = r.params;
  const mine = can("admin") || (ME.user.id === r.created_by && can("staff"));
  const previewBox = h("div", {});
  const rules = [["Erinnert nach", P.days + " Tagen ohne Antwort"], ["Ältere ignoriert", "ab " + P.max_age_days + " Tagen"],
    ["Nur Domains", (P.only_domains || []).join(", ") || "alle"], ["Ausgeschlossen", [...(P.exclude_domains || []), ...(P.exclude_emails || [])].join(", ") || "–"],
    ["Betreff", [P.subject_contains ? "enthält „" + P.subject_contains + "“" : "", P.subject_excludes ? "nicht „" + P.subject_excludes + "“" : ""].filter(Boolean).join(", ") || "beliebig"],
    ["Postfach", r.mailbox], ["Tageslimit", r.daily_limit], ["Angelegt von", r.owner + ", " + fmtDate(r.created)]];
  scheduleRefresh(10000);
  return h("div", {},
    pageHead(r.name, r.kind_label + " · " + r.schedule_label,
      mine ? h("button", { class: "btn primary", disabled: r.running || ME.kill_switch, onclick: () => runNow(r.id).then(() => render()) }, icon("play"), "Jetzt ausführen") : null,
      h("button", { class: "btn", onclick: async () => { previewBox.replaceChildren(h("p", { class: "muted" }, "Suche …")); try { previewBox.replaceChildren(previewView(await api("POST", "/api/routines/" + id + "/preview"))); } catch (e) { previewBox.replaceChildren(h("div", { class: "err" }, e.message)); } } }, icon("eye"), "Vorschau"),
      mine ? h("button", { class: "btn", onclick: async () => { await act(() => api("POST", "/api/routines/" + id + "/" + (r.status === "active" ? "pause" : "resume")), r.status === "active" ? "Pausiert" : "Fortgesetzt"); render(); } }, icon(r.status === "active" ? "pause" : "play"), r.status === "active" ? "Pausieren" : "Fortsetzen") : null,
      mine ? h("a", { class: "btn", href: "#/mail/routinen/" + id + "/bearbeiten" }, "Bearbeiten") : null,
      mine ? h("button", { class: "btn danger", onclick: async () => { if (!(await confirmDanger("Routine „" + r.name + "“ löschen?", "Wartende Freigaben dieser Routine werden verworfen. Das lässt sich nicht rückgängig machen.", "Routine löschen"))) return; await act(() => api("DELETE", "/api/routines/" + id), "Gelöscht"); location.hash = "#/mail/routinen"; } }, "Löschen") : null),
    h("div", { class: "grid g3" },
      h("div", { class: "card flush" }, h("h2", {}, "Läufe"), d.runs.length ? h("ul", { class: "list" }, d.runs.map((x) => h("li", {},
        h("div", { class: "grow" }, h("a", { href: "#/mail/laeufe/" + x.id, class: "title" }, fmtDT(x.started)), h("div", { class: "sub" }, x.started_by, " · ", x.found, " gefunden, ", x.skipped, " übersprungen, ", x.queued, " zur Freigabe, ", x.sent, " gesendet")),
        badge(RUN_STATUS, x.status)))) : emptyState("Noch nicht gelaufen", r.next_run ? "Nächster Lauf " + fmtDT(r.next_run) : "Starte sie von Hand.")),
      h("div", { class: "card" }, h("h2", {}, "Regeln"), h("div", { class: "row", style: { marginBottom: "12px" } }, routineBadge(r), modeBadge(r.mode)),
        h("table", { class: "small" }, h("tbody", {}, rules.map(([k, v]) => h("tr", {}, h("td", { class: "muted", style: { paddingLeft: 0 } }, k), h("td", {}, String(v)))))),
        r.next_run ? h("p", { class: "small muted", style: { marginTop: "10px" } }, "Nächster Lauf: ", fmtDT(r.next_run)) : null)),
    h("div", { style: { marginTop: "16px" } }, previewBox));
}

// ------------------------------------------------------------ Freigaben
async function pageOutbox() {
  const status = new URLSearchParams(location.hash.split("?")[1] || "").get("status") || "pending";
  const d = await api("GET", "/api/outbox?status=" + status);
  const tabs = [["pending", "Wartend"], ["sent", "Gesendet"], ["draft", "Entwürfe"], ["error", "Fehler"], ["discarded", "Verworfen"]];
  const chosen = new Set();
  const countLbl = h("span", { class: "small muted" }, "");
  const bulk = (action) => async () => {
    if (!chosen.size) return toast("Erst Einträge auswählen.", true);
    if (action === "send" && !(await confirmDanger(chosen.size + (chosen.size === 1 ? " Mail" : " Mails") + " jetzt senden?",
      ME.test_mode ? "Testmodus ist an: Alles geht an die Testadresse, nicht an Kunden." : "Die Mails gehen sofort an die Empfänger. Gesendet ist gesendet.", chosen.size === 1 ? "Mail senden" : "Mails senden", true))) return;
    const r = await act(() => api("POST", "/api/outbox/bulk", { action, ids: [...chosen] }));
    const bad = r.results.filter((x) => x.status === "error").length;
    toast(bad ? bad + " Fehler, Rest erledigt" : "Erledigt: " + r.results.length, !!bad);
    await boot();
  };
  const items = d.items.map((o) => {
    const box = o.can_decide && status === "pending" ? h("input", { type: "checkbox", "aria-label": "Auswählen", onclick: (e) => e.stopPropagation(),
      onchange: (e) => { e.target.checked ? chosen.add(o.id) : chosen.delete(o.id); countLbl.textContent = chosen.size ? chosen.size + " ausgewählt" : ""; } }) : null;
    const detail = h("div", { style: { display: "none", padding: "0 18px 16px" } });
    const li = h("li", { style: { flexWrap: "wrap", cursor: "pointer" } }, box,
      h("div", { class: "grow" }, h("div", { class: "title" }, o.to_label), h("div", { class: "sub" }, o.subject, " · ", o.routine || "", " · ", fmtDT(o.created)),
        o.error && status !== "pending" ? h("div", { class: "small " + (o.status === "error" ? "err" : "muted") }, o.error) : null),
      badge(OUT_STATUS, o.status));
    li.onclick = () => {
      const open = detail.style.display === "none";
      detail.style.display = open ? "block" : "none"; li.classList.toggle("item-open", open);
      if (open && !detail.childElementCount) {
        detail.append(h("div", { class: "grid g2" }, mailPreview(o), h("div", {},
          (o.fixes || []).length ? [h("h3", {}, "Automatisch nach DIN 5008 geprüft"), h("ul", { class: "notes" }, o.fixes.map((f) => h("li", {}, f)))] : h("p", { class: "muted small" }, "Norm-Prüfung ohne Befund."),
          o.can_decide && status === "pending" ? h("div", { class: "row", style: { marginTop: "14px" } },
            h("button", { class: "btn primary", onclick: async () => { await act(() => api("POST", "/api/outbox/" + o.id + "/send"), "Erledigt"); boot(); } }, icon("send"), "Senden"),
            h("button", { class: "btn", onclick: async () => { await act(() => api("POST", "/api/outbox/" + o.id + "/draft"), "Als Entwurf abgelegt"); boot(); } }, "Als Entwurf ablegen"),
            h("button", { class: "btn danger", onclick: async () => { await act(() => api("POST", "/api/outbox/" + o.id + "/discard"), "Verworfen"); boot(); } }, "Verwerfen")) : null,
          o.status === "error" && o.can_decide ? h("button", { class: "btn", style: { marginTop: "14px" }, onclick: async () => { await act(() => api("POST", "/api/outbox/" + o.id + "/retry"), "Erneut versucht"); boot(); } }, "Erneut versuchen") : null)));
        detail.addEventListener("click", (e) => e.stopPropagation());
      }
    };
    return [li, detail];
  });
  const toolbar = status === "pending" && d.items.some((o) => o.can_decide) ? h("div", { class: "toolbar" },
    h("button", { class: "btn sm", onclick: (e) => { const boxes = e.target.closest(".card").querySelectorAll("li input[type=checkbox]"); const all = [...boxes].every((b) => b.checked); boxes.forEach((b) => { b.checked = !all; b.dispatchEvent(new Event("change")); }); } }, "Alle auswählen"),
    h("button", { class: "btn sm primary", onclick: bulk("send") }, icon("send"), "Auswahl senden"),
    h("button", { class: "btn sm", onclick: bulk("draft") }, "Als Entwürfe ablegen"),
    h("button", { class: "btn sm danger", onclick: bulk("discard") }, "Verwerfen"), countLbl) : null;
  return h("div", {},
    pageHead("Freigaben", "Erinnerungen prüfen, bevor sie rausgehen. Klick auf einen Eintrag zeigt die Mail."),
    h("div", { class: "tabs", role: "tablist" }, tabs.map(([k, l]) => h("a", { href: "#/mail/freigaben?status=" + k, class: k === status ? "on" : null, role: "tab", "aria-selected": k === status ? "true" : "false" }, l))),
    h("div", { class: "card flush" }, toolbar, items.length ? h("ul", { class: "list" }, items) : emptyState(status === "pending" ? "Nichts wartet" : "Keine Einträge", status === "pending" ? "Neue Erinnerungen erscheinen hier nach dem nächsten Lauf." : "")));
}

// ------------------------------------------------------------ Läufe
async function pageRuns() {
  const d = await api("GET", "/api/runs");
  scheduleRefresh(15000);
  return h("div", {}, pageHead("Läufe", "Jeder Lauf einer Routine mit Ergebnis."),
    h("div", { class: "card flush scroll-x" }, d.runs.length ? h("table", {},
      h("thead", {}, h("tr", {}, ["Gestartet", "Routine", "Von", "Gefunden", "Übersprungen", "Freigabe", "Gesendet", "Status"].map((t) => h("th", {}, t)))),
      h("tbody", {}, d.runs.map((r) => h("tr", { class: "click", onclick: () => { location.hash = "#/mail/laeufe/" + r.id; } },
        h("td", {}, fmtDT(r.started)), h("td", {}, r.routine || "–"), h("td", {}, r.started_by), h("td", {}, r.found), h("td", {}, r.skipped),
        h("td", {}, r.queued), h("td", {}, r.sent), h("td", {}, badge(RUN_STATUS, r.status)))))) : emptyState("Noch keine Läufe", "")));
}

async function pageRunDetail(id) {
  const r = await api("GET", "/api/runs/" + id);
  return h("div", {}, pageHead("Lauf vom " + fmtDT(r.started), (r.routine || "Routine") + " · gestartet von " + r.started_by,
      h("a", { class: "btn", href: "#/mail/routinen/" + r.routine_id }, "Zur Routine")),
    h("div", { class: "stats" }, [[r.found, "gefunden"], [r.skipped, "übersprungen"], [r.queued, "zur Freigabe / Entwurf"], [r.sent, "gesendet"]].map(([v, l]) => h("div", { class: "stat" }, h("div", { class: "v" }, v), h("div", { class: "l" }, l)))),
    r.error ? h("div", { class: "card", style: { borderColor: "var(--bad)", marginBottom: "16px" } }, h("b", {}, "Fehler: "), r.error) : null,
    h("div", { class: "card flush scroll-x" }, h("h2", {}, "Protokoll des Laufs"), r.log.length ? h("table", {},
      h("thead", {}, h("tr", {}, ["Empfänger", "Betreff", "Ergebnis", "Grund"].map((t) => h("th", {}, t)))),
      h("tbody", {}, r.log.map((l) => h("tr", {}, h("td", {}, l.to || "–"), h("td", {}, l.subject || "–"),
        h("td", {}, h("span", { class: "badge " + ({ "gesendet": "ok", "zur Freigabe": "warn", "Fehler": "bad", "Entwurf im Postfach": "acc" }[l.result] || "") }, l.result)), h("td", { class: "muted" }, l.reason || ""))))) : emptyState("Leer", "")));
}

// ------------------------------------------------------------ Vorlagen
async function pageTemplates() {
  const d = await api("GET", "/api/templates");
  return h("div", {}, pageHead("Vorlagen", "Der feste Text deiner Routine-Mails. Namen, Daten und Betreffe setzt die Software ein.",
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/vorlagen/neu" }, icon("plus"), "Neue Vorlage") : null),
    h("div", { class: "card flush" }, d.templates.length ? h("ul", { class: "list" }, d.templates.map((t) => h("li", {},
      h("div", { class: "grow" }, h("a", { href: "#/mail/vorlagen/" + t.id, class: "title" }, t.name), h("div", { class: "sub" }, "Betreff: ", t.subject || "–", " · in ", t.used_by, " Routine(n)")),
      h("span", { class: "small faint" }, fmtDate(t.updated))))) : emptyState("Keine Vorlagen", "")));
}

async function pageTemplateForm(id) {
  const d = await api("GET", "/api/templates");
  const t = id ? d.templates.find((x) => x.id === id) : { name: "", subject: "Erinnerung: {{betreff}}", salutation: "", body: "", closing: "" };
  if (!t) throw new Error("Vorlage nicht gefunden.");
  const ro = !can("staff");
  const name = h("input", { type: "text", value: t.name, required: true, disabled: ro });
  const subject = h("input", { type: "text", value: t.subject, disabled: ro });
  const salutation = h("input", { type: "text", value: t.salutation || "", placeholder: "leer = automatisch (Kontakt, sonst „Guten Tag Vorname Nachname,“)", disabled: ro });
  const body = h("textarea", { style: { minHeight: "220px" }, disabled: ro }, t.body);
  body.value = t.body;
  const closing = h("input", { type: "text", value: t.closing || "", placeholder: "leer = Gruß aus den Einstellungen", disabled: ro });
  let last = body;
  [subject, salutation, body, closing].forEach((el) => el.addEventListener("focus", () => { last = el; }));
  const chips = h("div", { class: "chips" }, Object.entries(d.fields).map(([k, desc]) => h("button", { type: "button", class: "chip", title: desc, disabled: ro,
    onclick: () => { const v = "{{" + k + "}}"; const s = last.selectionStart ?? last.value.length; last.value = last.value.slice(0, s) + v + last.value.slice(last.selectionEnd ?? s); last.focus(); last.selectionStart = last.selectionEnd = s + v.length; refresh(); } }, "{{" + k + "}}")));
  const prev = h("div", {});
  let timer;
  const refresh = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const r = await api("POST", "/api/templates/preview", { subject: subject.value, salutation: salutation.value, body: body.value, closing: closing.value });
        prev.replaceChildren(mailPreview(Object.assign({ to_label: "Anna Becker <anna.becker@example.com> (Beispiel)" }, r)),
          r.fixes.length || r.warnings.length ? h("ul", { class: "notes" }, [...r.fixes, ...r.warnings].map((f) => h("li", {}, f))) : h("p", { class: "small muted", style: { marginTop: "8px" } }, "Norm-Prüfung ohne Befund."));
      } catch (e) { prev.replaceChildren(h("div", { class: "err" }, e.message)); }
    }, 350);
  };
  [subject, salutation, body, closing].forEach((el) => el.addEventListener("input", refresh));
  refresh();
  const err = h("div", { class: "err", role: "alert" });
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = "";
      try {
        await api(id ? "PUT" : "POST", id ? "/api/templates/" + id : "/api/templates", { name: name.value, subject: subject.value, salutation: salutation.value, body: body.value, closing: closing.value });
        toast("Vorlage gespeichert"); location.hash = "#/mail/vorlagen";
      } catch (ex) { err.textContent = ex.message; }
    },
  }, field("Name", name), field("Betreff", subject), field("Anrede", salutation),
  h("div", { class: "f" }, h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "5px" } }, "Text"), body,
    h("small", { class: "muted", style: { display: "block", marginTop: "4px" } }, "Ohne Anrede, Gruß und Unterschrift. Platzhalter einfügen:"), chips),
  field("Gruß", closing), err,
  ro ? null : h("div", { class: "row" }, h("button", { class: "btn primary", type: "submit" }, "Speichern"),
    h("a", { class: "btn ghost", href: "#/mail/vorlagen" }, "Abbrechen"),
    id && !t.used_by ? h("button", { type: "button", class: "btn danger", onclick: async () => { if (!(await confirmDanger("Vorlage „" + t.name + "“ löschen?", "Die Vorlage wird von keiner Routine benutzt. Das lässt sich nicht rückgängig machen.", "Vorlage löschen"))) return; await act(() => api("DELETE", "/api/templates/" + id), "Gelöscht"); location.hash = "#/mail/vorlagen"; } }, "Löschen") : null));
  return h("div", {}, pageHead(id ? t.name : "Neue Vorlage", "Rechts siehst du die Mail mit Beispieldaten, gesetzt nach DIN 5008."),
    h("div", { class: "grid g2" }, h("div", { class: "card" }, form), h("div", { class: "card" }, h("h2", {}, "Vorschau"), prev)));
}

// ------------------------------------------------------------ Kontakte
async function pageContacts() {
  const d = await api("GET", "/api/contacts");
  const f = {};
  const inp = (k, ph) => (f[k] = h("input", { type: k === "email" ? "email" : "text", placeholder: ph || "" }));
  const gender = (f.gender = h("select", {}, h("option", { value: "" }, "–"), h("option", { value: "f" }, "Frau"), h("option", { value: "m" }, "Herr"), h("option", { value: "d" }, "divers")));
  const address = (f.address = h("select", {}, h("option", { value: "sie" }, "Sie"), h("option", { value: "du" }, "du")));
  const noRem = h("input", { type: "checkbox" });
  const err = h("div", { class: "err" });
  const fill = (c) => { for (const k of ["email", "first_name", "last_name", "title", "company", "salutation"]) f[k].value = c[k] || ""; gender.value = c.gender || ""; address.value = c.address || "sie"; noRem.checked = !!c.no_reminders; f.email.focus(); };
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = "";
      const data = { no_reminders: noRem.checked }; for (const [k, el] of Object.entries(f)) data[k] = el.value;
      try { await api("POST", "/api/contacts", data); toast("Kontakt gespeichert"); render(); } catch (ex) { err.textContent = ex.message; }
    },
  }, field("E-Mail", inp("email", "name@firma.de")), h("div", { class: "inline" }, field("Vorname", inp("first_name")), field("Nachname", inp("last_name"))),
  h("div", { class: "inline3" }, field("Geschlecht", gender), field("Anrede", address), field("Titel", inp("title", "Dr."))),
  field("Firma", inp("company")), field("Eigene Anrede", inp("salutation", "leer = automatisch"), "überschreibt die automatische Anrede"),
  h("label", { class: "check" }, noRem, h("span", {}, "Diesem Kontakt nie Erinnerungen schicken")), err,
  h("button", { class: "btn primary", type: "submit" }, "Speichern"));
  return h("div", {}, pageHead("Kontakte", "Optional: sorgt für die richtige Anrede („Sehr geehrte Frau Becker,“) und Ausnahmen."),
    h("div", { class: "grid g3" },
      h("div", { class: "card flush scroll-x" }, d.contacts.length ? h("table", {}, h("thead", {}, h("tr", {}, ["Name", "E-Mail", "Firma", "Anrede", ""].map((t) => h("th", {}, t)))),
        h("tbody", {}, d.contacts.map((c) => h("tr", { class: "click", onclick: () => fill(c) },
          h("td", {}, [c.title, c.first_name, c.last_name].filter(Boolean).join(" ") || "–"), h("td", {}, c.email), h("td", {}, c.company || "–"),
          h("td", {}, c.address === "du" ? "du" : "Sie", c.no_reminders ? h("span", { class: "badge warn", style: { marginLeft: "6px" } }, "keine Erinnerungen") : null),
          h("td", {}, can("staff") ? h("button", { class: "btn sm ghost", onclick: async (e) => { e.stopPropagation(); if (!(await confirmDanger("Kontakt „" + c.email + "“ löschen?", "Anrede und Einstellungen für diese Adresse gehen verloren.", "Kontakt löschen"))) return; await act(() => api("DELETE", "/api/contacts/" + encodeURIComponent(c.email)), "Gelöscht"); render(); } }, "Löschen") : null)))))
        : emptyState("Keine Kontakte", "Ohne Kontakt nutzt die Software den Namen aus der Mail: „Guten Tag Anna Becker,“.")),
      can("staff") ? h("div", { class: "card" }, h("h2", {}, "Kontakt anlegen oder ändern"), form) : null));
}

// ------------------------------------------------------------ Team
async function pageTeam() {
  const d = await api("GET", "/api/team");
  const result = h("div", {});

  // ---- Mitarbeiter anlegen (mehrere Zeilen)
  const rowsBox = h("div", {});
  const addRow = () => {
    const r = h("div", { class: "inline3 member-row", style: { marginBottom: "8px" } },
      h("input", { type: "text", placeholder: "Name", "aria-label": "Name", "data-k": "name" }),
      h("input", { type: "email", placeholder: "E-Mail (= Postfach)", "aria-label": "E-Mail", "data-k": "email" }),
      h("select", { "aria-label": "Rolle", "data-k": "role" }, h("option", { value: "staff" }, "Mitarbeiter"), h("option", { value: "viewer" }, "Leser"), h("option", { value: "gast" }, "Gast"), h("option", { value: "admin" }, "Admin")));
    rowsBox.append(r);
  };
  for (let i = 0; i < 4; i++) addRow();
  const err = h("div", { class: "err", role: "alert" });
  const create = h("button", { class: "btn primary" }, icon("plus"), "Zugänge anlegen");
  create.onclick = async () => {
    err.textContent = "";
    const members = [...rowsBox.querySelectorAll(".member-row")].map((r) => Object.fromEntries([...r.querySelectorAll("[data-k]")].map((el) => [el.dataset.k, el.value.trim()])))
      .filter((m) => m.name || m.email);
    if (!members.length) { err.textContent = "Mindestens einen Mitarbeiter eintragen."; return; }
    create.disabled = true;
    try {
      const r = await api("POST", "/api/members", { members });
      result.replaceChildren(accessCards(r.members, "Neue Zugänge"));
      rowsBox.replaceChildren(); for (let i = 0; i < 4; i++) addRow();
      refreshAccounts();
    } catch (e) { err.textContent = e.message; }
    create.disabled = false;
  };

  // ---- Konten
  const accounts = h("div", {});
  async function refreshAccounts() {
    const t = await api("GET", "/api/team");
    accounts.replaceChildren(accountsTable(t));
  }
  function accountsTable(t) {
    return h("table", {}, h("thead", {}, h("tr", {}, ["Name", "Rolle", "Postfach", "Zugang", "Status", ""].map((x) => h("th", {}, x)))),
      h("tbody", {}, t.users.map((u) => {
        const self = u.id === ME.user.id;
        const sel = h("select", { "aria-label": "Rolle von " + u.name, disabled: self }, Object.entries(t.roles).map(([k, v]) => h("option", { value: k, selected: k === u.role ? "" : null }, v)));
        const mb = h("input", { type: "email", value: u.mailbox || u.email, "aria-label": "Postfach von " + u.name });
        const save = async (active) => { await act(() => api("PUT", "/api/users/" + u.id, { role: sel.value, active, mailbox: mb.value }), "Gespeichert"); refreshAccounts(); };
        sel.onchange = () => save(!!u.active); mb.onchange = () => save(!!u.active);
        const newId = h("button", { class: "btn sm" }, u.has_access_id ? "Neue ID" : "ID erzeugen");
        newId.onclick = async () => {
          if (u.has_access_id && !(await confirmDanger("Neue Zugangs-ID für " + u.name + " ausgeben?", "Die bisherige ID funktioniert dann sofort nicht mehr" + (self ? "." : " und " + u.name + " wird abgemeldet."), "Neue ID ausgeben"))) return;
          const r = await act(() => api("POST", "/api/users/" + u.id + "/access"));
          result.replaceChildren(accessCards([r], "Neue Zugangs-ID"));
          result.scrollIntoView({ behavior: "smooth", block: "start" });
          refreshAccounts();
        };
        const zugang = u.has_access_id
          ? h("div", {}, h("span", { class: "badge ok" }, "Zugangs-ID"), h("div", { class: "small muted" }, "seit ", fmtDate(u.access_created), u.last_login ? " · zuletzt " + fmtRel(u.last_login) : " · noch nie angemeldet"))
          : h("span", { class: "badge" }, u.has_password ? "nur Passwort" : "kein Zugang");
        return h("tr", {}, h("td", {}, h("b", {}, u.name), h("div", { class: "small muted" }, u.email)), h("td", {}, sel), h("td", {}, mb),
          h("td", {}, zugang, h("div", { style: { marginTop: "6px" } }, newId)),
          h("td", {}, u.active ? h("span", { class: "badge ok" }, "aktiv") : h("span", { class: "badge bad" }, "gesperrt")),
          h("td", {}, self ? h("span", { class: "small muted" }, "du") : h("button", { class: "btn sm " + (u.active ? "danger" : ""), onclick: () => save(!u.active) }, u.active ? "Sperren" : "Entsperren")));
      })));
  }
  accounts.append(accountsTable(d));

  return h("div", {}, pageHead("Team", "Jeder Mitarbeiter bekommt seine persönliche Unitpool-Zugangs-ID. Sie ist Benutzername und Passwort in einem."),
    h("div", { class: "card", style: { marginBottom: "16px" } }, h("h2", {}, "Mitarbeiter anlegen"),
      h("p", { class: "small muted" }, "Name, E-Mail-Adresse (= Postfach, aus dem Erinnerungen gehen) und Rolle. Die Zugangs-IDs erscheinen danach einmalig zum Drucken oder Kopieren."),
      rowsBox, h("div", { class: "row" }, h("button", { class: "btn sm ghost", onclick: addRow }, icon("plus"), "Zeile hinzufügen"), create), err, result),
    h("div", { class: "card flush scroll-x" }, h("h2", {}, "Konten"), accounts));
}

function accessCards(members, title) {
  const url = location.origin;
  const company = ME.company || "Unitpool";
  const cards = () => h("div", { class: "id-cards" }, members.map((m) => h("div", { class: "id-card" },
    h("div", { class: "who-n" }, m.name), h("div", { class: "small muted" }, m.email, " · ", ROLE[m.role]),
    h("div", { class: "id" }, m.access_id),
    h("div", { class: "hint" }, "Anmelden unter ", url, " mit dieser ", company, "-Zugangs-ID. Persönlich, nicht weitergeben."))));
  const text = members.map((m) => m.name + " (" + m.email + "): " + m.access_id).join("\n");
  const print = () => {
    const sheet = h("div", { class: "print-sheet" }, h("h2", {}, company, " Mailassistant – Zugänge"), cards());
    document.body.append(sheet); document.body.classList.add("printing");
    const done = () => { sheet.remove(); document.body.classList.remove("printing"); window.removeEventListener("afterprint", done); };
    window.addEventListener("afterprint", done);
    window.print();
    setTimeout(done, 1000);
  };
  return h("div", { class: "card", style: { borderColor: "var(--accent)", marginTop: "14px" } },
    h("h3", {}, title), h("p", { class: "small muted" }, "Nur jetzt sichtbar. Gespeichert wird nur ein Fingerabdruck der ID. Geht eine ID verloren, einfach eine neue erzeugen."),
    cards(),
    h("div", { class: "row" },
      h("button", { class: "btn", onclick: print }, "Zugangskarten drucken"),
      h("button", { class: "btn", onclick: async () => { try { await navigator.clipboard.writeText(text); toast("Kopiert"); } catch (e) { toast("Kopieren nicht möglich, bitte markieren.", true); } } }, "Alle kopieren")));
}

// ------------------------------------------------------------ Protokoll
async function pageAudit() {
  const d = await api("GET", "/api/audit");
  return h("div", {}, pageHead("Protokoll", "Jede Aktion mit Zeit und Person. Einträge lassen sich nicht ändern oder löschen."),
    h("div", { class: "card flush scroll-x" }, h("table", {}, h("thead", {}, h("tr", {}, ["Zeit", "Wer", "Aktion", "Details"].map((t) => h("th", {}, t)))),
      h("tbody", {}, d.entries.map((a) => h("tr", {}, h("td", { class: "small", style: { whiteSpace: "nowrap" } }, fmtDT(a.at)), h("td", {}, a.user_name), h("td", {}, a.action), h("td", { class: "muted small" }, a.detail || "")))))));
}

// ------------------------------------------------------------ Einstellungen
async function pageSettings() {
  const d = await api("GET", "/api/settings");
  const s = d.settings;
  const admin = perm("einstellungen");
  const testMode = h("input", { type: "checkbox", checked: s.test_mode === "1", disabled: !admin });
  const els = {};
  const inp = (k, type, attrs) => (els[k] = h(type === "textarea" ? "textarea" : "input", Object.assign({ type: type === "textarea" ? null : type, value: s[k], disabled: !admin }, attrs || {})));
  const sig = inp("signature", "textarea", { style: { minHeight: "110px" } }); sig.value = s.signature;
  const err = h("div", { class: "err" });
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = "";
      const data = { test_mode: testMode.checked }; for (const [k, el] of Object.entries(els)) data[k] = el.value;
      try { await api("PUT", "/api/settings", data); toast("Gespeichert"); await boot(); } catch (ex) { err.textContent = ex.message; }
    },
  },
  h("h2", {}, "Sicherheit"),
  h("label", { class: "check" }, testMode, h("span", {}, h("b", {}, "Testmodus"), h("br"), h("span", { class: "small muted" }, "Jede Mail geht an die Testadresse statt an den Kunden. Erst ausschalten, wenn die Routinen sitzen."))),
  field("Testadresse", inp("test_address", "email", { placeholder: "test@unitpool.de" })),
  h("div", { class: "inline" }, field("Tageslimit für alle Routinen", inp("global_daily_limit", "number", { min: 1 })), field("Interne Domains", inp("internal_domains", "text", { placeholder: "unitpool.de" }), "an diese wird nie erinnert")),
  h("h2", { style: { marginTop: "10px" } }, "Mail-Layout"),
  h("div", { class: "inline3" }, field("Firma", inp("company", "text")), field("Schrift", inp("font", "text")), field("Schriftgröße", inp("font_size", "text"))),
  field("Gruß (Standard)", inp("closing", "text")), field("Signatur unter dem Namen", sig, "z. B. Firma, Adresse, Telefon. Nach DIN 5008 mit „-- “ abgetrennt."),
  h("h2", { style: { marginTop: "10px" } }, "Tageszusammenfassung"),
  h("p", { class: "small muted" }, "Jeden Morgen eine Mail mit offenen Freigaben, Fehlern und geplanten Läufen. Leer = aus."),
  h("div", { class: "inline" }, field("An (Adressen, mit Komma)", inp("digest_to", "text", { placeholder: "chef@unitpool.de" })), field("Uhrzeit", inp("digest_time", "time"))),
  field("Absender-Postfach", inp("digest_mailbox", "email", { placeholder: "leer = Postfach des Admins" })),
  h("h2", { style: { marginTop: "10px" } }, "Backups"),
  field("Tägliche Backups aufbewahren", inp("backup_keep", "number", { min: 1, max: 365 }), "Kopie der Datenbank jede Nacht ab 2 Uhr im Datenordner unter „backups“. Letztes Backup: " + (s.last_backup || "noch keins")),
  err, admin ? h("div", { class: "row" }, h("button", { class: "btn primary", type: "submit" }, "Speichern"),
    h("button", { type: "button", class: "btn", onclick: async () => { const r = await act(() => api("POST", "/api/digest/test")); toast("Zusammenfassung verschickt: " + r.subject); } }, "Zusammenfassung jetzt testen"),
    h("button", { type: "button", class: "btn", onclick: async () => { const r = await act(() => api("POST", "/api/backup")); toast("Backup erstellt: " + r.file); } }, "Backup jetzt"))
    : h("p", { class: "small muted" }, "Nur Admins können Einstellungen ändern."));
  const oldPw = h("input", { type: "password", autocomplete: "current-password" });
  const newPw = h("input", { type: "password", autocomplete: "new-password", minlength: 10 });
  const pwForm = h("form", { onsubmit: async (e) => { e.preventDefault(); await act(() => api("POST", "/api/password", { old: oldPw.value, new: newPw.value }), "Passwort geändert. Bitte neu anmelden."); ME = null; render(); } },
    ME.user.has_password ? field("Bisheriges Passwort", oldPw) : h("p", { class: "small muted" }, "Du meldest dich mit deiner Zugangs-ID an. Optional kannst du zusätzlich ein Passwort festlegen."),
    field("Neues Passwort (mind. 10 Zeichen)", newPw), h("button", { class: "btn", type: "submit" }, ME.user.has_password ? "Passwort ändern" : "Passwort festlegen"));
  const status = (ok, title, info) => h("div", { class: "row", style: { marginBottom: "10px", alignItems: "flex-start" } }, h("span", { class: "badge " + (ok ? "ok" : "warn") }, h("span", { class: "dot" }), ok ? "bereit" : "prüfen"), h("div", {}, h("b", {}, title), h("div", { class: "small muted" }, info)));
  return h("div", {}, pageHead("Einstellungen", ""),
    await myClaudeCard(),
    h("div", { class: "grid g3" }, h("div", { class: "card" }, form),
      h("div", { class: "stack" },
        h("div", { class: "card" }, h("h2", {}, "Verbindungen"), status(d.provider.ok, "Mail: " + d.provider.label, d.provider.info), status(d.assistant.ok, "Claude-Assistent", d.assistant.info),
          h("p", { class: "small muted" }, "Zugangsdaten stehen nur in der Server-Konfiguration (Umgebungsvariablen), nie in der Datenbank.")),
        await claudeAccessCard(),
        h("div", { class: "card" }, h("h2", {}, "Mein Passwort"), pwForm))));
}

// Dein Claude: darf er für dich zusagen, und was haben die Claude-Profile im Hintergrund abgestimmt?
async function myClaudeCard() {
  const d = await api("GET", "/api/agent/me");
  const box = h("input", { type: "checkbox", checked: d.accept, id: "claude-accept" });
  box.addEventListener("change", async () => {
    try { await api("PUT", "/api/agent/me", { accept: box.checked }); toast(box.checked ? "Dein Claude darf zusagen" : "Dein Claude fragt dich vorher"); }
    catch (e) { toast(e.message, true); box.checked = !box.checked; }
  });
  const log = d.log.length ? h("ul", { class: "list", style: { margin: "12px -20px -20px", borderTop: "1px solid var(--line)" } }, d.log.map((l) => h("li", {},
    h("span", { class: "av", "aria-hidden": "true" }, icon("spark")),
    h("div", { class: "grow" },
      h("div", { class: "title", style: { whiteSpace: "normal" } }, l.mine ? "Dein Claude → Claude von " + l.to_name : "Claude von " + l.from_name + " → dein Claude",
        h("span", { class: "muted", style: { fontWeight: 400 } }, ": " + (l.kind === "termin" ? "Termin " : "Verfügbarkeit ") + l.request)),
      h("div", { class: "sub", style: { whiteSpace: "normal" } }, l.result)),
    h("span", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(l.created)))))
    : h("p", { class: "small muted", style: { margin: "12px 0 0" } }, "Noch keine Absprachen. Sag deinem Claude zum Beispiel: „Finde mit Lisa einen Termin am Dienstag.“");
  return h("div", { class: "card", style: { marginBottom: "24px" } },
    h("h2", {}, "Dein Claude"),
    h("p", { class: "small muted" }, "Die Claude-Profile im Team stimmen sich im Hintergrund ab, ohne Chat-Nachrichten. Andere sehen von deinen privaten Terminen nur „belegt“."),
    h("label", { class: "check", for: "claude-accept", style: { marginTop: "12px" } }, box,
      h("span", {}, "Mein Claude darf Termine für mich zusagen, wenn ich frei bin (Mo–Fr " + d.hours[0] + "–" + d.hours[1] + " Uhr). Sonst bekomme ich eine Anfrage.")),
    log);
}

async function claudeAccessCard() {
  const d = await api("GET", "/api/keys");
  const out = h("div", {});
  const name = h("input", { type: "text", value: "Claude auf meinem PC", "aria-label": "Name des Schlüssels" });
  const make = h("button", { class: "btn primary" }, icon("plus"), "Schlüssel erzeugen");
  make.onclick = async () => {
    const r = await act(() => api("POST", "/api/keys", { name: name.value }));
    const cmd = 'claude mcp add unitpool --scope user -e UNITPOOL_URL=' + location.origin + ' -e UNITPOOL_API_KEY=' + r.key + ' -- python "<Pfad zum Repo>/unitpool_mail/mcp_server.py"';
    out.replaceChildren(h("div", { class: "card", style: { borderColor: "var(--accent)", marginTop: "12px", padding: "14px" } },
      h("h3", {}, "Dein Schlüssel (nur jetzt sichtbar)"),
      h("div", { class: "code-row" }, h("span", { class: "mono", style: { fontSize: "12.5px", overflowWrap: "anywhere" } }, r.key)),
      h("p", { class: "small muted", style: { marginTop: "10px" } }, "In Claude Code einrichten (Repo auf deinem PC klonen und den Pfad einsetzen):"),
      h("div", { class: "code-row" }, h("span", { class: "mono", style: { fontSize: "11.5px", overflowWrap: "anywhere" } }, cmd)),
      h("div", { class: "row", style: { marginTop: "10px" } },
        h("button", { class: "btn sm", onclick: async () => { try { await navigator.clipboard.writeText(cmd); toast("Befehl kopiert"); } catch (e) { toast("Bitte markieren und kopieren.", true); } } }, "Befehl kopieren")),
      h("p", { class: "small muted", style: { marginTop: "8px" } }, "Behandle den Schlüssel wie ein Passwort. Claude hat damit deine Rechte (" + ROLE[ME.user.role] + ").")));
  };
  return h("div", { class: "card" }, h("h2", {}, icon("spark"), " Claude-Zugang"),
    h("p", { class: "small muted" }, "Mit einem persönlichen Schlüssel bedient Claude Code oder Claude Desktop diese Software: Lagebild, Routinen anlegen und starten, Freigaben, Not-Aus."),
    d.keys.length ? h("ul", { class: "list", style: { margin: "0 -18px 10px" } }, d.keys.map((k) => h("li", {},
      h("div", { class: "grow" }, h("div", { class: "title" }, k.name), h("div", { class: "sub" }, k.prefix, "… · erstellt ", fmtDate(k.created), " · zuletzt genutzt ", k.last_used ? fmtRel(k.last_used) : "nie")),
      h("button", { class: "btn sm danger", onclick: async () => { if (!(await confirmDanger("API-Schlüssel „" + k.name + "“ widerrufen?", "Claude verliert mit diesem Schlüssel sofort den Zugang.", "Schlüssel widerrufen"))) return; await act(() => api("DELETE", "/api/keys/" + k.id), "Widerrufen"); render(); } }, "Widerrufen")))) : null,
    h("div", { class: "row" }, name, make), out);
}

// ------------------------------------------------------------ Recruiting-Datenbank (wie Starhunter)
// Fremde Inhalte (Lebensläufe, Notizen) nur als Text einsetzen.
let RC = null;
async function rcMeta(force) { if (!RC || force) RC = await api("GET", "/api/rc/meta"); return RC; }
const STAGE_DOT = { identifiziert: "", angesprochen: "", interessiert: "acc", vorgestellt: "acc", interview: "warn", angebot: "warn", platziert: "ok", abgesagt: "bad" };
const stageBadge = (s) => h("span", { class: "badge " + (STAGE_DOT[s] || "") }, h("span", { class: "dot" }), (RC && RC.stages.find((x) => x[0] === s) || [s, s])[1]);
const statusBadge = (map, key, good) => h("span", { class: "badge " + (good.includes(key) ? "ok" : key === "gesperrt" || key === "abgesagt" ? "bad" : "") }, h("span", { class: "dot" }), map[key] || key);
const euro = (n) => n == null || n === "" ? "" : Number(n).toLocaleString("de-DE") + " €";
const skillChips = (text, max) => {
  const all = (text || "").split(",").map((s) => s.trim()).filter(Boolean);
  return h("span", { class: "skills" }, all.slice(0, max || 99).map((s) => h("span", { class: "skill" }, s)), all.length > (max || 99) ? h("span", { class: "small muted" }, "+" + (all.length - max)) : null);
};
const qsGet = () => new URLSearchParams(location.hash.split("?")[1] || "");
function setQs(base, params) {
  const n = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) n.set(k, v);
  const s = n.toString(); history.replaceState(null, "", base + (s ? "?" + s : ""));
}
function dl(rows) {
  return h("dl", { class: "facts" }, rows.filter((r) => r && r[1] !== null && r[1] !== undefined && r[1] !== "").map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
}
async function rcUpload(entity, id, file) {
  if (file.size > 25 * 1024 * 1024) throw new Error(file.name + " ist größer als 25 MB.");
  const r = await fetch("/api/rc/files/" + entity + "/" + id, { method: "POST", credentials: "same-origin", body: file,
    headers: { "X-Requested-With": "unitpool", "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(file.name) } });
  let d = {}; try { d = await r.json(); } catch (e) { /* leer */ }
  if (!r.ok) throw new Error(d.error || ("Fehler " + r.status));
  return d;
}

// Aktivitäten (Notizen, Anrufe, Statuswechsel) mit Eingabe
function activityBlock(entity, id, items) {
  const list = h("ul", { class: "timeline" });
  const draw = (rows) => list.replaceChildren(...(rows.length ? rows.map((a) => h("li", { class: "tl-" + a.kind },
    h("span", { class: "tl-dot", "aria-hidden": "true" }),
    h("div", { class: "grow" }, h("div", { class: "tl-h" }, h("b", {}, (RC.activity_kinds[a.kind] || a.kind)), h("span", { class: "small muted" }, a.user_name || "", ", ", fmtDT(a.created))),
      h("div", { class: "tl-b" }, a.text)))) : [h("li", { class: "empty" }, "Noch keine Einträge.")]));
  draw(items);
  if (!can("staff")) return h("div", {}, list);
  const kind = h("select", { "aria-label": "Art" }, Object.entries(RC.activity_kinds).filter(([k]) => k !== "status").map(([k, v]) => h("option", { value: k }, v)));
  const text = h("textarea", { rows: 2, placeholder: "Gespräch, Eindruck, nächste Schritte", "aria-label": "Notiz", maxlength: 4000 });
  const save = h("button", { type: "submit", class: "btn" }, "Eintrag speichern");
  const form = h("form", { class: "note-form", onsubmit: async (e) => {
    e.preventDefault(); if (!text.value.trim()) { text.focus(); return; }
    save.disabled = true;
    try { const r = await api("POST", "/api/rc/notes", { entity, id, kind: kind.value, text: text.value }); text.value = ""; draw(r.activities); toast("Gespeichert"); }
    catch (ex) { toast(ex.message, true); }
    save.disabled = false;
  } }, text, h("div", { class: "row" }, kind, save));
  return h("div", {}, form, list);
}

function filesBlock(entity, id, items) {
  const list = h("ul", { class: "list" });
  const draw = (rows) => list.replaceChildren(...(rows.length ? rows.map((f) => h("li", {},
    icon("file"), h("div", { class: "grow" }, h("a", { class: "title", href: "/api/rc/files/" + f.id, download: f.name }, f.name),
      h("div", { class: "sub" }, fmtSize(f.size), ", ", fmtDate(f.created), f.author ? ", " + f.author : "")),
    can("staff") ? iconBtn("x", f.name + " entfernen", async () => {
      if (!(await confirmDanger("Dokument „" + f.name + "“ entfernen?", "Die Datei wird endgültig gelöscht.", "Dokument entfernen"))) return;
      await act(() => api("DELETE", "/api/rc/files/" + f.id), "Entfernt"); render(true); }, "sm tip-left") : null)) : [h("li", { class: "empty" }, "Noch keine Dokumente.")]));
  draw(items);
  const input = h("input", { type: "file", multiple: true, hidden: true, onchange: async () => {
    for (const f of input.files) { try { await rcUpload(entity, id, f); } catch (e) { toast(e.message, true); } }
    input.value = ""; toast("Hochgeladen"); render(true);
  } });
  return h("div", {}, list, can("staff") ? h("div", { style: { padding: "12px 16px", borderTop: "1px solid var(--line)" } },
    input, h("button", { type: "button", class: "btn sm", onclick: () => input.click() }, icon("clip"), "Dokument hochladen")) : null);
}

// ---- Übersicht
async function pageDatabase() {
  await rcMeta();
  const d = await api("GET", "/api/rc/overview");
  const s = d.stats;
  const stat = (v, l, href) => h("a", { class: "stat", href }, h("div", { class: "v" }, v), h("div", { class: "l" }, l));
  const results = h("div", { class: "search-results" });
  let t = null;
  const search = h("input", { type: "search", id: "rc-search", placeholder: "Name, Skill, Position, Firma oder Ort", autocomplete: "off",
    oninput: () => { clearTimeout(t); t = setTimeout(async () => {
      const r = await api("GET", "/api/rc/search?q=" + encodeURIComponent(search.value));
      const sec = (title, rows, fn) => rows.length ? [h("div", { class: "sr-h" }, title), rows.map(fn)] : null;
      results.replaceChildren(...[
        sec("Kandidaten", r.candidates, (c) => h("a", { class: "sr", href: "#/datenbank/kandidaten/" + c.id }, h("b", {}, c.name), h("span", { class: "muted" }, [c.position, c.city].filter(Boolean).join(", ")))),
        sec("Aufträge", r.jobs, (j) => h("a", { class: "sr", href: "#/datenbank/auftraege/" + j.id }, h("b", {}, j.title), h("span", { class: "muted" }, j.company || ""))),
        sec("Kunden", r.companies, (c) => h("a", { class: "sr", href: "#/datenbank/kunden/" + c.id }, h("b", {}, c.name), h("span", { class: "muted" }, c.city || ""))),
      ].flat(2).filter(Boolean));
      if (search.value.trim().length >= 2 && !results.children.length) results.append(h("div", { class: "sr-empty" }, "Nichts gefunden."));
    }, 200); } });
  const hot = d.hot.length ? h("ul", { class: "list" }, d.hot.map((p) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/kandidaten/" + p.candidate_id }, ((p.first_name || "") + " " + p.last_name).trim()),
      h("div", { class: "sub" }, h("a", { href: "#/datenbank/auftraege/" + p.job_id }, p.title), p.company ? ", " + p.company : "")),
    stageBadge(p.stage)))) : h("div", { class: "empty" }, h("b", {}, "Gerade nichts in der heißen Phase"), h("div", {}, "Kandidaten beim Kunden, im Interview oder mit Angebot erscheinen hier."));
  const jobsList = d.jobs.length ? h("ul", { class: "list" }, d.jobs.map((j) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/auftraege/" + j.id }, j.title), h("div", { class: "sub" }, [j.company, j.city].filter(Boolean).join(", "))),
    h("span", { class: "small muted", style: { whiteSpace: "nowrap" } }, j.in_pipeline, " in Pipeline")))) :
    h("div", { class: "empty" }, h("b", {}, "Keine offenen Aufträge"), h("div", {}, "Leg den ersten Suchauftrag an."), can("staff") ? h("a", { class: "btn", href: "#/datenbank/auftraege/neu", style: { marginTop: "12px" } }, "Auftrag anlegen") : null);
  const consent = d.consent.length ? h("div", { class: "card flush" }, h("h2", {}, "Einwilligung läuft ab (Datenschutz)"), h("ul", { class: "list" }, d.consent.map((c) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/kandidaten/" + c.id }, ((c.first_name || "") + " " + c.last_name).trim())),
    h("span", { class: "badge " + (c.consent_until < d.today ? "bad" : "warn") }, h("span", { class: "dot" }), c.consent_until < d.today ? "abgelaufen " : "bis ", fmtDate(Date.parse(c.consent_until) / 1000)))))) : null;
  const recent = d.recent.length ? h("ul", { class: "list" }, d.recent.map((a) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/" + ({ kandidat: "kandidaten", auftrag: "auftraege", kunde: "kunden" }[a.entity]) + "/" + a.entity_id }, a.label || "?"),
      h("div", { class: "sub" }, a.text)), h("span", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(a.created))))) : h("div", { class: "empty" }, "Noch keine Aktivität.");
  return h("div", {},
    pageHead("Datenbank", "Kandidaten, Kunden und Suchaufträge von Unitpool.",
      can("staff") ? h("a", { class: "btn", href: "#/datenbank/auftraege/neu" }, icon("plus"), "Auftrag anlegen") : null,
      can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/kandidaten/neu" }, icon("plus"), "Kandidat anlegen") : null),
    h("div", { class: "rc-search" }, h("label", { for: "rc-search", class: "smart-l" }, "Suche in der Datenbank"), search, results),
    h("div", { class: "stats" }, stat(s.open_jobs, "Offene Aufträge", "#/datenbank/auftraege"), stat(s.active, "Aktive Kandidaten", "#/datenbank/kandidaten"),
      stat(s.in_process, "Beim Kunden, Interview oder Angebot", "#/datenbank/auftraege"), stat(s.placed_month, "Platziert in diesem Monat", "#/datenbank/kandidaten?status=platziert")),
    h("div", { class: "hub-grid" },
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Heiße Phase")), h("div", { class: "card flush" }, hot)),
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Offene Aufträge"), h("a", { href: "#/datenbank/auftraege" }, "Alle Aufträge")), h("div", { class: "card flush" }, jobsList))),
    h("div", { class: "hub-grid", style: { marginTop: "24px" } },
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Zuletzt passiert")), h("div", { class: "card flush" }, recent)),
      consent ? h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Datenschutz")), consent) : null));
}

// ---- Kandidaten: Liste
async function pageCandidates() {
  await rcMeta();
  const p = qsGet();
  const f = { q: p.get("q") || "", status: p.get("status") || "", skill: p.get("skill") || "", city: p.get("city") || "", sort: p.get("sort") || "updated" };
  const d = await api("GET", "/api/rc/candidates?" + new URLSearchParams(f).toString());
  const inp = (key, ph, label) => { const el = h("input", { type: key === "q" ? "search" : "text", value: f[key], placeholder: ph, "aria-label": label }); el.addEventListener("change", () => { f[key] = el.value.trim(); go(); }); return el; };
  const status = h("select", { "aria-label": "Status", onchange: (e) => { f.status = e.target.value; go(); } }, h("option", { value: "" }, "Alle außer Archiv"),
    Object.entries(RC.candidate_status).map(([k, v]) => h("option", { value: k, selected: f.status === k ? "" : null }, v)));
  const sort = h("select", { "aria-label": "Sortierung", onchange: (e) => { f.sort = e.target.value; go(); } },
    [["updated", "Zuletzt bearbeitet"], ["name", "Name"], ["created", "Neueste zuerst"]].map(([k, v]) => h("option", { value: k, selected: f.sort === k ? "" : null }, v)));
  const go = () => { setQs("#/datenbank/kandidaten", f); render(true); };
  const rows = d.candidates.map((c) => h("tr", { class: "click", tabindex: "0", onclick: () => { location.hash = "#/datenbank/kandidaten/" + c.id; },
    onkeydown: (e) => { if (e.key === "Enter") location.hash = "#/datenbank/kandidaten/" + c.id; } },
    h("td", {}, h("b", {}, c.name), h("div", { class: "small muted" }, [c.position, c.employer].filter(Boolean).join(" bei "))),
    h("td", {}, c.city || ""), h("td", {}, skillChips(c.skills, 3)),
    h("td", {}, statusBadge(RC.candidate_status, c.status, ["aktiv", "platziert"])),
    h("td", { class: "small muted" }, c.owner || ""), h("td", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(c.updated))));
  const filtered = f.q || f.status || f.skill || f.city;
  return h("div", {},
    pageHead("Kandidaten", d.candidates.length + (d.candidates.length === 200 ? "+" : "") + " Kandidaten" + (filtered ? " gefunden" : ""),
      can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/kandidaten/neu" }, icon("plus"), "Kandidat anlegen") : null),
    h("div", { class: "card flush" },
      h("div", { class: "toolbar filters" }, inp("q", "Name, Position, Firma, Notiz", "Suche"), inp("skill", "Skill, z. B. SAP", "Skill"), inp("city", "Ort", "Ort"), status, sort,
        filtered ? h("button", { class: "btn sm ghost", onclick: () => { f.q = f.status = f.skill = f.city = ""; go(); } }, "Filter zurücksetzen") : null),
      d.candidates.length ? h("div", { class: "scroll-x" }, h("table", {}, h("thead", {}, h("tr", {}, ["Name", "Ort", "Skills", "Status", "Betreuer", "Bearbeitet"].map((x) => h("th", {}, x)))), h("tbody", {}, rows)))
        : h("div", { class: "empty" }, h("b", {}, filtered ? "Keine Treffer" : "Noch keine Kandidaten"),
          h("div", {}, filtered ? "Passe die Filter an." : "Leg den ersten Kandidaten an oder lass Claude einen Lebenslauf erfassen."),
          filtered ? h("button", { class: "btn", style: { marginTop: "12px" }, onclick: () => { f.q = f.status = f.skill = f.city = ""; go(); } }, "Alle Filter löschen")
            : can("staff") ? h("a", { class: "btn primary", style: { marginTop: "12px" }, href: "#/datenbank/kandidaten/neu" }, "Kandidat anlegen") : null)));
}

// ---- Kandidat: Detail
async function pageCandidate(m) {
  await rcMeta();
  const c = await api("GET", "/api/rc/candidates/" + m[1]);
  const jobs = can("staff") ? (await api("GET", "/api/rc/jobs?status=offen")).jobs.filter((j) => !c.pipeline.some((p) => p.job_id === j.id)) : [];
  const addTo = jobs.length ? h("select", { "aria-label": "Zu Auftrag hinzufügen", onchange: async (e) => {
    if (!e.target.value) return;
    await act(() => api("POST", "/api/rc/jobs/" + e.target.value + "/pipeline", { candidate_id: c.id, stage: "identifiziert" }), "Zum Auftrag hinzugefügt"); render(true);
  } }, h("option", { value: "" }, "Zu Auftrag hinzufügen …"), jobs.map((j) => h("option", { value: j.id }, j.title + (j.company ? " (" + j.company + ")" : "")))) : null;
  const pipe = c.pipeline.length ? h("ul", { class: "list" }, c.pipeline.map((p) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/auftraege/" + p.job_id }, p.job_title), h("div", { class: "sub" }, (p.company || "") + ", seit " + fmtDate(p.updated))),
    can("staff") ? stageSelect(p.job_id, c.id, p.stage, c.name + " bei " + p.job_title) : stageBadge(p.stage))))
    : h("div", { class: "empty" }, "Noch keinem Auftrag zugeordnet.");
  const mailto = c.email ? h("a", { href: "mailto:" + c.email }, c.email) : null;
  const tel = c.phone ? h("a", { href: "tel:" + c.phone.replace(/[^\d+]/g, "") }, c.phone) : null;
  const consentWarn = c.consent_until && c.consent_until < dayKey(new Date()) ? h("div", { class: "warnline", style: { marginBottom: "16px" } }, h("span", { class: "dot" }),
    h("div", {}, "Die Einwilligung zur Speicherung ist am " + fmtDate(Date.parse(c.consent_until) / 1000) + " abgelaufen. Neu einholen oder Daten löschen.")) : null;
  return h("div", {},
    h("div", { class: "head" }, h("div", {}, h("div", { class: "crumbs" }, h("a", { href: "#/datenbank/kandidaten" }, "Kandidaten")),
      h("h1", {}, c.name), h("p", {}, [c.position, c.employer].filter(Boolean).join(" bei ") || "Keine Position angegeben", " ", statusBadge(RC.candidate_status, c.status, ["aktiv", "platziert"]))),
      h("div", { class: "row" }, addTo,
        can("staff") ? h("a", { class: "btn", href: "#/datenbank/kandidaten/" + c.id + "/bearbeiten" }, "Bearbeiten") : null,
        can("staff") ? h("a", { class: "btn", href: "/api/rc/candidates/" + c.id + "/export", download: "" }, "Auskunft exportieren") : null,
        can("admin") ? h("button", { class: "btn danger", onclick: async () => {
          if (!(await confirmDanger("Kandidat „" + c.name + "“ löschen?", "Profil, Pipeline, Notizen und Dokumente werden endgültig gelöscht (Datenschutz). Das lässt sich nicht rückgängig machen.", "Kandidat löschen"))) return;
          await act(() => api("DELETE", "/api/rc/candidates/" + c.id), "Gelöscht"); location.hash = "#/datenbank/kandidaten"; } }, "Löschen") : null)),
    consentWarn,
    h("div", { class: "grid g3" },
      h("div", { class: "stack" },
        h("div", { class: "card" }, h("h2", {}, "Profil"), dl([["E-Mail", mailto], ["Telefon", tel], ["Ort", c.city], ["LinkedIn / XING", c.linkedin ? h("a", { href: c.linkedin, target: "_blank", rel: "noopener noreferrer" }, "Profil öffnen") : null],
          ["Gehaltswunsch", euro(c.salary)], ["Kündigungsfrist", c.notice], ["Verfügbar ab", c.available ? fmtDate(Date.parse(c.available) / 1000) : null],
          ["Quelle", c.source], ["Betreuer", c.owner], ["Einwilligung bis", c.consent_until ? fmtDate(Date.parse(c.consent_until) / 1000) : "nicht erfasst"],
          ["Angelegt", fmtDate(c.created)]]),
          c.skills ? [h("h3", { style: { marginTop: "16px" } }, "Skills"), skillChips(c.skills)] : null,
          c.notes ? [h("h3", { style: { marginTop: "16px" } }, "Notizen"), h("p", { class: "prewrap" }, c.notes)] : null),
        h("div", { class: "card flush" }, h("h2", {}, "Aufträge und Phase"), pipe),
        h("div", { class: "card flush" }, h("h2", {}, "Dokumente"), filesBlock("kandidat", c.id, c.files))),
      h("div", { class: "card" }, h("h2", {}, "Verlauf"), activityBlock("kandidat", c.id, c.activities))));
}

function stageSelect(jobId, candId, stage, label) {
  return h("select", { class: "stage-select", "aria-label": "Phase " + label, onchange: async (e) => {
    try { await api("POST", "/api/rc/jobs/" + jobId + "/pipeline", { candidate_id: candId, stage: e.target.value }); toast("Phase: " + e.target.selectedOptions[0].text); render(true); }
    catch (ex) { toast(ex.message, true); e.target.value = stage; }
  } }, RC.stages.map(([k, v]) => h("option", { value: k, selected: k === stage ? "" : null }, v)));
}

// ---- Formulare (Kandidat, Auftrag, Kunde)
function formPage(title, sub, fields, onSave, cancelHref, extra) {
  const err = h("div", { class: "err", role: "alert" });
  const save = h("button", { type: "submit", class: "btn primary" }, "Speichern");
  const form = h("form", { class: "card form-card", onsubmit: async (e) => {
    e.preventDefault(); err.textContent = ""; save.disabled = true;
    try { await onSave(err); } catch (ex) { err.textContent = ex.message; }
    save.disabled = false;
  } }, fields, err, h("div", { class: "row", style: { marginTop: "8px" } }, save, h("a", { class: "btn ghost", href: cancelHref }, "Abbrechen"), extra || null));
  return h("div", {}, pageHead(title, sub), form);
}
const val = (inputs) => Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value]));

async function pageCandidateForm(m) {
  await rcMeta();
  const isNew = m[1] === "neu";
  const c = isNew ? {} : await api("GET", "/api/rc/candidates/" + m[1]);
  const t = (k, ph, attrs) => h("input", Object.assign({ type: "text", value: c[k] ?? "", placeholder: ph || "" }, attrs || {}));
  const i = {
    first_name: t("first_name", "", { autocomplete: "off" }), last_name: t("last_name", "", { required: true, autocomplete: "off" }),
    email: t("email", "name@beispiel.de", { type: "email" }), phone: t("phone", "+49 170 1234567"), city: t("city", "Köln"),
    position: t("position", "Steuerfachangestellte"), employer: t("employer", "Aktueller Arbeitgeber"),
    skills: h("textarea", { rows: 2, placeholder: "DATEV, Lohnbuchhaltung, Englisch" }, c.skills || ""),
    salary: t("salary", "55000", { inputmode: "numeric" }), notice: t("notice", "3 Monate zum Quartal"),
    available: h("input", { type: "date", value: c.available || "" }), source: h("select", {}, h("option", { value: "" }, "Keine Angabe"), RC.sources.map((s) => h("option", { value: s, selected: c.source === s ? "" : null }, s))),
    status: h("select", {}, Object.entries(RC.candidate_status).map(([k, v]) => h("option", { value: k, selected: (c.status || "aktiv") === k ? "" : null }, v))),
    owner_id: h("select", {}, RC.users.map((u) => h("option", { value: u.id, selected: (c.owner_id || ME.user.id) === u.id ? "" : null }, u.name))),
    consent_until: h("input", { type: "date", value: c.consent_until || "" }), linkedin: t("linkedin", "linkedin.com/in/…"),
    notes: h("textarea", { rows: 4, placeholder: "Wechselmotivation, Eindruck, Wünsche" }, c.notes || ""),
  };
  let force = false;
  return formPage(isNew ? "Kandidat anlegen" : c.name + " bearbeiten", isNew ? "Pflicht ist nur der Nachname. Doppelte Einträge erkennt die Datenbank." : "",
    [h("div", { class: "inline" }, field("Vorname", i.first_name), field("Nachname", i.last_name)),
      h("div", { class: "inline" }, field("E-Mail", i.email), field("Telefon", i.phone)),
      h("div", { class: "inline" }, field("Aktuelle Position", i.position), field("Arbeitgeber", i.employer)),
      h("div", { class: "inline" }, field("Ort", i.city), field("LinkedIn oder XING", i.linkedin)),
      field("Skills", i.skills, "Mit Komma trennen. Danach sucht das Matching."),
      h("div", { class: "inline3" }, field("Gehaltswunsch (€/Jahr)", i.salary), field("Kündigungsfrist", i.notice), field("Verfügbar ab", i.available)),
      h("div", { class: "inline3" }, field("Quelle", i.source), field("Status", i.status), field("Betreuer", i.owner_id)),
      field("Einwilligung zur Speicherung bis", i.consent_until, "Datenschutz: Bis wann darf Unitpool die Daten speichern? Die Übersicht warnt 30 Tage vorher."),
      field("Notizen", i.notes)],
    async (err) => {
      try {
        const r = await api(isNew ? "POST" : "PUT", "/api/rc/candidates" + (isNew ? "" : "/" + c.id), Object.assign(val(i), { force }));
        toast(isNew ? "Kandidat angelegt" : "Gespeichert"); location.hash = "#/datenbank/kandidaten/" + r.id;
      } catch (ex) {
        if (/schon vorhanden/.test(ex.message) && !force) { force = true; err.textContent = ex.message + " Prüf das. Nochmal „Speichern“ legt trotzdem an."; return; }
        throw ex;
      }
    }, isNew ? "#/datenbank/kandidaten" : "#/datenbank/kandidaten/" + c.id);
}

// ---- Aufträge
async function pageJobs() {
  await rcMeta();
  const p = qsGet();
  const f = { q: p.get("q") || "", status: p.get("status") || "offen" };
  const d = await api("GET", "/api/rc/jobs?" + new URLSearchParams(f).toString());
  const go = () => { setQs("#/datenbank/auftraege", f); render(true); };
  const q = h("input", { type: "search", value: f.q, placeholder: "Position, Kunde, Skill, Ort", "aria-label": "Suche", onchange: (e) => { f.q = e.target.value.trim(); go(); } });
  const status = h("select", { "aria-label": "Status", onchange: (e) => { f.status = e.target.value; go(); } },
    [["alle", "Alle"], ...Object.entries(RC.job_status)].map(([k, v]) => h("option", { value: k, selected: f.status === k ? "" : null }, v)));
  const rows = d.jobs.map((j) => h("tr", { class: "click", tabindex: "0", onclick: () => { location.hash = "#/datenbank/auftraege/" + j.id; }, onkeydown: (e) => { if (e.key === "Enter") location.hash = "#/datenbank/auftraege/" + j.id; } },
    h("td", {}, h("b", {}, j.title), h("div", { class: "small muted" }, j.company || "")), h("td", {}, j.city || ""),
    h("td", {}, statusBadge(RC.job_status, j.status, ["offen", "besetzt"])),
    h("td", { style: { fontVariantNumeric: "tabular-nums" } }, j.in_pipeline, j.hot ? h("span", { class: "small muted" }, " (" + j.hot + " beim Kunden)") : null),
    h("td", { class: "small muted" }, j.owner || ""), h("td", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(j.updated))));
  return h("div", {},
    pageHead("Aufträge", "Suchaufträge der Kunden mit Kandidaten-Pipeline.", can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/auftraege/neu" }, icon("plus"), "Auftrag anlegen") : null),
    h("div", { class: "card flush" }, h("div", { class: "toolbar filters" }, q, status),
      d.jobs.length ? h("div", { class: "scroll-x" }, h("table", {}, h("thead", {}, h("tr", {}, ["Position", "Ort", "Status", "Pipeline", "Betreuer", "Bearbeitet"].map((x) => h("th", {}, x)))), h("tbody", {}, rows)))
        : h("div", { class: "empty" }, h("b", {}, f.q || f.status !== "offen" ? "Keine Treffer" : "Keine offenen Aufträge"), h("div", {}, "Ein Auftrag gehört immer zu einem Kunden."),
          can("staff") ? h("a", { class: "btn primary", style: { marginTop: "12px" }, href: "#/datenbank/auftraege/neu" }, "Auftrag anlegen") : null)));
}

function interviewDraft(cand, job) {
  const now = new Date(); const day = addDays(now, 1);
  const draft = { title: "Interview: " + cand + " – " + job.title + (job.company ? " (" + job.company + ")" : ""), kind: "kunde", date: dayKey(day), endDate: dayKey(day),
    from: "10:00", to: "11:00", allDay: false, loc: job.company || "", people: [ME.user.id], vis: "team", note: "", remind: "15" };
  try { sessionStorage.setItem("unitpool-termin-neu", JSON.stringify(draft)); } catch (e) { /* egal */ }
  location.hash = "#/kalender/termin/neu?d=" + dayKey(day);
}

async function pageJob(m) {
  await rcMeta();
  const j = await api("GET", "/api/rc/jobs/" + m[1]);
  const board = h("div", { class: "board" }, RC.stages.map(([k, label]) => {
    const cards = j.pipeline.filter((p) => p.stage === k);
    return h("section", { class: "col col-" + k, "aria-label": label },
      h("div", { class: "col-h" }, h("span", {}, label), h("span", { class: "count" }, cards.length)),
      cards.map((p) => h("div", { class: "kcard" },
        h("a", { class: "title", href: "#/datenbank/kandidaten/" + p.candidate_id }, p.name),
        h("div", { class: "small muted" }, [p.position, p.city].filter(Boolean).join(", ")),
        can("staff") ? h("div", { class: "kcard-a" }, stageSelect(j.id, p.candidate_id, p.stage, p.name),
          p.stage === "interview" || p.stage === "vorgestellt" ? iconBtn("calendar", "Interview mit " + p.name + " planen", () => interviewDraft(p.name, j), "sm") : null,
          iconBtn("x", p.name + " aus dem Auftrag nehmen", async () => {
            if (!(await confirmDanger(p.name + " aus „" + j.title + "“ nehmen?", "Der Verlauf beim Kandidaten bleibt erhalten.", "Aus Auftrag nehmen"))) return;
            await act(() => api("DELETE", "/api/rc/jobs/" + j.id + "/pipeline/" + p.candidate_id), "Entfernt"); render(true); }, "sm tip-left")) : null)));
  }));
  const matches = j.matches.length ? h("ul", { class: "list" }, j.matches.map((c) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/kandidaten/" + c.id }, c.name),
      h("div", { class: "sub" }, [c.position, c.city].filter(Boolean).join(", "), c.skills_hit.length ? " · passt bei: " + c.skills_hit.join(", ") : "")),
    can("staff") ? h("button", { class: "btn sm", onclick: async () => { await act(() => api("POST", "/api/rc/jobs/" + j.id + "/pipeline", { candidate_id: c.id, stage: "identifiziert" }), c.name + " aufgenommen"); render(true); } }, "Aufnehmen") : null)))
    : h("div", { class: "empty" }, "Keine passenden Kandidaten gefunden. Skills beim Auftrag und bei den Kandidaten helfen dem Matching.");
  // Kandidat per Suche aufnehmen
  const pickResults = h("div", { class: "search-results" });
  let pt = null;
  const pick = h("input", { type: "search", placeholder: "Kandidat suchen und aufnehmen", "aria-label": "Kandidat suchen", autocomplete: "off", oninput: () => { clearTimeout(pt); pt = setTimeout(async () => {
    if (pick.value.trim().length < 2) { pickResults.replaceChildren(); return; }
    const r = await api("GET", "/api/rc/candidates?q=" + encodeURIComponent(pick.value));
    pickResults.replaceChildren(...r.candidates.slice(0, 6).map((c) => h("button", { type: "button", class: "sr", onclick: async () => {
      await act(() => api("POST", "/api/rc/jobs/" + j.id + "/pipeline", { candidate_id: c.id, stage: "identifiziert" }), c.name + " aufgenommen"); render(true); } },
      h("b", {}, c.name), h("span", { class: "muted" }, [c.position, c.city].filter(Boolean).join(", ")))));
  }, 200); } });
  const salary = j.salary_min || j.salary_max ? [euro(j.salary_min), euro(j.salary_max)].filter(Boolean).join(" bis ") : null;
  return h("div", {},
    h("div", { class: "head" }, h("div", {}, h("div", { class: "crumbs" }, h("a", { href: "#/datenbank/auftraege" }, "Aufträge")),
      h("h1", {}, j.title), h("p", {}, h("a", { href: "#/datenbank/kunden/" + j.company_id }, j.company || ""), j.city ? ", " + j.city : "", " ", statusBadge(RC.job_status, j.status, ["offen", "besetzt"]))),
      h("div", { class: "row" }, can("staff") ? h("a", { class: "btn", href: "#/datenbank/auftraege/" + j.id + "/bearbeiten" }, "Bearbeiten") : null,
        can("admin") ? h("button", { class: "btn danger", onclick: async () => {
          if (!(await confirmDanger("Auftrag „" + j.title + "“ löschen?", "Pipeline und Verlauf dieses Auftrags werden gelöscht. Die Kandidaten bleiben erhalten.", "Auftrag löschen"))) return;
          await act(() => api("DELETE", "/api/rc/jobs/" + j.id), "Gelöscht"); location.hash = "#/datenbank/auftraege"; } }, "Löschen") : null)),
    h("div", { class: "sec-h" }, h("h2", {}, "Pipeline"), can("staff") ? h("div", { class: "pick-wrap" }, pick, pickResults) : null),
    board,
    h("div", { class: "grid g3", style: { marginTop: "24px" } },
      h("div", { class: "stack" },
        h("div", { class: "card flush" }, h("h2", {}, "Passende Kandidaten"), matches),
        h("div", { class: "card" }, h("h2", {}, "Verlauf"), activityBlock("auftrag", j.id, j.activities))),
      h("div", { class: "card" }, h("h2", {}, "Details"), dl([["Ansprechpartner", j.contact ? [j.contact, j.contact_email ? h("div", {}, h("a", { href: "mailto:" + j.contact_email }, j.contact_email)) : null, j.contact_phone ? h("div", {}, j.contact_phone) : null] : null],
        ["Gehalt", salary], ["Honorar", j.fee_percent != null ? String(j.fee_percent).replace(".", ",") + " % vom Jahresgehalt" : null], ["Start", j.start_date ? fmtDate(Date.parse(j.start_date) / 1000) : null],
        ["Betreuer", j.owner], ["Angelegt", fmtDate(j.created)]]),
        j.skills ? [h("h3", { style: { marginTop: "16px" } }, "Gesuchte Skills"), skillChips(j.skills)] : null,
        j.description ? [h("h3", { style: { marginTop: "16px" } }, "Beschreibung"), h("p", { class: "prewrap" }, j.description)] : null)));
}

async function pageJobForm(m) {
  await rcMeta(true);
  const isNew = m[1] === "neu";
  const j = isNew ? { company_id: Number(qsGet().get("kunde")) || null } : await api("GET", "/api/rc/jobs/" + m[1]);
  if (!RC.companies.length) return h("div", {}, pageHead("Auftrag anlegen", ""), h("div", { class: "card" }, h("div", { class: "empty" }, h("b", {}, "Zuerst einen Kunden anlegen"),
    h("div", {}, "Jeder Auftrag gehört zu einem Kunden."), h("a", { class: "btn primary", style: { marginTop: "12px" }, href: "#/datenbank/kunden/neu" }, "Kunde anlegen"))));
  const t = (k, ph, attrs) => h("input", Object.assign({ type: "text", value: j[k] ?? "", placeholder: ph || "" }, attrs || {}));
  const contact = h("select", {}, h("option", { value: "" }, "Keiner"));
  const loadContacts = async (cid) => {
    const d = cid ? await api("GET", "/api/rc/companies/" + cid) : { contacts: [] };
    contact.replaceChildren(h("option", { value: "" }, "Keiner"), ...d.contacts.map((k) => h("option", { value: k.id, selected: j.contact_id === k.id ? "" : null }, k.name + (k.position ? ", " + k.position : ""))));
  };
  const company = h("select", { required: true, onchange: (e) => loadContacts(e.target.value) }, h("option", { value: "" }, "Kunde wählen"),
    RC.companies.map((c) => h("option", { value: c.id, selected: j.company_id === c.id ? "" : null }, c.name)));
  if (j.company_id) await loadContacts(j.company_id);
  const i = {
    company_id: company, contact_id: contact, title: t("title", "Steuerfachangestellte (m/w/d)", { required: true }), city: t("city", "Köln"),
    skills: h("textarea", { rows: 2, placeholder: "DATEV, Lohnbuchhaltung" }, j.skills || ""), salary_min: t("salary_min", "45000"), salary_max: t("salary_max", "55000"),
    fee_percent: t("fee_percent", "25"), start_date: h("input", { type: "date", value: j.start_date || "" }),
    status: h("select", {}, Object.entries(RC.job_status).map(([k, v]) => h("option", { value: k, selected: (j.status || "offen") === k ? "" : null }, v))),
    owner_id: h("select", {}, RC.users.map((u) => h("option", { value: u.id, selected: (j.owner_id || ME.user.id) === u.id ? "" : null }, u.name))),
    description: h("textarea", { rows: 6, placeholder: "Aufgaben, Anforderungen, Benefits" }, j.description || ""),
  };
  return formPage(isNew ? "Auftrag anlegen" : "Auftrag bearbeiten", "",
    [h("div", { class: "inline" }, field("Kunde", company), field("Ansprechpartner", contact)),
      h("div", { class: "inline" }, field("Position", i.title), field("Ort", i.city)),
      field("Gesuchte Skills", i.skills, "Mit Komma trennen. Danach sucht das Matching passende Kandidaten."),
      h("div", { class: "inline3" }, field("Gehalt von (€)", i.salary_min), field("Gehalt bis (€)", i.salary_max), field("Honorar (% Jahresgehalt)", i.fee_percent)),
      h("div", { class: "inline3" }, field("Start", i.start_date), field("Status", i.status), field("Betreuer", i.owner_id)),
      field("Beschreibung", i.description)],
    async () => { const r = await api(isNew ? "POST" : "PUT", "/api/rc/jobs" + (isNew ? "" : "/" + j.id), val(i)); toast(isNew ? "Auftrag angelegt" : "Gespeichert"); location.hash = "#/datenbank/auftraege/" + r.id; },
    isNew ? "#/datenbank/auftraege" : "#/datenbank/auftraege/" + j.id);
}

// ---- Kunden
async function pageCompanies() {
  await rcMeta();
  const p = qsGet();
  const f = { q: p.get("q") || "", status: p.get("status") || "" };
  const d = await api("GET", "/api/rc/companies?" + new URLSearchParams(f).toString());
  const go = () => { setQs("#/datenbank/kunden", f); render(true); };
  const q = h("input", { type: "search", value: f.q, placeholder: "Firma, Ort, Branche", "aria-label": "Suche", onchange: (e) => { f.q = e.target.value.trim(); go(); } });
  const status = h("select", { "aria-label": "Status", onchange: (e) => { f.status = e.target.value; go(); } }, h("option", { value: "" }, "Alle"),
    Object.entries(RC.company_status).map(([k, v]) => h("option", { value: k, selected: f.status === k ? "" : null }, v)));
  const rows = d.companies.map((c) => h("tr", { class: "click", tabindex: "0", onclick: () => { location.hash = "#/datenbank/kunden/" + c.id; }, onkeydown: (e) => { if (e.key === "Enter") location.hash = "#/datenbank/kunden/" + c.id; } },
    h("td", {}, h("b", {}, c.name), h("div", { class: "small muted" }, c.industry || "")), h("td", {}, c.city || ""),
    h("td", {}, statusBadge(RC.company_status, c.status, ["kunde"])), h("td", {}, c.open_jobs), h("td", {}, c.contacts), h("td", { class: "small muted" }, c.owner || "")));
  return h("div", {},
    pageHead("Kunden", "Firmen, für die Unitpool sucht, mit Ansprechpartnern.", can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/kunden/neu" }, icon("plus"), "Kunde anlegen") : null),
    h("div", { class: "card flush" }, h("div", { class: "toolbar filters" }, q, status),
      d.companies.length ? h("div", { class: "scroll-x" }, h("table", {}, h("thead", {}, h("tr", {}, ["Firma", "Ort", "Status", "Offene Aufträge", "Ansprechpartner", "Betreuer"].map((x) => h("th", {}, x)))), h("tbody", {}, rows)))
        : h("div", { class: "empty" }, h("b", {}, f.q || f.status ? "Keine Treffer" : "Noch keine Kunden"), h("div", {}, "Kunden sind die Firmen, für die gesucht wird."),
          can("staff") ? h("a", { class: "btn primary", style: { marginTop: "12px" }, href: "#/datenbank/kunden/neu" }, "Kunde anlegen") : null)));
}

function contactPanel(companyId, k, onDone) {
  const t = (key, ph, attrs) => h("input", Object.assign({ type: "text", value: (k && k[key]) || "", placeholder: ph }, attrs || {}));
  const i = { name: t("name", "Maria Schulz", { required: true }), position: t("position", "Leitung Personal"), email: t("email", "m.schulz@firma.de", { type: "email" }), phone: t("phone", "+49 221 123456"),
    notes: h("textarea", { rows: 3 }, (k && k.notes) || "") };
  const err = h("div", { class: "err", role: "alert" });
  const save = h("button", { type: "button", class: "btn primary", onclick: async () => {
    err.textContent = "";
    try { await api(k ? "PUT" : "POST", "/api/rc/contacts" + (k ? "/" + k.id : ""), Object.assign(val(i), { company_id: companyId })); dlg.close(); toast("Gespeichert"); onDone(); }
    catch (ex) { err.textContent = ex.message; }
  } }, "Speichern");
  const dlg = openDialog(k ? "Ansprechpartner bearbeiten" : "Ansprechpartner hinzufügen", [field("Name", i.name), field("Position", i.position), field("E-Mail", i.email), field("Telefon", i.phone), field("Notiz", i.notes), err], [save]);
  i.name.focus();
}

async function pageCompany(m) {
  await rcMeta();
  const c = await api("GET", "/api/rc/companies/" + m[1]);
  const contacts = c.contacts.length ? h("ul", { class: "list" }, c.contacts.map((k) => h("li", {},
    h("div", { class: "grow" }, h("b", { class: "title" }, k.name), h("div", { class: "sub" }, [k.position, k.email, k.phone].filter(Boolean).join(", "))),
    k.email ? h("a", { class: "btn sm ghost", href: "mailto:" + k.email }, "Mail") : null,
    can("staff") ? h("button", { class: "btn sm ghost", onclick: () => contactPanel(c.id, k, () => render(true)) }, "Bearbeiten") : null)))
    : h("div", { class: "empty" }, "Noch keine Ansprechpartner.");
  const jobs = c.jobs.length ? h("ul", { class: "list" }, c.jobs.map((j) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/auftraege/" + j.id }, j.title), h("div", { class: "sub" }, j.in_pipeline + " in Pipeline")),
    statusBadge(RC.job_status, j.status, ["offen", "besetzt"])))) : h("div", { class: "empty" }, "Noch keine Aufträge.");
  return h("div", {},
    h("div", { class: "head" }, h("div", {}, h("div", { class: "crumbs" }, h("a", { href: "#/datenbank/kunden" }, "Kunden")),
      h("h1", {}, c.name), h("p", {}, [c.industry, c.city].filter(Boolean).join(", "), " ", statusBadge(RC.company_status, c.status, ["kunde"]))),
      h("div", { class: "row" },
        can("staff") ? h("a", { class: "btn", href: "#/datenbank/auftraege/neu?kunde=" + c.id }, icon("plus"), "Auftrag") : null,
        can("staff") ? h("a", { class: "btn", href: "#/datenbank/kunden/" + c.id + "/bearbeiten" }, "Bearbeiten") : null,
        can("admin") ? h("button", { class: "btn danger", onclick: async () => {
          if (!(await confirmDanger("Kunde „" + c.name + "“ löschen?", "Ansprechpartner und Verlauf werden gelöscht. Geht nur, wenn der Kunde keine Aufträge mehr hat.", "Kunde löschen"))) return;
          await act(() => api("DELETE", "/api/rc/companies/" + c.id), "Gelöscht"); location.hash = "#/datenbank/kunden"; } }, "Löschen") : null)),
    h("div", { class: "grid g3" },
      h("div", { class: "stack" },
        h("div", { class: "card flush" }, h("div", { class: "card-h" }, h("h2", {}, "Ansprechpartner"), can("staff") ? h("button", { class: "btn sm", onclick: () => contactPanel(c.id, null, () => render(true)) }, icon("plus"), "Hinzufügen") : null), contacts),
        h("div", { class: "card flush" }, h("h2", {}, "Aufträge"), jobs),
        h("div", { class: "card" }, h("h2", {}, "Verlauf"), activityBlock("kunde", c.id, c.activities))),
      h("div", { class: "card" }, h("h2", {}, "Details"), dl([["Telefon", c.phone], ["Webseite", c.website ? h("a", { href: c.website, target: "_blank", rel: "noopener noreferrer" }, c.website.replace(/^https?:\/\//, "")) : null],
        ["Betreuer", c.owner], ["Kunde seit", fmtDate(c.created)]]), c.notes ? [h("h3", { style: { marginTop: "16px" } }, "Notizen"), h("p", { class: "prewrap" }, c.notes)] : null)));
}

async function pageCompanyForm(m) {
  await rcMeta();
  const isNew = m[1] === "neu";
  const c = isNew ? {} : await api("GET", "/api/rc/companies/" + m[1]);
  const t = (k, ph, attrs) => h("input", Object.assign({ type: "text", value: c[k] ?? "", placeholder: ph || "" }, attrs || {}));
  const i = { name: t("name", "Müller Steuerberatung GmbH", { required: true }), industry: t("industry", "Steuerberatung"), city: t("city", "Köln"),
    website: t("website", "www.firma.de"), phone: t("phone", "+49 221 123456"),
    status: h("select", {}, Object.entries(RC.company_status).map(([k, v]) => h("option", { value: k, selected: (c.status || "kunde") === k ? "" : null }, v))),
    owner_id: h("select", {}, RC.users.map((u) => h("option", { value: u.id, selected: (c.owner_id || ME.user.id) === u.id ? "" : null }, u.name))),
    notes: h("textarea", { rows: 4 }, c.notes || "") };
  return formPage(isNew ? "Kunde anlegen" : c.name + " bearbeiten", "",
    [field("Firma", i.name), h("div", { class: "inline" }, field("Branche", i.industry), field("Ort", i.city)),
      h("div", { class: "inline" }, field("Webseite", i.website), field("Telefon", i.phone)),
      h("div", { class: "inline" }, field("Status", i.status), field("Betreuer", i.owner_id)), field("Notizen", i.notes)],
    async () => { const r = await api(isNew ? "POST" : "PUT", "/api/rc/companies" + (isNew ? "" : "/" + c.id), val(i)); await rcMeta(true); toast(isNew ? "Kunde angelegt" : "Gespeichert"); location.hash = "#/datenbank/kunden/" + r.id; },
    isNew ? "#/datenbank/kunden" : "#/datenbank/kunden/" + c.id);
}

// ------------------------------------------------------------ Rechte je Rolle (Admin und Dev)
async function pageRights() {
  const d = await api("GET", "/api/rights");
  const roles = ["admin", "staff", "viewer", "gast"];
  const state = Object.fromEntries(roles.map((r) => [r, new Set(d.rights[r] || [])]));
  const editable = new Set(d.editable);
  const fixed = new Set(d.fixed.admin);
  const groups = [...new Set(d.perms.map((p) => p.group))];
  const err = h("div", { class: "err", role: "alert" });
  const save = h("button", { class: "btn primary", disabled: !editable.size || null, onclick: async () => {
    err.textContent = ""; save.disabled = true;
    try {
      await api("PUT", "/api/rights", { rights: Object.fromEntries([...editable].map((r) => [r, [...state[r]]])) });
      ME = await api("GET", "/api/me"); toast("Rechte gespeichert"); render(true);
    } catch (e) { err.textContent = e.message; save.disabled = false; }
  } }, "Rechte speichern");
  const cell = (role, p) => {
    const locked = !editable.has(role) || (role === "admin" && fixed.has(p.key));
    const box = h("input", { type: "checkbox", checked: state[role].has(p.key), disabled: locked || null,
      "aria-label": d.roles[role] + ": " + p.label, onchange: (e) => { e.target.checked ? state[role].add(p.key) : state[role].delete(p.key); } });
    return h("td", { class: "rc-cell" }, box);
  };
  const table = h("table", { class: "rights" },
    h("thead", {}, h("tr", {}, h("th", {}, "Recht"), roles.map((r) => h("th", { class: "rc-cell" }, d.roles[r])), h("th", { class: "rc-cell" }, d.roles.dev))),
    h("tbody", {}, groups.map((g) => [h("tr", { class: "grp" }, h("td", { colspan: roles.length + 2 }, g)),
      d.perms.filter((p) => p.group === g).map((p) => h("tr", {}, h("td", {}, p.label), roles.map((r) => cell(r, p)),
        h("td", { class: "rc-cell" }, h("input", { type: "checkbox", checked: true, disabled: true, "aria-label": "Entwickler: " + p.label }))))])));
  return h("div", {},
    pageHead("Rechte", "Was jede Rolle darf. Gilt sofort für alle Zugänge dieser Rolle.", editable.size ? save : null),
    h("div", { class: "card flush" }, h("div", { class: "scroll-x" }, table)), err,
    h("p", { class: "small muted", style: { marginTop: "12px" } },
      ME.user.role === "dev" ? "Als Entwickler änderst du alle Rollen. Admins behalten immer „Team verwalten“ und „Rechte verwalten“."
        : "Admins ändern Mitarbeiter, Leser und Gast. Die Rechte der Admin-Rolle ändert nur ein Entwickler. Entwickler haben immer alles."));
}

// ------------------------------------------------------------ Router
const ROUTES = [
  [/^#?\/?$/, pageHub, "#/", "hub"],
  [/^#\/chat(?:\/(\w+))?$/, pageChat, "#/chat", "chat"],
  [/^#\/mail$/, pageOverview, "#/mail", "mail"],
  [/^#\/mail\/routinen$/, pageRoutines, "#/mail/routinen", "mail"],
  [/^#\/mail\/routinen\/neu/, () => pageRoutineForm(null), "#/mail/routinen", "mail"],
  [/^#\/mail\/routinen\/(\d+)\/bearbeiten$/, (m) => pageRoutineForm(Number(m[1])), "#/mail/routinen", "mail"],
  [/^#\/mail\/routinen\/(\d+)$/, (m) => pageRoutineDetail(Number(m[1])), "#/mail/routinen", "mail"],
  [/^#\/mail\/freigaben$/, pageOutbox, "#/mail/freigaben", "mail"],
  [/^#\/mail\/laeufe$/, pageRuns, "#/mail/laeufe", "mail"],
  [/^#\/mail\/laeufe\/(\d+)$/, (m) => pageRunDetail(Number(m[1])), "#/mail/laeufe", "mail"],
  [/^#\/mail\/vorlagen$/, pageTemplates, "#/mail/vorlagen", "mail"],
  [/^#\/mail\/vorlagen\/neu$/, () => pageTemplateForm(null), "#/mail/vorlagen", "mail"],
  [/^#\/mail\/vorlagen\/(\d+)$/, (m) => pageTemplateForm(Number(m[1])), "#/mail/vorlagen", "mail"],
  [/^#\/mail\/kontakte$/, pageContacts, "#/mail/kontakte", "mail"],
  [/^#\/datenbank$/, pageDatabase, "#/datenbank", "db"],
  [/^#\/datenbank\/kandidaten$/, pageCandidates, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/kandidaten\/(neu)$/, pageCandidateForm, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/kandidaten\/(\d+)\/bearbeiten$/, pageCandidateForm, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/kandidaten\/(\d+)$/, pageCandidate, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/auftraege$/, pageJobs, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/auftraege\/(neu)$/, pageJobForm, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/auftraege\/(\d+)\/bearbeiten$/, pageJobForm, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/auftraege\/(\d+)$/, pageJob, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/kunden$/, pageCompanies, "#/datenbank/kunden", "db"],
  [/^#\/datenbank\/kunden\/(neu)$/, pageCompanyForm, "#/datenbank/kunden", "db"],
  [/^#\/datenbank\/kunden\/(\d+)\/bearbeiten$/, pageCompanyForm, "#/datenbank/kunden", "db"],
  [/^#\/datenbank\/kunden\/(\d+)$/, pageCompany, "#/datenbank/kunden", "db"],
  [/^#\/kalender$/, pageCalendar, "#/kalender", "cal"],
  [/^#\/kalender\/termin\/(neu|\d+)$/, pageEventForm, "#/kalender", "cal"],
  [/^#\/team$/, pageTeam, "#/team", "admin"],
  [/^#\/rechte$/, pageRights, "#/rechte", "admin"],
  [/^#\/protokoll$/, pageAudit, "#/protokoll", "admin"],
  [/^#\/einstellungen$/, pageSettings, "#/einstellungen", "admin"],
];
const OLD = /^#\/(routinen|freigaben|laeufe|vorlagen|kontakte)(.*)$/;   // Adressen aus Version 0.4

let renderSeq = 0;
const loadbar = document.body.appendChild(h("div", { class: "loadbar", "aria-hidden": "true" }));
async function render(quiet) {
  const seq = ++renderSeq;
  const slow = quiet ? null : setTimeout(() => loadbar.classList.add("on"), 150);
  try { await renderInner(quiet, seq); } finally { clearTimeout(slow); if (seq === renderSeq) loadbar.classList.remove("on"); }
}
async function renderInner(quiet, seq) {
  if (!quiet) { clearInterval(refreshTimer); stopChatPoll(); }
  if (!ME || !ME.user) {
    clearInterval(refreshTimer); stopChatPoll();
    root.replaceChildren(authPage(ME && ME.needs_setup ? "setup" : location.hash.startsWith("#/code") ? "redeem" : location.hash.startsWith("#/admin") ? "admin" : "login"));
    const first = root.querySelector("input"); if (first) first.focus();
    return;
  }
  const old = location.hash.match(OLD);
  if (old) { location.replace("#/mail/" + old[1] + old[2]); return; }
  const hash = location.hash.split("?")[0];
  const hit = ROUTES.map(([rx, fn, nav, app]) => [hash.match(rx), fn, nav, app]).find((x) => x[0]);
  const [m, fn, nav, app] = hit || [null, pageHub, "#/", "hub"];
  CUR_APP = app;
  let content;
  try { content = await fn(m); } catch (e) { content = h("div", { class: "card" }, h("div", { class: "err" }, e.message)); }
  if (seq !== renderSeq) return;
  const scroll = window.scrollY;
  root.replaceChildren(shell(content, nav, app));
  if (quiet) window.scrollTo(0, scroll);
}

async function boot() {
  try { ME = await api("GET", "/api/me"); } catch (e) { ME = null; }
  if (ME && ME.user) startNotifications(); else clearInterval(notifTimer);
  document.title = (ME && ME.company ? ME.company : "Unitpool") + " Umgebung";
  await render();
}

window.addEventListener("hashchange", () => render());
boot();
