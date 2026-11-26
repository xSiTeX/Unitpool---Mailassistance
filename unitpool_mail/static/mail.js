/* Unitpool-Umgebung – Mail-Assistant: Übersicht, Routinen, Freigaben, Läufe, Vorlagen, Kontakte. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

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
    : emptyState("Noch keine Routine", "Lege die erste an: beschreib sie Claude oder stell sie selbst zusammen. Zum Beispiel Zwischenstände an Kandidaten, Mails an feste Adressen oder ein Wochenbericht.", can("staff") ? h("a", { class: "btn primary", href: "#/mail/routinen/neu" }, icon("plus"), "Neue Routine") : null);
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
      h("td", {}, h("b", {}, r.name), h("div", { class: "small muted" }, r.summary.length > 140 ? r.summary.slice(0, 140) + " …" : r.summary)),
      h("td", {}, r.schedule_label), h("td", {}, modeBadge(r.mode)), h("td", {}, routineBadge(r)),
      h("td", { class: "small" }, fmtDT(r.last_run)), h("td", { class: "small" }, r.owner || "–"))))))
    : h("div", { class: "card" }, emptyState("Noch keine Routine", "Beschreib oben in einem Satz, was passieren soll, oder lege sie von Hand an."));
  return h("div", {},
    pageHead("Routinen", "Wiederkehrende Abläufe. Feste Regeln suchen die Fälle, Claude hilft beim Anlegen.",
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/routinen/neu" }, icon("plus"), "Neue Routine") : null),
    can("staff") ? (ME.assistant.ok ? claudeBox() : claudeAppHint()) : null, h("div", { style: { height: "16px" } }), list);
}

function claudeBox() {
  const ta = h("textarea", { placeholder: "z. B. „Kandidaten, die beim Kunden vorgestellt sind, bekommen gleich einen Zwischenstand und nach 7 Tagen einen zweiten, solange der Kunde nicht geantwortet hat. Jede Mail will ich vorher sehen.“", "aria-label": "Routine beschreiben" });
  const out = h("div", {});
  const btn = h("button", { class: "btn primary", disabled: !ME.assistant.ok }, icon("spark"), "Routine erstellen");
  btn.onclick = async () => {
    btn.disabled = true; btn.textContent = "Claude erstellt die Routine …"; out.replaceChildren();
    try {
      const p = await api("POST", "/api/assistant", { text: ta.value });
      if (!p.understood) out.append(h("div", { class: "proposal" }, h("p", {}, p.explanation)));
      else { toast("Routine erstellt. Prüfen und freigeben."); location.hash = "#/mail/routinen/" + p.routine_id; return; }
    } catch (e) { out.append(h("div", { class: "err" }, e.message)); }
    btn.disabled = false; btn.replaceChildren(icon("spark"), "Routine erstellen");
  };
  return h("div", { class: "card claude" }, h("h2", {}, icon("spark"), " Mit Claude erstellen"),
    h("p", { class: "muted small" }, "Beschreib in normalen Worten, was passieren soll: wer wann welche Mail bekommt, in Stufen, im Abstand, einmalig oder als Bericht. Claude baut die Routine. Sie läuft erst, wenn du sie freigibst. Das geht auch im ",
      h("a", { href: "#/chat/claude" }, "Claude-Chat"), "."),
    ta, h("div", { class: "row", style: { marginTop: "10px" } }, btn, ME.assistant.ok ? null : h("span", { class: "small muted" }, "Claude ist hier noch nicht verbunden: ", ME.assistant.info)), out);
}

// Ohne API-Schlüssel auf dem Server: Routinen beschreibt man Claude in der eigenen Claude-App (Konnektor Unitpool).
function claudeAppHint() {
  return h("div", { class: "card claude" }, h("h2", {}, icon("spark"), " Mit Claude erstellen"),
    h("p", { class: "muted small", style: { margin: 0 } }, "Beschreib die Routine Claude in deiner Claude-App, zum Beispiel: „Kandidaten, die beim Kunden vorgestellt sind, bekommen nach 7 Tagen einen Zwischenstand.“ Claude baut sie hier als „nicht freigegeben“, du prüfst sie und gibst sie frei. Verbinden: ",
      h("a", { href: "#/einstellungen" }, "Einstellungen → Claude-Zugang"), "."));
}

// Routine nach Bauplan: Wann · An wen · Stufen · Stopp · Was passiert. Dieselben Bausteine nutzt Claude (routine_bauen).
const PHASES = [["identifiziert", "Identifiziert"], ["angesprochen", "Angesprochen"], ["interessiert", "Interessiert"], ["vorgestellt", "Beim Kunden vorgestellt"],
  ["interview", "Interview"], ["angebot", "Angebot"], ["platziert", "Platziert"], ["abgesagt", "Abgesagt"]];
const pad2 = (n) => String(n).padStart(2, "0");
const tsToDate = (t) => { if (!t) return ""; const d = new Date(t * 1000); return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); };
const tsToLocal = (t) => { if (!t) return ""; const d = new Date(t * 1000); return tsToDate(t) + "T" + pad2(d.getHours()) + ":" + pad2(d.getMinutes()); };

async function pageRoutineForm(id) {
  const [rs, ts] = await Promise.all([api("GET", "/api/routines"), api("GET", "/api/templates")]);
  let jobs = [];
  if (perm("datenbank")) { try { jobs = (await api("GET", "/api/rc/jobs?status=alle")).jobs || []; } catch (e) { jobs = []; } }
  const r = id ? (await api("GET", "/api/routines/" + id)).routine : null;
  // Neutraler Start: nichts deutet auf eine bestimmte Art Routine hin, die Vorlage wählt der Mitarbeiter selbst.
  const P = r && r.kind === "plan" ? JSON.parse(JSON.stringify(r.params)) : {
    wann: { art: "zeitplan", tage: [0, 1, 2, 3, 4], uhrzeit: "09:00" },
    wen: { art: "adressen", adressen: [] },
    stufen: [{ nach_tagen: 0, vorlage_id: null }], wiederholen: false, stopp: {}, aktion: "mail" };
  P.stopp = P.stopp || {};
  const name = h("input", { type: "text", value: r ? r.name : "", placeholder: "z. B. Zwischenstand Kandidaten", required: true });
  let mode = r ? r.mode : "review";
  const limit = h("input", { type: "number", min: 1, max: 500, value: r ? r.daily_limit : 20 });
  const err = h("div", { class: "err", role: "alert" });
  const previewBox = h("div", {});
  const sel = (value, opts, onchange) => h("select", { onchange: (e) => onchange(e.target.value) }, opts.map(([v, t]) => h("option", { value: v, selected: String(v) === String(value) ? "" : null }, t)));
  const num = (value, onchange, attrs) => h("input", Object.assign({ type: "number", value: value ?? "", oninput: (e) => onchange(e.target.value === "" ? null : Number(e.target.value)) }, attrs || {}));
  const txt = (value, onchange, attrs) => h("input", Object.assign({ type: "text", value: value || "", oninput: (e) => onchange(e.target.value) }, attrs || {}));
  const label = (t) => h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "6px" } }, t);

  // ---- Wann
  const whenBox = h("div", {});
  const drawWhen = () => {
    const w = P.wann;
    const parts = [h("div", { class: "f" }, sel(w.art, [["zeitplan", "Zu festen Zeiten"], ["intervall", "In festem Abstand"], ["einmalig", "Einmal"]],
      (v) => { P.wann = v === "zeitplan" ? { art: v, tage: [0, 1, 2, 3, 4], uhrzeit: "09:00" } : v === "intervall" ? { art: v, alle: 1, einheit: "tage" } : { art: v, am: "" }; drawWhen(); }))];
    if (w.art === "zeitplan") {
      const on = new Set(w.tage || []);
      parts.push(h("div", { class: "row" }, h("div", { class: "seg", role: "group", "aria-label": "Wochentage" }, ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((lbl, i) => {
        const b = h("button", { type: "button", class: on.has(i) ? "on" : null, "aria-pressed": on.has(i) ? "true" : "false" }, lbl);
        b.onclick = () => { on.has(i) ? on.delete(i) : on.add(i); w.tage = [...on].sort(); b.classList.toggle("on"); b.setAttribute("aria-pressed", on.has(i)); };
        return b;
      })), h("input", { type: "time", value: w.uhrzeit || "09:00", style: { width: "120px" }, oninput: (e) => { w.uhrzeit = e.target.value; } })),
      h("small", { class: "muted", style: { display: "block", marginTop: "4px" } }, "Keine Tage gewählt = täglich."));
    } else if (w.art === "intervall") {
      parts.push(h("div", { class: "row" }, h("span", {}, "alle"), num(w.alle, (v) => { w.alle = v; }, { min: 1, style: { width: "90px" } }),
        sel(w.einheit, [["sekunden", "Sekunden"], ["minuten", "Minuten"], ["stunden", "Stunden"], ["tage", "Tage"]], (v) => { w.einheit = v; })));
    } else {
      parts.push(h("input", { type: "datetime-local", value: typeof w.am === "number" ? tsToLocal(w.am) : (w.am || "").replace(" ", "T"), oninput: (e) => { w.am = e.target.value.replace("T", " "); } }));
    }
    whenBox.replaceChildren(...parts);
  };

  // ---- An wen
  const whoBox = h("div", {});
  const drawWho = () => {
    const v = P.wen;
    const parts = [h("div", { class: "f" }, sel(v.art, [["adressen", "Feste Adressen"], ["recruiting", "Kandidaten oder Kunden aus der Datenbank"], ["postfach", "Empfänger meiner gesendeten Mails"]],
      (a) => { P.wen = a === "postfach" ? { art: a, max_alter_tage: 60, nur_ohne_antwort: true } : a === "recruiting" ? { art: a, phase: "vorgestellt", empfaenger: "kandidat", seit_tagen: 0 } : { art: a, adressen: [] }; drawWho(); drawStages(); }))];
    if (v.art === "adressen") {
      parts.push(field("Adressen", h("textarea", { placeholder: "eine pro Zeile oder mit Komma", oninput: (e) => { v.adressen = e.target.value; } }, Array.isArray(v.adressen) ? v.adressen.join("\n") : (v.adressen || ""))));
    } else if (v.art === "postfach") {
      parts.push(h("label", { class: "check" }, h("input", { type: "checkbox", checked: v.nur_ohne_antwort !== false, onchange: (e) => { v.nur_ohne_antwort = e.target.checked; } }),
        h("span", {}, "Nur wer nicht geantwortet hat (stoppt, sobald jemand antwortet)")),
      h("div", { class: "inline" }, field("Mails der letzten (Tage)", num(v.max_alter_tage, (x) => { v.max_alter_tage = x; }, { min: 1, max: 730 })),
        field("Nur wenn der Betreff enthält", txt(v.betreff_enthaelt, (x) => { v.betreff_enthaelt = x; }, { placeholder: "z. B. Angebot" }))),
      h("details", {}, h("summary", { class: "small muted" }, "Weitere Filter"),
        h("div", { class: "inline", style: { marginTop: "10px" } }, field("Nicht, wenn der Betreff enthält", txt(v.betreff_nicht, (x) => { v.betreff_nicht = x; })),
          field("Nur diese Domains", txt((v.nur_domains || []).join(", "), (x) => { v.nur_domains = x; }, { placeholder: "leer = alle" }))),
        h("div", { class: "inline" }, field("Diese Domains auslassen", txt((v.domains_aus || []).join(", "), (x) => { v.domains_aus = x; })),
          field("Diese Adressen auslassen", txt((v.adressen_aus || []).join(", "), (x) => { v.adressen_aus = x; })))));
    } else {
      parts.push(h("div", { class: "inline" },
        field("Wer bekommt die Mail", sel(v.empfaenger, [["kandidat", "der Kandidat"], ["ansprechpartner", "der Ansprechpartner beim Kunden"]], (x) => { v.empfaenger = x; })),
        field("Phase in der Pipeline", sel(v.phase, PHASES, (x) => { v.phase = x; }))),
      h("div", { class: "inline" },
        field("Auftrag", sel(v.auftrag_id || "", [["", "alle Aufträge"], ...jobs.map((j) => [j.id, j.title + (j.company ? " · " + j.company : "")])], (x) => { v.auftrag_id = x ? Number(x) : null; })),
        field("Mindestens so lange in der Phase (Tage)", num(v.seit_tagen || 0, (x) => { v.seit_tagen = x; }, { min: 0 }))),
      h("p", { class: "small muted" }, "Wechselt jemand die Phase, bekommt er aus dieser Routine nichts mehr."));
    }
    whoBox.replaceChildren(...parts);
  };

  // ---- Stufen
  const stageBox = h("div", {});
  const refText = () => ({ postfach: "nach der gesendeten Mail", recruiting: "nach Beginn der Phase", adressen: "nach der Freigabe" })[P.wen.art];
  const drawStages = () => {
    const rows = P.stufen.map((s, i) => h("div", { class: "row", style: { marginBottom: "8px", flexWrap: "wrap" } },
      h("b", { style: { width: "64px" } }, "Stufe " + (i + 1)),
      num(s.nach_tagen ?? 0, (x) => { s.nach_tagen = x || 0; }, { min: 0, style: { width: "80px" }, "aria-label": "Tage" }), h("span", { class: "small muted" }, "Tage " + refText()),
      sel(s.vorlage_id || "", [...(s.vorlage_id ? [] : [["", "Vorlage wählen …"]]), ...ts.templates.map((t) => [t.id, t.name])], (x) => { s.vorlage_id = x ? Number(x) : null; }),
      P.stufen.length > 1 ? iconBtn("x", "Stufe entfernen", () => { P.stufen.splice(i, 1); drawStages(); }) : null));
    stageBox.replaceChildren(...rows,
      h("div", { class: "row" }, h("button", { type: "button", class: "btn sm", onclick: () => { const last = P.stufen[P.stufen.length - 1]; P.stufen.push({ nach_tagen: (last ? last.nach_tagen : 0) + 7, vorlage_id: last ? last.vorlage_id : null }); drawStages(); } }, icon("plus"), "Stufe hinzufügen"),
        h("a", { class: "small", href: "#/mail/vorlagen" }, "Texte ansehen und bearbeiten")),
      h("label", { class: "check", style: { marginTop: "10px" } }, h("input", { type: "checkbox", checked: !!P.wiederholen, onchange: (e) => { P.wiederholen = e.target.checked; } }),
        h("span", {}, "Letzte Stufe bei jedem Lauf erneut senden (braucht einen Stopp)")));
  };

  // ---- Stopp und Aktion
  const stopMails = num(P.stopp.nach_mails, (x) => { P.stopp.nach_mails = x; }, { min: 1, placeholder: "kein" });
  const stopDate = h("input", { type: "date", value: typeof P.stopp.bis === "number" ? tsToDate(P.stopp.bis) : (P.stopp.bis || ""), oninput: (e) => { P.stopp.bis = e.target.value; } });
  const modes = [["review", "Ich gebe jede Mail frei", "Mails warten unter Freigaben."], ["draft", "Als Entwurf in Outlook", "Du schickst sie selbst ab."],
    ["auto", "Automatisch senden", "Ohne Freigabe. Nur Admin."], ["bericht", "Nur Bericht an mich", "Keine Mails, nur eine Liste der Treffer."]];
  const modeWrap = h("div", { class: "radio-cards", role: "radiogroup", "aria-label": "Was passiert" });
  const drawModes = () => {
    const cur = P.aktion === "bericht" ? "bericht" : mode;
    modeWrap.replaceChildren(...modes.map(([v, t, s]) => {
      const dis = v === "auto" && !can("admin");
      return h("label", { class: (cur === v ? "on" : "") + (dis ? " disabled" : "") },
        h("input", { type: "radio", name: "mode", value: v, checked: cur === v, disabled: dis, onchange: () => { if (v === "bericht") P.aktion = "bericht"; else { P.aktion = "mail"; mode = v; } drawModes(); } }), h("b", {}, t), h("span", {}, s));
    }));
  };
  drawWhen(); drawWho(); drawStages(); drawModes();

  const collect = () => ({ name: name.value, kind: "plan", mode, daily_limit: Number(limit.value), plan: P });
  const previewBtn = h("button", { type: "button", class: "btn" }, icon("eye"), "Vorschau");
  previewBtn.onclick = async () => {
    err.textContent = ""; previewBox.replaceChildren(h("p", { class: "muted" }, "Suche Treffer …"));
    try { previewBox.replaceChildren(previewView(await api("POST", "/api/routines/preview", collect()))); }
    catch (e) { previewBox.replaceChildren(); err.textContent = e.message; }
  };
  const save = h("button", { type: "submit", class: "btn primary" }, "Speichern");
  const card = (title, ...kids) => h("div", { class: "card", style: { marginBottom: "16px" } }, h("h2", {}, title), ...kids);
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; save.disabled = true;
      try {
        const saved = await api(id ? "PUT" : "POST", id ? "/api/routines/" + id : "/api/routines", collect());
        toast("Gespeichert. Jetzt prüfen und freigeben.");
        location.hash = "#/mail/routinen/" + saved.id;
      } catch (ex) { err.textContent = ex.message; save.disabled = false; }
    },
  },
  h("div", { style: { maxWidth: "820px" } },
    card("Name", name),
    card("Wann", whenBox),
    card("An wen", whoBox),
    card("Welche Mails", stageBox),
    card("Stopp", h("div", { class: "inline" }, field("Nach so vielen Mails insgesamt", stopMails), field("Spätestens am", stopDate))),
    card("Was passiert", modeWrap, h("details", { style: { marginTop: "12px" } }, h("summary", { class: "small muted" }, "Grenzen"),
      h("div", { class: "inline", style: { marginTop: "10px" } }, field("Höchstens Mails pro Tag", limit))))),
  err, h("div", { class: "row", style: { marginTop: "4px" } }, save, previewBtn, h("a", { class: "btn ghost", href: id ? "#/mail/routinen/" + id : "#/mail/routinen" }, "Abbrechen")),
  h("p", { class: "small muted", style: { marginTop: "8px" } }, "Nach dem Speichern läuft noch nichts. Du siehst die Routine mit Vorschau und gibst sie dann frei."),
  h("div", { style: { marginTop: "16px" } }, previewBox));
  return h("div", {}, pageHead(id ? "Routine bearbeiten" : "Neue Routine", "Frei zusammenstellen: wann, an wen, welche Mails, wann Schluss ist."), form);
}

function previewView(p) {
  const timeline = (p.timeline || []).length ? h("div", { class: "card flush", style: { marginTop: "16px" } }, h("h2", {}, "Zeitleiste: die nächsten Mails"),
    h("ul", { class: "list" }, p.timeline.map((x) => h("li", {}, h("div", { class: "grow" }, h("div", { class: "title" }, fmtDT(x.when), " · ", x.to),
      h("div", { class: "sub" }, "Stufe ", x.stage, " · ", x.template)))))) : null;
  return h("div", {}, h("div", { class: "grid g2" },
    h("div", { class: "card flush" }, h("h2", {}, p.report ? "Bericht: " + p.hits.length + " Treffer" : p.hits.length + " jetzt fällig"),
      p.hits.length ? h("ul", { class: "list" }, p.hits.map((x) => h("li", {}, h("div", { class: "grow" }, h("div", { class: "title" }, x.to),
        h("div", { class: "sub" }, x.stage ? "Stufe " + x.stage + " · " : "", x.subject, x.sent_at ? " · Bezug " + fmtDate(x.sent_at) : ""), x.error ? h("div", { class: "err" }, x.error) : null)))) : emptyState("Gerade nichts fällig", "Die Zeitleiste zeigt, was als Nächstes kommt."),
      p.skipped.length ? h("details", { style: { padding: "0 18px 14px" } }, h("summary", { class: "small muted" }, p.skipped.length, " übersprungen (mit Grund)"),
        h("ul", { class: "small muted" }, p.skipped.map((s) => h("li", {}, s.to, s.subject ? " – " + s.subject : "", ": ", h("b", {}, s.reason))))) : null),
    h("div", { class: "card" }, h("h2", {}, "So sieht die erste Mail aus"), p.sample ? [mailPreview(p.sample),
      (p.sample.fixes || []).length ? h("ul", { class: "notes" }, p.sample.fixes.map((f) => h("li", {}, f))) : null] : h("p", { class: "muted" }, p.report ? "Statt Mails kommt ein Bericht in deine Benachrichtigungen." : "Keine Mail zum Anzeigen."))),
    timeline);
}

async function pageRoutineDetail(id) {
  const d = await api("GET", "/api/routines/" + id);
  const r = d.routine;
  const mine = can("admin") || (ME.user.id === r.created_by && can("staff"));
  const proposed = r.status === "proposed";
  const previewBox = h("div", {});
  const loadPreview = async () => {
    previewBox.replaceChildren(h("p", { class: "muted" }, "Suche im Postfach …"));
    try { previewBox.replaceChildren(previewView(await api("POST", "/api/routines/" + id + "/preview"))); }
    catch (e) { previewBox.replaceChildren(h("div", { class: "err" }, e.message)); }
  };
  const remove = async () => {
    if (!(await confirmDanger("Routine „" + r.name + "“ löschen?", "Wartende Freigaben dieser Routine werden verworfen. Das lässt sich nicht rückgängig machen.", "Routine löschen"))) return;
    await act(() => api("DELETE", "/api/routines/" + id), "Gelöscht"); location.hash = "#/mail/routinen";
  };
  const approve = async () => {
    if (r.mode === "auto" && !(await confirmDanger("„" + r.name + "“ automatisch senden lassen?", "Mails gehen ohne Freigabe raus, höchstens " + r.daily_limit + " am Tag.", "Freigeben"))) return;
    await act(() => api("POST", "/api/routines/" + id + "/approve"), "Freigegeben. Die Routine läuft jetzt.");
    render();
  };
  if (!proposed) scheduleRefresh(10000);
  const approveCard = proposed ? h("div", { class: "card claude", style: { marginBottom: "16px" } },
    h("h2", {}, "Noch nicht freigegeben"),
    h("p", {}, r.summary),
    h("p", { class: "small muted" }, "Prüf die Vorschau unten. Erst nach der Freigabe läuft die Routine."),
    mine ? h("div", { class: "row", style: { marginTop: "12px" } },
      h("button", { class: "btn primary", onclick: approve }, icon("check"), "Freigeben"),
      h("a", { class: "btn", href: "#/mail/routinen/" + id + "/bearbeiten" }, "Ändern"),
      h("button", { class: "btn ghost", onclick: remove }, "Verwerfen"))
      : h("p", { class: "small muted" }, "Freigeben kann, wer sie angelegt hat, oder ein Admin.")) : null;
  const actions = proposed ? [] : [
    mine ? h("button", { class: "btn primary", disabled: r.running || ME.kill_switch, onclick: () => runNow(r.id).then(() => render()) }, icon("play"), "Jetzt ausführen") : null,
    h("button", { class: "btn", onclick: loadPreview }, icon("eye"), "Vorschau"),
    mine ? h("button", { class: "btn", onclick: async () => { await act(() => api("POST", "/api/routines/" + id + "/" + (r.status === "active" ? "pause" : "resume")), r.status === "active" ? "Pausiert" : "Fortgesetzt"); render(); } }, icon(r.status === "active" ? "pause" : "play"), r.status === "active" ? "Pausieren" : "Fortsetzen") : null,
    mine ? h("a", { class: "btn", href: "#/mail/routinen/" + id + "/bearbeiten" }, "Bearbeiten") : null,
    mine ? h("button", { class: "btn danger", onclick: remove }, "Löschen") : null];
  if (proposed) loadPreview();
  return h("div", {},
    pageHead(r.name, r.schedule_label, ...actions),
    approveCard,
    proposed ? null : h("div", { class: "grid g3" },
      h("div", { class: "card flush" }, h("h2", {}, "Läufe"), d.runs.length ? h("ul", { class: "list" }, d.runs.map((x) => h("li", {},
        h("div", { class: "grow" }, h("a", { href: "#/mail/laeufe/" + x.id, class: "title" }, fmtDT(x.started)), h("div", { class: "sub" }, x.started_by, " · ", x.found, " gefunden, ", x.skipped, " übersprungen, ", x.queued, " zur Freigabe, ", x.sent, " gesendet")),
        badge(RUN_STATUS, x.status)))) : emptyState("Noch nicht gelaufen", r.next_run ? "Nächster Lauf " + fmtDT(r.next_run) : "Starte sie von Hand.")),
      h("div", { class: "card" }, h("h2", {}, "Was sie macht"), h("div", { class: "row", style: { marginBottom: "12px" } }, routineBadge(r), modeBadge(r.mode)),
        h("p", {}, r.summary),
        h("p", { class: "small muted", style: { marginTop: "10px" } }, "Postfach ", r.mailbox, " · angelegt von ", r.owner, ", ", fmtDate(r.created)),
        r.next_run ? h("p", { class: "small muted" }, "Nächster Lauf: ", fmtDT(r.next_run)) : null)),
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
