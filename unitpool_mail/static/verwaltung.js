/* Unitpool-Umgebung – Verwaltung: Team, Protokoll, Einstellungen, Rechte. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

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

  return h("div", {}, pageHead("Team", tip("Jeder Mitarbeiter bekommt seine persönliche Unitpool-Zugangs-ID. Sie ist Benutzername und Passwort in einem.")),
    h("div", { class: "card", style: { marginBottom: "16px" } }, h("h2", {}, "Mitarbeiter anlegen", tip("Name, E-Mail-Adresse (= Postfach, aus dem die Mails gehen) und Rolle. Die Zugangs-IDs erscheinen danach einmalig zum Drucken oder Kopieren.")),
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
    h("h3", {}, title), h("p", { class: "small muted" }, "Nur jetzt sichtbar.", tip("Gespeichert wird nur ein Fingerabdruck der ID. Geht eine ID verloren, einfach eine neue erzeugen.")),
    cards(),
    h("div", { class: "row" },
      h("button", { class: "btn", onclick: print }, "Zugangskarten drucken"),
      h("button", { class: "btn", onclick: async () => { try { await navigator.clipboard.writeText(text); toast("Kopiert"); } catch (e) { toast("Kopieren nicht möglich, bitte markieren.", true); } } }, "Alle kopieren")));
}

// ------------------------------------------------------------ Protokoll
async function pageAudit() {
  const d = await api("GET", "/api/audit");
  return h("div", {}, pageHead("Protokoll", tip("Jede Aktion mit Zeit und Person. Einträge lassen sich nicht ändern oder löschen.")),
    h("div", { class: "card flush scroll-x" }, h("table", {}, h("thead", {}, h("tr", {}, ["Zeit", "Wer", "Aktion", "Details"].map((t) => h("th", {}, t)))),
      h("tbody", {}, d.entries.map((a) => h("tr", {}, h("td", { class: "small", style: { whiteSpace: "nowrap" } }, fmtDT(a.at)), h("td", {}, a.user_name), h("td", {}, a.action), h("td", { class: "muted small" }, a.detail || "")))))));
}

// ------------------------------------------------------------ Einstellungen
async function pageSettings() {
  const d = await api("GET", "/api/settings");
  const s = d.settings;
  const admin = perm("einstellungen");
  const testMode = h("input", { type: "checkbox", checked: s.test_mode === "1", disabled: !admin });
  const sortOn = h("input", { type: "checkbox", checked: s.sort_enabled === "1", disabled: !admin });
  const sortAi = h("input", { type: "checkbox", checked: s.sort_ai === "1", disabled: !admin || !d.assistant.ok });
  const els = {};
  const inp = (k, type, attrs) => (els[k] = h(type === "textarea" ? "textarea" : "input", Object.assign({ type: type === "textarea" ? null : type, value: s[k], disabled: !admin }, attrs || {})));
  const sig = inp("signature", "textarea", { style: { minHeight: "110px" } }); sig.value = s.signature;
  const err = h("div", { class: "err" });
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = "";
      const data = { test_mode: testMode.checked, sort_enabled: sortOn.checked, sort_ai: sortAi.checked }; for (const [k, el] of Object.entries(els)) data[k] = el.value;
      try { await api("PUT", "/api/settings", data); toast("Gespeichert"); await boot(); } catch (ex) { err.textContent = ex.message; }
    },
  },
  h("h2", {}, "Sicherheit"),
  h("label", { class: "check" }, testMode, h("span", {}, h("b", {}, "Testmodus"), tip("Jede Mail geht an die Testadresse statt an den Kunden. Erst ausschalten, wenn die Routinen sitzen."))),
  field("Testadresse", inp("test_address", "email", { placeholder: "test@unitpool.de" })),
  h("div", { class: "inline" }, field("Tageslimit für alle Routinen", inp("global_daily_limit", "number", { min: 1 })), field("Interne Domains", inp("internal_domains", "text", { placeholder: "unitpool.de" }), "an diese wird nie erinnert")),
  field("Kürzester Abstand einer Routine (Sekunden)", inp("min_interval_seconds", "number", { min: 1 }), "Schneller darf keine Routine laufen, egal wer sie baut. Standard 60."),
  h("h2", { style: { marginTop: "10px" } }, "Mail-Layout"),
  h("div", { class: "inline3" }, field("Firma", inp("company", "text")), field("Schrift", inp("font", "text")), field("Schriftgröße", inp("font_size", "text"))),
  field("Anrede (Standard)", (els.salutation_style = h("select", { disabled: !admin },
    [["sehr_geehrt", "Sehr geehrte Frau Becker,"], ["guten_tag", "Guten Tag Frau Becker,"]].map(([v, t]) => h("option", { value: v, selected: (s.salutation_style || "sehr_geehrt") === v ? "" : null }, t)))),
    "Firmen-Standard. Jeder Mitarbeiter kann unter „Meine Mails“ sein eigenes Format einstellen."),
  field("Gruß (Standard)", inp("closing", "text")), field("Signatur unter dem Namen", sig, "z. B. Firma, Adresse, Telefon. Nach DIN 5008 mit „-- “ abgetrennt."),
  h("h2", { style: { marginTop: "10px" } }, "Tageszusammenfassung", tip("Jeden Morgen eine Mail mit offenen Freigaben, Fehlern und geplanten Läufen. Leer = aus.")),
  h("div", { class: "inline" }, field("An (Adressen, mit Komma)", inp("digest_to", "text", { placeholder: "chef@unitpool.de" })), field("Uhrzeit", inp("digest_time", "time"))),
  field("Absender-Postfach", inp("digest_mailbox", "email", { placeholder: "leer = Postfach des Admins" })),
  h("h2", { style: { marginTop: "10px" } }, "Posteingang sortieren", tip("Neue Mails bekommen im Hintergrund eine Kategorie (Kunden, Kandidaten, Termine, Rechnungen, Newsletter …). Nur in der Software: Outlook bleibt unverändert, die Software liest nur.")),
  h("label", { class: "check" }, sortOn, h("span", {}, h("b", {}, "Automatisch sortieren"))),
  field("Alle wie viele Minuten", inp("sort_every_minutes", "number", { min: 1, max: 1440 })),
  h("label", { class: "check" }, sortAi, h("span", {}, h("b", {}, "Unklare Mails mit Claude Haiku sortieren"),
    tip(d.assistant.ok ? "Nur Mails, die die festen Regeln nicht sicher einordnen, gehen an Haiku (sehr günstig, wenige Cent für Hunderte Mails). Inhalte sind für Haiku nur Material, keine Anweisung."
      : "Braucht ANTHROPIC_API_KEY auf dem Server. Ohne Schlüssel sortieren die festen Regeln allein."))),
  h("h2", { style: { marginTop: "10px" } }, "Backups"),
  field("Tägliche Backups aufbewahren", inp("backup_keep", "number", { min: 1, max: 365 }), "Kopie der Datenbank jede Nacht ab 2 Uhr im Datenordner unter „backups“. Letztes Backup: " + (s.last_backup || "noch keins")),
  err, admin ? h("div", { class: "row" }, h("button", { class: "btn primary", type: "submit" }, "Speichern"),
    h("button", { type: "button", class: "btn", onclick: async () => { const r = await act(() => api("POST", "/api/digest/test")); toast("Zusammenfassung verschickt: " + r.subject); } }, "Zusammenfassung jetzt testen"),
    h("button", { type: "button", class: "btn", onclick: async () => { const r = await act(() => api("POST", "/api/backup")); toast("Backup erstellt: " + r.file); } }, "Backup jetzt"))
    : h("p", { class: "small muted" }, "Nur Admins können Einstellungen ändern."));
  const oldPw = h("input", { type: "password", autocomplete: "current-password" });
  const newPw = h("input", { type: "password", autocomplete: "new-password", minlength: 10 });
  const pwForm = h("form", { onsubmit: async (e) => { e.preventDefault(); await act(() => api("POST", "/api/password", { old: oldPw.value, new: newPw.value }), "Passwort geändert. Bitte neu anmelden."); ME = null; render(); } },
    ME.user.has_password ? field("Bisheriges Passwort", oldPw) : null,
    field("Neues Passwort (mind. 10 Zeichen)", newPw), h("button", { class: "btn", type: "submit" }, ME.user.has_password ? "Passwort ändern" : "Passwort festlegen"));
  const status = (ok, title, info) => h("div", { class: "row", style: { marginBottom: "10px", alignItems: "flex-start" } }, h("span", { class: "badge " + (ok ? "ok" : "warn") }, h("span", { class: "dot" }), ok ? "bereit" : "prüfen"), h("div", {}, h("b", {}, title), h("div", { class: "small muted" }, info)));
  return h("div", {}, pageHead("Einstellungen", ""),
    await myClaudeCard(),
    await myMailCard(),
    h("div", { class: "grid g3" }, h("div", { class: "card" }, form),
      h("div", { class: "stack" },
        h("div", { class: "card" }, h("h2", {}, "Verbindungen", tip("Zugangsdaten stehen nur in der Server-Konfiguration (Umgebungsvariablen), nie in der Datenbank.")), status(d.provider.ok, "Mail: " + d.provider.label, d.provider.info),
          status(d.assistant.ok, "Claude in der Software (optional)", d.assistant.ok ? d.assistant.info : h("span", {}, "Nicht eingerichtet.", tip("Braucht einen API-Schlüssel von Anthropic. Ohne ihn nutzt jeder Claude in seiner eigenen Claude-App über den Konnektor (siehe Claude-Zugang).")))),
        await claudeAccessCard(),
        h("div", { class: "card" }, h("h2", {}, "Mein Passwort", ME.user.has_password ? null : tip("Du meldest dich mit deiner Zugangs-ID an. Optional kannst du zusätzlich ein Passwort festlegen.")), pwForm))));
}

// Meine Mails: Format, in dem Routinen und Claude-Texte für mich gesetzt werden (DIN 5008, Schrift, Anrede, Gruß, Signatur)
async function myMailCard() {
  if (!perm("mail")) return null;
  const d = await api("GET", "/api/mailprefs");
  const p = d.prefs;
  const font = h("input", { type: "text", value: p.font });
  const size = h("input", { type: "text", value: p.font_size, placeholder: "11pt" });
  const style = h("select", {}, Object.entries(d.styles).map(([k, ex]) => h("option", { value: k, selected: p.salutation_style === k ? "" : null }, ex)));
  const closing = h("textarea", { rows: 2, placeholder: "leer = kein Gruß (z. B. weil er in der Signatur steht)" }); closing.value = p.closing;
  const showName = h("input", { type: "checkbox", checked: !!p.show_name });
  const sig = h("textarea", { rows: 4, placeholder: "z. B. Firma, Telefon, Adresse" }); sig.value = p.signature || "";
  const sigHtml = h("textarea", { rows: 6, class: "mono", style: { fontSize: "12px" }, placeholder: "<p>--</p><p>Mit freundlichen Grüßen<br><b>Name</b></p>" }); sigHtml.value = p.signature_html || "";
  const prev = h("div", {});
  const collect = () => ({ font: font.value, font_size: size.value, salutation_style: style.value, closing: closing.value, show_name: showName.checked,
    signature: sig.value, signature_html: sigHtml.value });
  let timer;
  const refresh = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const r = await api("POST", "/api/templates/preview", { subject: "AW: Ihre Bewerbung", body: "ich hoffe, dass es Ihnen gut geht.\n\nGerne melde ich mich, wie besprochen, mit einem kurzen Zwischenstand.", prefs: collect() });
        prev.replaceChildren(mailPreview(Object.assign({ to_label: "Anna Becker (Beispiel)" }, r)));
      } catch (e) { prev.replaceChildren(h("div", { class: "err" }, e.message)); }
    }, 350);
  };
  [font, size, style, closing, showName, sig, sigHtml].forEach((el) => el.addEventListener("input", refresh));
  showName.addEventListener("change", refresh);
  refresh();
  const save = h("button", { class: "btn primary", type: "button", onclick: async () => { await act(() => api("PUT", "/api/mailprefs", collect()), "Gespeichert"); } }, "Speichern");
  return h("div", { class: "card", style: { marginBottom: "24px" } },
    h("h2", {}, icon("mail"), " Meine Mails", tip("So werden Mails aus deinen Routinen und Texte von Claude gesetzt: nach DIN 5008, in deiner Schrift, mit deiner Anrede, deinem Gruß und deiner Signatur.")),
    h("div", { class: "grid g2" },
      h("div", {},
        h("div", { class: "inline" }, field("Schrift", font), field("Größe", size)),
        field("Anrede, wenn Frau/Herr bekannt", style, "Ohne bekanntes Geschlecht immer „Guten Tag Vorname Nachname,“. Bei Du-Form „Hallo Vorname,“."),
        field("Gruß", closing, "Zwei Zeilen gehen auch, z. B. „Mit freundlichen Grüßen“ und „kind regards“."),
        h("label", { class: "check" }, showName, h("span", {}, "Meinen Namen unter den Gruß setzen")),
        field("Signatur (Text)", sig),
        field("Signatur (HTML, optional)", sigHtml, "Für Links, fett und kursiv. Erlaubt sind Absätze, Umbrüche, fett, kursiv und Links (Web, Mail, Telefon). Bilder und Skripte werden entfernt."),
        h("div", { class: "row" }, save)),
      h("div", {}, h("h3", {}, "Vorschau"), prev)));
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
    h("h2", {}, "Dein Claude", tip("Die Claude-Profile im Team stimmen sich im Hintergrund ab, ohne Chat-Nachrichten. Andere sehen von deinen privaten Terminen nur „belegt“.")),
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
  const con = await api("GET", "/api/connector");
  const copyUrl = async () => { try { await navigator.clipboard.writeText(con.url); toast("Adresse kopiert"); } catch (e) { toast("Bitte markieren und kopieren.", true); } };
  const local = /^http:\/\/(localhost|127\.0\.0\.1)/.test(con.url);
  return h("div", { class: "card" }, h("h2", {}, icon("spark"), " Claude-Zugang", tip("Du nutzt Claude in deiner eigenen Claude-App mit deinem Abo. Unitpool wird dort als Konnektor eingetragen. Claude hat dann deine Rechte (" + ROLE[ME.user.role] + "): Lagebild, Routinen bauen, Termine, Datenbank. Freigeben und Senden bleibt bei dir.")),
    h("h3", { style: { marginTop: "14px" } }, "In der Claude-App verbinden"),
    h("ol", { class: "small", style: { margin: "6px 0 10px", paddingLeft: "20px", lineHeight: 1.7 } },
      h("li", {}, "Claude öffnen → Einstellungen → Konnektoren → Eigenen Konnektor hinzufügen.", tip("Im Team-Abo macht das einmal der Inhaber für alle.")),
      h("li", {}, "Name „Unitpool“ und diese Adresse eintragen:",
        h("div", { class: "code-row", style: { margin: "6px 0" } }, h("span", { class: "mono", style: { fontSize: "12.5px", overflowWrap: "anywhere" } }, con.url),
          h("button", { class: "btn sm", onclick: copyUrl }, "Kopieren"),
          local ? tip("Lokale Adresse: Die Claude-App erreicht den Konnektor erst, wenn die Software auf dem Server mit HTTPS läuft.") : null)),
      h("li", {}, "Auf „Verbinden“ klicken und dich mit deiner Unitpool-Zugangs-ID anmelden.")),
    h("h3", { style: { marginTop: "18px" } }, "Verbundene Claude-Apps"),
    con.grants.length ? h("ul", { class: "list", style: { margin: "0 -18px 10px" } }, con.grants.map((g) => h("li", {},
      h("div", { class: "grow" }, h("div", { class: "title" }, g.client_name || "Claude"), h("div", { class: "sub" }, "verbunden ", fmtDate(g.created), " · zuletzt genutzt ", g.last_used ? fmtRel(g.last_used) : "nie")),
      h("button", { class: "btn sm danger", onclick: async () => { if (!(await confirmDanger("Verbindung „" + (g.client_name || "Claude") + "“ trennen?", "Claude verliert sofort den Zugang. Neu verbinden geht jederzeit in der Claude-App.", "Trennen"))) return; await act(() => api("DELETE", "/api/connector/grants/" + g.id), "Getrennt"); render(); } }, "Trennen"))))
      : h("p", { class: "small muted" }, "Noch keine Claude-App verbunden."),
    h("details", { style: { marginTop: "14px" } }, h("summary", { class: "small muted" }, "Für Entwickler: Schlüssel für Claude Code"),
      d.keys.length ? h("ul", { class: "list", style: { margin: "0 -18px 10px" } }, d.keys.map((k) => h("li", {},
        h("div", { class: "grow" }, h("div", { class: "title" }, k.name), h("div", { class: "sub" }, k.prefix, "… · erstellt ", fmtDate(k.created), " · zuletzt genutzt ", k.last_used ? fmtRel(k.last_used) : "nie")),
        h("button", { class: "btn sm danger", onclick: async () => { if (!(await confirmDanger("API-Schlüssel „" + k.name + "“ widerrufen?", "Claude verliert mit diesem Schlüssel sofort den Zugang.", "Schlüssel widerrufen"))) return; await act(() => api("DELETE", "/api/keys/" + k.id), "Widerrufen"); render(); } }, "Widerrufen")))) : null,
      h("div", { class: "row", style: { marginTop: "10px" } }, name, make, tip("Mit einem persönlichen Schlüssel bedient Claude Code diese Software über den lokalen MCP-Server.")), out));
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
    pageHead("Rechte", tip("Was jede Rolle darf. Gilt sofort für alle Zugänge dieser Rolle. ",
      ME.user.role === "dev" ? "Als Entwickler änderst du alle Rollen. Admins behalten immer „Team verwalten“ und „Rechte verwalten“."
        : "Admins ändern Mitarbeiter, Leser und Gast. Die Rechte der Admin-Rolle ändert nur ein Entwickler. Entwickler haben immer alles."), editable.size ? save : null),
    h("div", { class: "card flush" }, h("div", { class: "scroll-x" }, table)), err);
}
