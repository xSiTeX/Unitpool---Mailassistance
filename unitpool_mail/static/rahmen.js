/* Unitpool-Umgebung – Rahmen: Seitenleiste, Kopfleiste, Dialoge, Glocke, Datum, Abmelden, Not-Aus. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

// ------------------------------------------------------------ Rahmen: Umgebung mit Tabs
const APPS = [
  { id: "hub", short: "Start", label: "Start", icon: "grid", href: "#/", role: "viewer", desc: "Überblick über alles" },
  { id: "mail", perm: "mail", short: "Mail", label: "Mail-Assistant", icon: "mail", href: "#/mail", role: "viewer", desc: "Routinen, Erinnerungen und Freigaben" },
  { id: "chat", perm: "chat", short: "Chat", label: "Chat", icon: "chat", href: "#/chat", role: "viewer", desc: "Kanäle, Gruppen, Dateien und Claude" },
  { id: "db", perm: "datenbank", short: "Daten", label: "Datenbank", icon: "database", href: "#/datenbank", role: "viewer", desc: "Kandidaten, Kunden und Aufträge" },
  { id: "cal", perm: "kalender", short: "Kalender", label: "Kalender", icon: "calendar", href: "#/kalender", role: "viewer", desc: "Termine für dich und das Team" },
  { id: "admin", short: "Mehr", label: "Verwaltung", icon: "gear", href: "#/einstellungen", role: "viewer", desc: "Team, Zugänge, Protokoll, Einstellungen", hidden: true },   // nur über das Konto-Menü
];
const SUBNAV = {
  mail: [["#/mail", "Übersicht", "viewer"], ["#/mail/routinen", "Routinen", "viewer"], ["#/mail/werkstatt", "Werkstatt", "viewer"], ["#/mail/freigaben", "Freigaben", "viewer"],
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

// Seitenleiste links (aufklappbare Bereiche, einklappbar zur Symbolleiste), Kopfzeile mit Pfad und Knöpfen rechts.
// Handy (≤ 760px): Seitenleiste aus, Bereiche als Leiste unten wie bisher.
const NAV_KEY = "unitpool-nav";
function navState() { try { return JSON.parse(localStorage.getItem(NAV_KEY) || "{}") || {}; } catch (e) { return {}; } }
function saveNav(s) { try { localStorage.setItem(NAV_KEY, JSON.stringify(s)); } catch (e) { /* ohne Speicher gilt es bis zum Neuladen */ } }
const NARROW = window.matchMedia("(max-width: 1100px)");
NARROW.addEventListener("change", () => { if (ME && ME.user) render(true); });

function sidebar(active, app) {
  const st = navState();
  const mini = !!st.collapsed || NARROW.matches || active === "#/mail/posteingang";   // Posteingang: schmale Leiste wie in Outlook
  const groups = APPS.filter((a) => !a.hidden && (!a.perm || perm(a.perm))).map((a) => {
    const subs = (SUBNAV[a.id] || []).filter((n) => n[2] === "viewer" || perm(n[2]));
    const open = subs.length > 0 && (st.open && a.id in st.open ? !!st.open[a.id] : a.id === app);
    const list = subs.length ? h("ul", { class: "nav-sub", hidden: !open || mini }, subs.map(([href, label]) => h("li", {},
      h("a", { href, class: active === href ? "on" : null, "aria-current": active === href ? "page" : null }, h("span", { class: "grow clip" }, label),
        href === "#/mail/freigaben" ? countBadge(ME.pending, "offen") : href === "#/mail/posteingang" ? countBadge(ME.inbox_new, "neu") : null)))) : null;
    const tog = subs.length && !mini ? h("button", { type: "button", class: "nav-tog", "aria-expanded": open ? "true" : "false", "aria-label": a.label + (open ? " zuklappen" : " aufklappen"),
      onclick: () => {
        const s = navState(); s.open = s.open || {};
        const now = list.hidden; s.open[a.id] = now; saveNav(s);
        list.hidden = !now; tog.setAttribute("aria-expanded", now ? "true" : "false"); tog.setAttribute("aria-label", a.label + (now ? " zuklappen" : " aufklappen"));
      } }, icon("chevd")) : null;
    return h("div", { class: "nav-group" + (a.id === app ? " on" : "") },
      h("div", { class: "nav-row" },
        h("a", { href: a.href, class: "nav-link", "data-tip": mini ? a.label : null, "aria-label": mini ? a.label : null, "aria-current": a.id === app && !subs.length ? "page" : null },
          icon(a.icon), h("span", { class: "nav-lbl" }, a.label), appCount(a.id)), tog), list);
  });
  const toggle = NARROW.matches || active === "#/mail/posteingang" ? null : iconBtn("panel", mini ? "Seitenleiste ausklappen" : "Seitenleiste einklappen",
    () => { const s = navState(); s.collapsed = !mini; saveNav(s); render(true); }, "sm side-toggle" + (mini ? "" : " tip-left"));
  return h("aside", { class: "side" + (mini ? " mini" : "") },
    h("div", { class: "side-h" },
      h("a", { href: "#/", class: "brand", "aria-label": "Zur Startseite" }, mini ? h("img", { src: "/static/icon.svg", alt: "Unitpool", class: "logo-mark", width: 22, height: 22 })
        : h("img", { src: "/static/logo.png", alt: "Unitpool", class: "logo", width: 110, height: 23 })), toggle),
    h("nav", { class: "side-nav", "aria-label": "Bereiche" }, groups),
    h("div", { class: "side-f" }, accountButton(mini ? "mini" : "full")));
}

// ------------------------------------------------------------ Aufklapp-Menü (gleiches Aussehen wie das Konto-Menü)
// items: [{icon, label, onclick, on}] | "sep" | {title}. Pfeiltasten, Esc, Klick daneben schließt; Fokus zurück auf den Knopf.
function openMenu(anchor, items, opts) {
  opts = opts || {};
  closeMenu();
  const menu = h("div", { class: "menu pop", role: "menu", "aria-label": opts.label || "Menü" }, items.filter(Boolean).map((it) =>
    it === "sep" ? h("div", { class: "menu-sep", role: "separator" })
      : it.title ? h("div", { class: "menu-title" }, it.title)
        : h("button", { type: "button", role: "menuitem", class: "menu-item" + (it.on ? " on" : ""), onclick: () => { closeMenu(true); it.onclick(); } },
          it.icon ? icon(it.icon) : h("span", { class: "menu-ic" }), h("span", { class: "grow clip" }, it.label), it.on ? icon("check") : null)));
  document.body.append(menu);
  const r = anchor.getBoundingClientRect(), w = menu.offsetWidth, hgt = menu.offsetHeight;
  menu.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
  menu.style.top = (r.bottom + 6 + hgt > innerHeight ? Math.max(8, r.top - hgt - 6) : r.bottom + 6) + "px";
  anchor.setAttribute("aria-expanded", "true");
  const list = () => [...menu.querySelectorAll("[role^=menuitem]")];
  (list()[0] || menu).focus();
  menu.addEventListener("keydown", (e) => {
    const l = list(), i = l.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); closeMenu(true); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); l[(i + (e.key === "ArrowDown" ? 1 : -1) + l.length) % l.length].focus(); }
    else if (e.key === "Tab") closeMenu();
  });
  const onDown = (e) => { if (!menu.contains(e.target) && !anchor.contains(e.target)) closeMenu(); };
  document.addEventListener("mousedown", onDown, true);
  menuCleanup = (focusBack) => {
    document.removeEventListener("mousedown", onDown, true);
    anchor.setAttribute("aria-expanded", "false");
    if (focusBack && anchor.isConnected) anchor.focus();
  };
}

// ------------------------------------------------------------ Konto-Menü (Klick auf den eigenen Namen)
function initials() { return (ME.user.name || "?").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase(); }
function accountButton(kind) {
  const label = "Konto und Einstellungen (" + ME.user.name + ")";
  const b = h("button", { type: "button", class: "me-btn " + kind, "aria-haspopup": "menu", "aria-expanded": "false",
    "aria-label": kind === "full" ? null : label, "data-tip": kind === "mini" ? label : null,
    onclick: () => (document.querySelector(".menu") ? closeMenu() : openAccountMenu(b, kind)) },
    h("span", { class: "avatar", "aria-hidden": "true" }, initials()),
    kind === "full" ? [h("span", { class: "grow side-me" }, h("span", { class: "clip" }, ME.user.name), h("span", { class: "small muted clip" }, ROLE[ME.user.role] || "")),
      icon("chevud")] : null);
  return b;
}
let menuCleanup = null;
function closeMenu(focusBack) {
  const m = document.querySelector(".menu");
  if (!m) return;
  m.remove();
  if (menuCleanup) menuCleanup(focusBack);
  menuCleanup = null;
}
function openAccountMenu(anchor, kind) {
  closeMenu();
  const go = (href) => () => { closeMenu(); location.hash = href; };
  const item = (ic, label, onclick, cls) => h("button", { type: "button", role: "menuitem", class: "menu-item " + (cls || ""), onclick }, icon(ic), h("span", { class: "grow" }, label));
  const cur = getTheme();
  const themes = h("div", { class: "menu-theme", role: "group", "aria-label": "Design" }, Object.entries(THEMES).map(([k, [label, ic]]) =>
    h("button", { type: "button", role: "menuitemradio", "aria-checked": cur === k ? "true" : "false", class: cur === k ? "on" : null,
      "aria-label": label, title: label.replace("Design: ", ""), onclick: () => { setTheme(k); closeMenu(); render(true); } }, icon(ic))));
  const menu = h("div", { class: "menu " + kind, role: "menu", "aria-label": "Konto" },
    h("div", { class: "menu-h" }, h("div", { class: "clip menu-name" }, ME.user.name), h("div", { class: "small muted clip" }, ME.user.email)),
    item("user", "Konto", go("#/einstellungen/konto")),
    perm("mail") ? item("mail", "Mail-Formate", go("#/einstellungen/mails")) : null,
    item("spark", "Claude", go("#/einstellungen/claude")),
    item("sliders", "Alle Einstellungen", go("#/einstellungen")),
    h("div", { class: "menu-row" }, h("span", { class: "grow" }, "Design"), themes),
    h("div", { class: "menu-sep", role: "separator" }),
    perm("team") ? item("users", "Team und Zugänge", go("#/team")) : null,
    perm("rechte") ? item("shield", "Rechte", go("#/rechte")) : null,
    perm("protokoll") ? item("list", "Protokoll", go("#/protokoll")) : null,
    item("logout", "Abmelden", () => { closeMenu(); logout(); }));
  document.body.append(menu);
  const r = anchor.getBoundingClientRect();
  if (kind === "phone") { menu.style.top = (r.bottom + 6) + "px"; menu.style.right = Math.max(8, innerWidth - r.right) + "px"; }
  else { menu.style.bottom = (innerHeight - r.top + 6) + "px"; menu.style.left = (kind === "mini" ? r.right + 8 : r.left) + "px"; if (kind === "mini") menu.style.bottom = Math.max(8, innerHeight - r.bottom) + "px"; }
  anchor.setAttribute("aria-expanded", "true");
  const items = () => [...menu.querySelectorAll("[role^=menuitem]")];
  items()[0].focus();
  const onKey = (e) => {
    const list = items(), i = list.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); closeMenu(true); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); list[(i + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length].focus(); }
    else if (e.key === "Home" || e.key === "End") { e.preventDefault(); list[e.key === "Home" ? 0 : list.length - 1].focus(); }
    else if (e.key === "Tab") closeMenu();
  };
  const onDown = (e) => { if (!menu.contains(e.target) && !anchor.contains(e.target)) closeMenu(); };
  menu.addEventListener("keydown", onKey);
  document.addEventListener("mousedown", onDown, true);
  window.addEventListener("hashchange", () => closeMenu(), { once: true });
  menuCleanup = (focusBack) => {
    document.removeEventListener("mousedown", onDown, true);
    anchor.setAttribute("aria-expanded", "false");
    if (focusBack && anchor.isConnected) anchor.focus();
  };
}

function crumbs(active, app) {
  const a = APPS.find((x) => x.id === app) || APPS[0];
  const sub = (SUBNAV[app] || []).find(([href]) => href === active) || (active === "#/mail/posteingang" ? [active, "Posteingang"] : null);
  return h("nav", { class: "crumbs", "aria-label": "Pfad" },
    h("a", { href: a.href }, a.label), sub && sub[0] !== a.href ? [h("span", { class: "sep", "aria-hidden": "true" }, "/"), h("span", { "aria-current": "page" }, sub[1])] : null);
}

const hash0 = () => location.hash.split("?")[0];
function shell(content, active, app) {
  const tabs = h("nav", { class: "tabsbar", "aria-label": "Bereiche" }, APPS.filter((a) => !a.hidden && (!a.perm || perm(a.perm))).map((a) =>
    h("a", { href: a.href, class: "tab" + (a.id === app ? " on" : ""), "data-app": a.id, "aria-current": a.id === app ? "page" : null },
      icon(a.icon), h("span", { class: "lbl-s" }, a.short), appCount(a.id))));
  const notices = app === "mail" ? [
    ME.test_mode ? h("span", { class: "notice tip-down", "data-tip": "Alle Mails gehen an die Testadresse, nicht an Kunden", tabindex: "0" }, h("span", { class: "dot" }), "Testmodus") : null,
    ME.provider === "demo" ? h("span", { class: "notice tip-left tip-down", "data-tip": "Postfach und Versand sind simuliert", tabindex: "0" }, "Demo-Daten") : null].filter(Boolean) : [];
  const sub = SUBNAV[app] ? h("nav", { class: "subbar", "aria-label": "Unterbereiche" }, SUBNAV[app].filter((n) => n[2] === "viewer" || perm(n[2])).map(([href, label]) =>
    h("a", { href, class: active === href ? "on" : null, "aria-current": active === href ? "page" : null }, label,
      href === "#/mail/freigaben" ? countBadge(ME.pending, "offen") : null))) : null;
  const kill = ME.kill_switch
    ? (perm("notaus") ? h("button", { class: "btn sm", onclick: () => toggleKill(false) }, "Not-Aus lösen") : null)
    : (perm("notaus") ? h("button", { class: "btn sm danger tip-down tip-left", onclick: () => toggleKill(true), "aria-label": "Not-Aus: alle Routinen und jeden Mail-Versand anhalten", "data-tip": "Alle Routinen und Mails sofort anhalten" }, icon("stop"), h("span", { class: "lbl" }, "Not-Aus")) : null);
  const inboxBtn = perm("mail") ? h("a", { href: "#/mail/posteingang", class: "btn sm inbox-btn" + (active === "#/mail/posteingang" ? " on" : ""),
    "aria-label": "Posteingang" + (ME.inbox_new ? ", " + ME.inbox_new + " neue wichtige Mails" : "") },
    icon("inbox"), h("span", { class: "lbl" }, "Posteingang"), ME.inbox_new ? h("span", { class: "count" }, ME.inbox_new > 99 ? "99+" : ME.inbox_new) : null) : null;
  const top = h("header", { class: "topbar" },
    h("a", { href: "#/", class: "brand only-phone", "aria-label": "Zur Startseite" }, h("img", { src: "/static/icon.svg", alt: "Unitpool", class: "logo-mark", width: 24, height: 24 })),
    crumbs(active, app),
    h("div", { class: "top-r" }, notices.length ? h("div", { class: "notices" }, notices) : null, inboxBtn, bellButton(), themeButton(), kill,
      h("span", { class: "only-phone" }, accountButton("phone"))));
  const banners = [];
  if (ME.kill_switch) banners.push(h("div", { class: "banner bad", role: "alert" }, icon("stop"), "Not-Aus ist aktiv: Keine Routine läuft, keine Mail wird verschickt."));
  return h("div", { class: "env layout" + (app === "chat" ? " is-chat" : "") + (active === "#/mail/posteingang" && hash0() === "#/mail/posteingang" ? " is-full" : "") }, sidebar(active, app),
    h("div", { class: "content" }, top, sub, banners,
      h("main", { class: "main" }, h("div", { class: "page" + (app === "cal" || app === "db" || active === "#/mail/posteingang" ? " wide" : "") }, content))), tabs);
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
