/* Unitpool-Umgebung – Startseite. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

// ------------------------------------------------------------ Start (Hub)
async function pageHub() {
  const [d, b] = await Promise.all([api("GET", "/api/hub"), api("GET", "/api/briefing").catch(() => null)]);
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
    b ? todayCard(b) : null,
    h("div", { class: "hub-grid" },
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Deine nächsten Termine"), h("a", { href: "#/kalender" }, "Kalender öffnen")),
        h("div", { class: "card flush" }, events)),
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Neu im Chat"), h("a", { href: "#/chat" }, "Chat öffnen")),
        h("div", { class: "card flush" }, latest))));
}

// „Heute für dich“: was ansteht, mit direktem Link. Feste Regeln, keine KI (dieselben Daten bekommt Claude über `mein_tag`).
function todayCard(b) {
  const mailLink = (id) => "#/mail/posteingang?mail=" + id;
  const who = (m) => m.from_name || m.from_email || "?";
  const items = [];
  if (b.approvals) items.push(["send", b.approvals + (b.approvals === 1 ? " Mail wartet" : " Mails warten") + " auf Freigabe", "#/mail/freigaben", ""]);
  if (b.claude) items.push(["spark", b.claude + (b.claude === 1 ? " Antwort wartet" : " Antworten warten") + " auf Claude", "#/mail/freigaben?status=claude", "Sag deinem Claude: „schreib meine offenen Antworten“."]);
  b.followups.forEach((f) => items.push(["flag", "Nachverfolgen: " + (f.subject || "(ohne Betreff)"), mailLink(f.id), who(f) + " · fällig " + fmtDT(f.due)]));
  b.assigned.forEach((m) => items.push(["user", "Dir zugewiesen: " + (m.subject || "(ohne Betreff)"), mailLink(m.id), who(m)]));
  b.unread.slice(0, 5).forEach((m) => items.push(["mail", m.subject || "(ohne Betreff)", mailLink(m.id), "Ungelesen · " + who(m) + " · " + fmtRel(m.at)]));
  b.stale.forEach((s) => items.push(["users", ((s.first_name || "") + " " + s.last_name).trim() + ": Update fällig", "#/datenbank/kandidaten/" + s.id,
    "Seit " + Math.floor((Date.now() / 1000 - s.updated) / 86400) + " Tagen unverändert · " + s.title]));
  b.trust.forEach((t) => items.push(["shield", "„" + t.name + "“ könnte selbst senden", "#/mail/routinen/" + t.id, t.streak + " Freigaben in Folge ohne Verwerfen"]));
  return h("section", { class: "today" }, h("div", { class: "sec-h" }, h("h2", {}, "Heute für dich"),
    tip("Was heute ansteht: Freigaben, Antworten, Nachverfolgen, zugewiesene und ungelesene wichtige Mails, Kandidaten ohne Update. Dein Claude bekommt dasselbe mit „mein_tag“.")),
    h("div", { class: "card flush" }, items.length ? h("ul", { class: "list" }, items.slice(0, 12).map(([ic, title, href, sub]) => h("li", {},
      h("span", { class: "av", "aria-hidden": "true" }, icon(ic)),
      h("div", { class: "grow" }, h("a", { href, class: "title", dir: "auto" }, title), sub ? h("div", { class: "sub", dir: "auto" }, sub) : null))))
      : h("div", { class: "empty" }, h("b", {}, "Nichts offen"), h("div", {}, "Keine Freigaben, keine fälligen Nachverfolgungen, keine neuen wichtigen Mails."))));
}
