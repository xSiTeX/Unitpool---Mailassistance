/* Unitpool-Umgebung – Rahmen: Kopfleiste mit Tabs, Dialoge, Glocke, Datum, Abmelden, Not-Aus. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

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
  mail: [["#/mail", "Übersicht", "viewer"], ["#/mail/posteingang", "Posteingang", "viewer"], ["#/mail/routinen", "Routinen", "viewer"], ["#/mail/freigaben", "Freigaben", "viewer"],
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


async function logout() { await api("POST", "/api/logout"); ME = null; location.hash = "#/"; render(); }

async function toggleKill(on) {
  if (on && !(await confirmDanger("Not-Aus aktivieren?", "Alle Routinen und jeder Mail-Versand halten sofort an, bis ein Admin den Not-Aus löst.", "Not-Aus aktivieren"))) return;
  await act(() => api("POST", "/api/killswitch", { on }), on ? "Not-Aus aktiviert" : "Not-Aus gelöst");
  await boot();
}
