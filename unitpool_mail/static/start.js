/* Unitpool-Umgebung – Startseite. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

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
