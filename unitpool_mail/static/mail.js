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
  const runs = d.runs.length ? h("ul", { class: "list" }, d.runs.slice(0, 5).map((r) => h("li", {},
    h("div", { class: "grow" }, h("a", { href: "#/mail/laeufe/" + r.id, class: "title" }, r.routine || "Routine"),
      h("div", { class: "sub" }, fmtDT(r.started), " · ", r.started_by, " · ", r.found, " gefunden, ", r.queued, " zur Freigabe, ", r.sent, " gesendet")),
    badge(RUN_STATUS, r.status))))
    : emptyState("Noch keine Läufe", "Sobald eine Routine läuft, steht sie hier.");
  const act_ = d.activity.length ? h("ul", { class: "list" }, d.activity.slice(0, 6).map((a) => h("li", {},
    h("div", { class: "grow" }, h("div", { class: "title", style: { fontWeight: 520 } }, a.action, a.detail ? h("span", { class: "muted" }, " · ", a.detail) : null),
      h("div", { class: "sub" }, a.user_name, " · ", fmtRel(a.at))))))
    : emptyState("Noch nichts passiert", "");
  scheduleRefresh(15000);
  return h("div", {},
    pageHead("Mail-Assistant", tip("Was läuft, was wartet, was passiert ist."),
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/routinen/neu" }, icon("plus"), "Neue Routine") : null),
    h("div", { class: "stats" }, stat(s.active, "aktive Routinen"), stat(s.pending, "warten auf Freigabe"),
      stat(s.sent_today + " / " + s.limit, "heute gesendet (Tageslimit)"), stat(s.errors, "Fehler (7 Tage)", true)),
    h("div", { class: "grid g3" },
      h("div", { class: "stack" }, h("div", { class: "card flush" }, h("h2", {}, "Routinen"), routines),
        h("div", { class: "card flush" }, h("h2", { class: "h-link" }, "Letzte Läufe", h("a", { href: "#/mail/laeufe" }, "Alle Läufe")), runs)),
      h("div", { class: "card flush" }, h("h2", { class: "h-link" }, "Aktivität", perm("protokoll") ? h("a", { href: "#/protokoll" }, "Ganzes Protokoll") : null), act_)));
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
    h("tbody", {}, d.routines.map((r) => h("tr", { class: "click", onclick: () => { location.hash = (r.kind === "skript" ? "#/mail/werkstatt/" : "#/mail/routinen/") + r.id; } },
      h("td", {}, h("b", {}, r.name), h("div", { class: "small muted" }, r.summary.length > 140 ? r.summary.slice(0, 140) + " …" : r.summary)),
      h("td", {}, r.schedule_label), h("td", {}, modeBadge(r.mode)), h("td", {}, routineBadge(r)),
      h("td", { class: "small" }, fmtDT(r.last_run)), h("td", { class: "small" }, r.owner || "–"))))))
    : h("div", { class: "card" }, emptyState("Noch keine Routine", "Beschreib oben in einem Satz, was passieren soll, oder lege sie von Hand an."));
  return h("div", {},
    pageHead("Routinen", tip("Wiederkehrende Abläufe. Feste Regeln suchen die Fälle, Claude hilft beim Anlegen. Jede Routine läuft erst, wenn ein Mensch sie freigibt."),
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
    h("p", { class: "muted small" }, "Beschreib in normalen Worten, was passieren soll.",
      tip("Wer wann welche Mail bekommt, in Stufen, im Abstand, einmalig oder als Bericht. Claude baut die Routine. Sie läuft erst, wenn du sie freigibst. Das geht auch im ",
        h("a", { href: "#/chat/claude" }, "Claude-Chat"), ".")),
    ta, h("div", { class: "row", style: { marginTop: "10px" } }, btn, ME.assistant.ok ? null : h("span", { class: "small muted" }, "Claude ist hier noch nicht verbunden: ", ME.assistant.info)), out);
}

// Ohne API-Schlüssel auf dem Server: Routinen beschreibt man Claude in der eigenen Claude-App (Konnektor Unitpool).
function claudeAppHint() {
  return h("div", { class: "card claude" }, h("h2", {}, icon("spark"), " Mit Claude erstellen"),
    h("p", { class: "muted small", style: { margin: 0 } }, "Beschreib die Routine Claude in deiner Claude-App.",
      tip("Zum Beispiel: „Kandidaten, die beim Kunden vorgestellt sind, bekommen nach 7 Tagen einen Zwischenstand.“ Claude baut sie hier als „nicht freigegeben“, du prüfst sie und gibst sie frei. Verbinden: ",
        h("a", { href: "#/einstellungen" }, "Einstellungen → Claude-Zugang"), ".")));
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
    const parts = [h("div", { class: "f" }, sel(w.art, [["zeitplan", "Zu festen Zeiten"], ["intervall", "In festem Abstand"], ["einmalig", "Einmal"], ["ereignis", "Sofort bei einem Ereignis"]],
      (v) => {
        P.wann = v === "zeitplan" ? { art: v, tage: [0, 1, 2, 3, 4], uhrzeit: "09:00" } : v === "intervall" ? { art: v, alle: 1, einheit: "tage" } : v === "ereignis" ? { art: v } : { art: v, am: "" };
        if (v === "ereignis" && !["recruiting", "posteingang"].includes(P.wen.art)) { P.wen = { art: "recruiting", phase: "interview", empfaenger: "kandidat", seit_tagen: 0 }; drawWho(); drawStages(); }
        drawWhen();
      }))];
    if (w.art === "zeitplan") {
      const on = new Set(w.tage || []);
      parts.push(h("div", { class: "row" }, h("div", { class: "seg", role: "group", "aria-label": "Wochentage" }, ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((lbl, i) => {
        const b = h("button", { type: "button", class: on.has(i) ? "on" : null, "aria-pressed": on.has(i) ? "true" : "false" }, lbl);
        b.onclick = () => { on.has(i) ? on.delete(i) : on.add(i); w.tage = [...on].sort(); b.classList.toggle("on"); b.setAttribute("aria-pressed", on.has(i)); };
        return b;
      })), h("input", { type: "time", value: w.uhrzeit || "09:00", style: { width: "120px" }, oninput: (e) => { w.uhrzeit = e.target.value; } }),
      tip("Keine Tage gewählt = täglich.")));
    } else if (w.art === "intervall") {
      parts.push(h("div", { class: "row" }, h("span", {}, "alle"), num(w.alle, (v) => { w.alle = v; }, { min: 1, style: { width: "90px" } }),
        sel(w.einheit, [["sekunden", "Sekunden"], ["minuten", "Minuten"], ["stunden", "Stunden"], ["tage", "Tage"]], (v) => { w.einheit = v; })));
    } else if (w.art === "ereignis") {
      parts.push(h("p", { class: "small muted", style: { margin: 0 } }, "Startet sofort, wenn ein Kandidat in die gewählte Phase kommt (An wen: Datenbank) ",
        "oder eine neue Mail der gewählten Kategorie eingeht (An wen: Neue Mails im Posteingang). Spätere Stufen prüft die Software alle 15 Minuten."));
    } else {
      parts.push(h("input", { type: "datetime-local", value: typeof w.am === "number" ? tsToLocal(w.am) : (w.am || "").replace(" ", "T"), oninput: (e) => { w.am = e.target.value.replace("T", " "); } }));
    }
    whenBox.replaceChildren(...parts);
  };

  // ---- An wen
  const whoBox = h("div", {});
  const drawWho = () => {
    const v = P.wen;
    const parts = [h("div", { class: "f" }, sel(v.art, [["adressen", "Feste Adressen"], ["recruiting", "Kandidaten oder Kunden aus der Datenbank"], ["postfach", "Empfänger meiner gesendeten Mails"],
      ["posteingang", "Absender neuer Mails im Posteingang"]],
      (a) => { P.wen = a === "postfach" ? { art: a, max_alter_tage: 60, nur_ohne_antwort: true } : a === "recruiting" ? { art: a, phase: "vorgestellt", empfaenger: "kandidat", seit_tagen: 0 }
        : a === "posteingang" ? { art: a, kategorien: ["bewerbung"], max_alter_tage: 14, nur_ohne_antwort: true } : { art: a, adressen: [] }; drawWho(); drawStages(); }))];
    if (v.art === "posteingang") {
      const on = new Set(v.kategorien || []);
      const cats = [["bewerbung", "Bewerbungen"], ["kandidat", "Kandidaten"], ["kunde", "Kunden"], ["termin", "Termine"], ["rechnung", "Rechnungen"], ["intern", "Intern"], ["sonstiges", "Sonstiges"]];
      parts.push(field("Bei neuen Mails in", h("div", { class: "seg wrap", role: "group", "aria-label": "Kategorien" }, cats.map(([k, lbl]) => {
        const b = h("button", { type: "button", class: on.has(k) ? "on" : null, "aria-pressed": on.has(k) ? "true" : "false" }, lbl);
        b.onclick = () => { on.has(k) ? on.delete(k) : on.add(k); v.kategorien = [...on]; b.classList.toggle("on"); b.setAttribute("aria-pressed", on.has(k)); };
        return b;
      })), "Die Mail geht als Antwort im Verlauf an den Absender. Erfasst werden nur Mails, die nach der Freigabe eingehen."),
      h("label", { class: "check" }, h("input", { type: "checkbox", checked: v.nur_ohne_antwort !== false, onchange: (e) => { v.nur_ohne_antwort = e.target.checked; } }),
        h("span", {}, "Überspringen, wenn ich schon selbst geantwortet habe")));
    } else if (v.art === "adressen") {
      parts.push(field("Adressen", h("textarea", { placeholder: "eine pro Zeile oder mit Komma", oninput: (e) => { v.adressen = e.target.value; } }, Array.isArray(v.adressen) ? v.adressen.join("\n") : (v.adressen || ""))));
    } else if (v.art === "postfach") {
      const phr = (val, set, ph) => h("textarea", { rows: 3, placeholder: ph, oninput: (e) => set(e.target.value.split("\n").map((x) => x.trim()).filter(Boolean)) },
        Array.isArray(val) ? val.join("\n") : (val || ""));
      const check = (on, label, set, hint) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: on, onchange: (e) => set(e.target.checked) }),
        h("span", {}, label, hint ? tip(hint) : null));
      const z = v.zaehlen || { stichworte: [], max: 2 };
      const setZ = () => { v.zaehlen = z.stichworte.length ? { stichworte: z.stichworte, max: z.max || 2 } : null; };
      parts.push(
        h("div", { class: "inline" }, field("Mails der letzten (Tage)", num(v.max_alter_tage, (x) => { v.max_alter_tage = x; }, { min: 1, max: 730 })),
          field("Nur wenn der Betreff enthält", txt(v.betreff_enthaelt, (x) => { v.betreff_enthaelt = x; }, { placeholder: "z. B. Angebot" }))),
        field("Nur Mails, die eines davon enthalten", phr(v.text_enthaelt, (x) => { v.text_enthaelt = x; }, "eine Formulierung pro Zeile, z. B.\nVielen Dank für die Zusendung Ihrer Unterlagen"),
          "Sucht im Betreff und im eigenen Text der Mail (ohne Zitate). Leer = alle gesendeten Mails. Mit Formulierungen zählt die jüngste passende Mail im Verlauf."),
        field("Nicht, wenn die Mail eines davon enthält", phr(v.text_nicht, (x) => { v.text_nicht = x; }, "z. B. schönes Wochenende"),
          "Für Abschlussmails, auf die keine Antwort kommt, oder für Fälle, die eine andere Routine übernimmt."),
        h("div", { class: "stack-s" },
          check(v.nur_ohne_antwort !== false, "Stopp, sobald jemand im Verlauf antwortet", (x) => { v.nur_ohne_antwort = x; },
            "Ausschalten, wenn z. B. ein „Danke“ des Kandidaten den Zwischenstand nicht verhindern soll."),
          check(!!v.antwort_firma, "Auch Mails von Kollegen derselben Firma zählen als Antwort", (x) => { v.antwort_firma = x; },
            "Gilt für Firmenadressen, nicht für gmail, web.de und Co. Ist das Thema nicht eindeutig, kommt der Fall unter „Bitte selbst prüfen“."),
          check(!!v.antwort_betreff, "Auch Mails zum selben Betreff außerhalb des Verlaufs zählen", (x) => { v.antwort_betreff = x; }),
          check(v.stopp_wenn_nachgefasst !== false, "Überspringen, wenn ich im Verlauf schon selbst wieder geschrieben habe", (x) => { v.stopp_wenn_nachgefasst = x; }),
          check(v.entwurf_da_ueberspringen !== false, "Überspringen, wenn im Verlauf schon ein Entwurf liegt", (x) => { v.entwurf_da_ueberspringen = x; }),
          check(!!v.einmal_pro_verlauf, "Verlauf auslassen, wenn ihn schon eine andere Routine bedient", (x) => { v.einmal_pro_verlauf = x; })),
        h("div", { class: "inline", style: { marginTop: "12px" } },
          field("Höchstens so viele solche Mails im Verlauf", num(z.max, (x) => { z.max = x; setZ(); }, { min: 1, max: 50 }),
            "Ab dieser Zahl kein Entwurf mehr, sondern „Bitte selbst prüfen“. Zum Beispiel höchstens 2 Zwischenstände ohne Rückmeldung."),
          field("…erkannt an (eine Formulierung pro Zeile)", phr(z.stichworte, (x) => { z.stichworte = x; setZ(); }, "z. B. kurzer Zwischenstand"))),
      h("details", {}, h("summary", { class: "small muted" }, "Weitere Filter"),
        h("div", { class: "inline", style: { marginTop: "10px" } }, field("Nicht, wenn der Betreff enthält", txt(v.betreff_nicht, (x) => { v.betreff_nicht = x; })),
          field("Nur diese Domains", txt((v.nur_domains || []).join(", "), (x) => { v.nur_domains = x; }, { placeholder: "leer = alle" }))),
        h("div", { class: "inline" }, field("Diese Domains auslassen", txt((v.domains_aus || []).join(", "), (x) => { v.domains_aus = x; })),
          field("Diese Adressen auslassen", txt((v.adressen_aus || []).join(", "), (x) => { v.adressen_aus = x; })))));
    } else {
      parts.push(h("div", { class: "inline" },
        field("Wer bekommt die Mail", sel(v.empfaenger, [["kandidat", "der Kandidat"], ["ansprechpartner", "der Ansprechpartner beim Kunden"]], (x) => { v.empfaenger = x; })),
        field("Phase in der Pipeline", sel(v.phase, PHASES, (x) => { v.phase = x; }), "Wechselt jemand die Phase, bekommt er aus dieser Routine nichts mehr.")),
      h("div", { class: "inline" },
        field("Auftrag", sel(v.auftrag_id || "", [["", "alle Aufträge"], ...jobs.map((j) => [j.id, j.title + (j.company ? " · " + j.company : "")])], (x) => { v.auftrag_id = x ? Number(x) : null; })),
        field("Mindestens so lange in der Phase (Tage)", num(v.seit_tagen || 0, (x) => { v.seit_tagen = x; }, { min: 0 }))));
    }
    whoBox.replaceChildren(...parts);
  };

  // ---- Stufen
  const stageBox = h("div", {});
  const refText = () => ({ postfach: "nach der gesendeten Mail", recruiting: "nach Beginn der Phase", adressen: "nach der Freigabe", posteingang: "nach Eingang der Mail" })[P.wen.art];
  const drawStages = () => {
    const rows = P.stufen.map((s, i) => {
      const claude = typeof s.anweisung === "string";
      const refs = [["versand", "Tage " + refText()], ...(P.wen.art === "postfach" ? [["termin", "Tage ab Termin in der Mail"]] : [])];
      if (s.bezug === "termin" && P.wen.art !== "postfach") s.bezug = "versand";
      return h("div", { class: "stage-row" },
        h("div", { class: "row", style: { flexWrap: "wrap" } },
          h("b", { style: { width: "64px" } }, "Stufe " + (i + 1)),
          num(s.nach_tagen ?? 0, (x) => { s.nach_tagen = x || 0; }, { min: s.bezug === "termin" ? -60 : 0, style: { width: "80px" }, "aria-label": "Tage" }),
          sel(s.bezug || "versand", refs, (x) => { s.bezug = x; if (x === "termin" && !s.uhrzeit) s.uhrzeit = "07:45"; drawStages(); }),
          h("span", { class: "small muted" }, "um"),
          h("input", { type: "time", value: s.uhrzeit || "", style: { width: "120px" }, "aria-label": "Uhrzeit", oninput: (e) => { s.uhrzeit = e.target.value; } }),
          tip("Leer = sobald fällig. Mit Uhrzeit: am fälligen Tag ab dieser Zeit. „Ab Termin in der Mail“ liest das Datum aus der Mail (z. B. Interviewtag); 0 = am Termintag, -1 = am Tag davor. Ist das Datum nicht eindeutig, kommt der Fall unter „Bitte selbst prüfen“."),
          P.stufen.length > 1 ? iconBtn("x", "Stufe entfernen", () => { P.stufen.splice(i, 1); drawStages(); }) : null),
        h("div", { class: "row", style: { flexWrap: "wrap", marginTop: "6px", paddingLeft: "72px" } },
          sel(claude ? "claude" : "vorlage", [["vorlage", "Text aus Vorlage"], ["claude", "Text schreibt Claude"]], (x) => {
            if (x === "claude") { s.anweisung = s.anweisung || ""; delete s.vorlage_id; } else { delete s.anweisung; } drawStages(); }),
          claude ? null : sel(s.vorlage_id || "", [...(s.vorlage_id ? [] : [["", "Vorlage wählen …"]]), ...ts.templates.map((t) => [t.id, t.name])], (x) => { s.vorlage_id = x ? Number(x) : null; })),
        claude ? h("div", { style: { paddingLeft: "72px", marginTop: "6px" } },
          h("textarea", { rows: 3, placeholder: "Anweisung an Claude, z. B. „Freundlich erinnern, konkret am Thema, 3 bis 5 Sätze, mit offener Frage am Ende.“",
            "aria-label": "Anweisung an Claude", oninput: (e) => { s.anweisung = e.target.value; } }, s.anweisung || ""),
          h("p", { class: "small muted", style: { margin: "4px 0 0" } }, "Claude schreibt den Text je Fall in deiner Claude-App.",
            tip("Die Routine legt die Fälle an. Dein Claude holt sie mit „claude_aufgaben“ ab, liest den Verlauf und schreibt nur den Hauptteil. Anrede, Gruß, Signatur und DIN 5008 setzt die Software. Die Mail wartet danach auf Freigabe oder liegt als Entwurf in Outlook, automatisch gesendet wird sie nie."))) : null);
    });
    stageBox.replaceChildren(...rows,
      h("div", { class: "row" }, h("button", { type: "button", class: "btn sm", onclick: () => { const last = P.stufen[P.stufen.length - 1]; P.stufen.push({ nach_tagen: (last ? last.nach_tagen : 0) + 7, bezug: last ? last.bezug : "versand", uhrzeit: last ? last.uhrzeit : "", vorlage_id: last ? last.vorlage_id : null }); drawStages(); } }, icon("plus"), "Stufe hinzufügen"),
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
  err, h("div", { class: "row", style: { marginTop: "4px" } }, save, previewBtn, h("a", { class: "btn ghost", href: id ? "#/mail/routinen/" + id : "#/mail/routinen" }, "Abbrechen"),
    tip("Nach dem Speichern läuft noch nichts. Du siehst die Routine mit Vorschau und gibst sie dann frei.")),
  h("div", { style: { marginTop: "16px" } }, previewBox));
  return h("div", {}, pageHead(id ? "Routine bearbeiten" : "Neue Routine", tip("Frei zusammenstellen: wann, an wen, welche Mails, wann Schluss ist.")), form);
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
  if (r.kind === "skript") { location.replace("#/mail/werkstatt/" + id); return h("div", {}); }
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
    h("h2", {}, "Noch nicht freigegeben", tip("Prüf die Vorschau unten. Erst nach der Freigabe läuft die Routine.")),
    h("p", {}, r.summary),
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
  // Vertrauen: nach vielen Freigaben in Folge ohne Verwerfen darf ein Admin die Routine selbst senden lassen
  const trustCard = !proposed && r.mode === "review" && r.status === "active" && r.trust >= r.trust_needed ? h("div", { class: "card", style: { marginBottom: "16px" } },
    h("h2", {}, icon("shield"), " Bewährt: ", r.trust, " Freigaben in Folge ohne Verwerfen"),
    h("p", { class: "muted" }, "Du hast jede Mail dieser Routine durchgewunken. Sie kann ab jetzt selbst senden, innerhalb des Tageslimits von ",
      r.daily_limit, " Mails. Not-Aus und Testmodus gelten weiter."),
    can("admin") ? h("div", { class: "row" }, h("button", { class: "btn primary", onclick: async () => {
      if (!(await confirmDanger("„" + r.name + "“ selbst senden lassen?", "Neue Mails dieser Routine gehen ohne Freigabe raus. Zurück auf Freigabe geht jederzeit über „Bearbeiten“.", "Selbst senden lassen", true))) return;
      await act(() => api("POST", "/api/routines/" + id + "/autonom"), "Routine sendet ab jetzt selbst"); render();
    } }, "Selbst senden lassen")) : h("p", { class: "small muted" }, "Einschalten kann nur ein Admin.")) : null;
  return h("div", {},
    pageHead(r.name, r.schedule_label, ...actions),
    approveCard, trustCard,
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

// ------------------------------------------------------------ Werkstatt: Routinen als Skripte
// Muster: Liste (Werkstatt) und Formular mit Seitenteil (Skript bearbeiten). Das Skript sieht aus wie Python, läuft aber in
// einer abgeschlossenen Umgebung nur mit den Bausteinen. Probelauf zeigt mit echten Daten, was passieren würde, und legt nichts an.
// Gespeichert ist ein Skript immer „nicht freigegeben“; freigeben kann, wer es angelegt hat, oder ein Admin.
const WS_START = '# Was soll passieren? Beispiel: Kandidaten im Interview bekommen nach 3 Tagen einen Zwischenstand.\n' +
  'for p in pipeline(phase="interview", seit_tagen=3):\n' +
  '    if mail(p, betreff=f"Zwischenstand: {p.auftrag}",\n' +
  '            text=f"Ihr Gespräch bei {p.kunde} ist angekommen. Wir melden uns, sobald wir etwas hören."):\n' +
  '        melden(f"{p.name}: Zwischenstand vorbereitet")\n';
const clipText = (t, n) => (t || "").length > n ? t.slice(0, n) + " …" : (t || "");

async function pageWerkstatt() {
  const d = await api("GET", "/api/werkstatt");
  const rows = d.skripte;
  const go = (id) => { location.hash = "#/mail/werkstatt/" + id; };
  const table = h("div", { class: "card flush scroll-x" }, h("table", {},
    h("thead", {}, h("tr", {}, ["Skript", "Wann", "Modus", "Status", "Letzter Lauf", "Von"].map((t) => h("th", {}, t)))),
    h("tbody", {}, rows.length ? rows.map((r) => h("tr", { class: "click", tabindex: 0, onclick: () => go(r.id), onkeydown: (e) => { if (e.key === "Enter") go(r.id); } },
      h("td", {}, h("b", {}, r.name), r.params.beschreibung ? h("div", { class: "small muted" }, clipText(r.params.beschreibung, 140)) : null),
      h("td", {}, r.schedule_label), h("td", {}, modeBadge(r.mode)), h("td", {}, routineBadge(r)),
      h("td", { class: "small" }, fmtDT(r.last_run)), h("td", { class: "small" }, r.owner_name || "–")))
      : h("tr", {}, h("td", { colspan: 6 }, emptyState("Noch kein Skript", "Sag deinem Claude, was passieren soll, oder schreib selbst eins.",
        can("staff") ? h("a", { class: "btn", href: "#/mail/werkstatt/neu" }, "Skript schreiben") : null))))));
  return h("div", {},
    pageHead("Werkstatt", tip("Routinen als kleine Skripte, wenn die festen Bausteine unter „Routinen“ nicht reichen. Der Probelauf zeigt mit echten Daten, was passieren würde, ohne etwas zu verschicken. Ein Skript läuft erst nach der Freigabe."),
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/werkstatt/neu" }, icon("plus"), "Neues Skript") : null),
    h("div", { class: "card claude", style: { marginBottom: "16px" } }, h("h2", {}, icon("spark"), " Mit Claude bauen"),
      h("p", { class: "muted small", style: { margin: 0 } }, "Sag deinem Claude (Claude Code oder Claude-App) in normalen Worten, was passieren soll. Claude liest die Bausteine, schreibt das Skript, testet es mit Probeläufen und legt es hier ab. Du prüfst und gibst frei.")),
    table);
}

async function pageWerkstattEdit(id) {
  const [d, s] = await Promise.all([api("GET", "/api/werkstatt"), id ? api("GET", "/api/werkstatt/" + id) : null]);
  const r = s ? s.skript : null;
  const mine = can("staff") && (!r || can("admin") || ME.user.id === r.created_by);
  const P = r ? JSON.parse(JSON.stringify(r.params)) : { wann: { art: "zeitplan", tage: [0, 1, 2, 3, 4], uhrzeit: "09:00" }, skript: WS_START, pro_lauf: 20, beschreibung: "" };
  let mode = r ? r.mode : "review";
  const name = h("input", { type: "text", value: r ? r.name : "", placeholder: "z. B. Zwischenstand Interview", required: true, disabled: !mine });
  const desc = h("input", { type: "text", value: P.beschreibung || "", placeholder: "Ein Satz: was das Skript tut", disabled: !mine });
  const code = h("textarea", { class: "ws-code", spellcheck: "false", autocapitalize: "off", autocomplete: "off", wrap: "off", "aria-label": "Skript", readonly: !mine }, P.skript || "");
  const gutter = h("div", { class: "ws-gutter", "aria-hidden": "true" });
  const pos = h("span", { class: "small muted" });
  let errLine = null;
  const snap = () => JSON.stringify([name.value.trim(), code.value, P.wann, P.pro_lauf, desc.value.trim(), mode]);
  let saved = r ? snap() : null;

  // ---- Editor: Zeilennummern, Tab = 4 Leerzeichen, Einrückung bleibt, Strg+Enter = Probelauf
  const drawGutter = () => {
    const n = code.value.split("\n").length;
    gutter.replaceChildren(...Array.from({ length: n }, (_, i) => h("div", { class: i + 1 === errLine ? "bad" : null }, String(i + 1))));
    gutter.scrollTop = code.scrollTop;
  };
  const caret = () => {
    const before = code.value.slice(0, code.selectionStart).split("\n");
    pos.textContent = "Zeile " + before.length + ", Spalte " + (before[before.length - 1].length + 1);
  };
  const insert = (text) => {
    code.focus();
    if (!document.execCommand || !document.execCommand("insertText", false, text)) code.setRangeText(text, code.selectionStart, code.selectionEnd, "end");
    drawGutter(); dirty();
  };
  code.addEventListener("scroll", () => { gutter.scrollTop = code.scrollTop; });
  code.addEventListener("input", () => { if (errLine) { errLine = null; } drawGutter(); caret(); dirty(); });
  code.addEventListener("click", caret);
  code.addEventListener("keyup", caret);
  code.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); tryRun(); return; }
    if (code.readOnly) return;
    if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); insert("    "); }
    if (e.key === "Enter" && !e.shiftKey) {
      const line = code.value.slice(0, code.selectionStart).split("\n").pop();
      const ind = (line.match(/^ */) || [""])[0] + (/:\s*(#.*)?$/.test(line) ? "    " : "");
      if (ind) { e.preventDefault(); insert("\n" + ind); }
    }
  });
  const goLine = (n) => {
    const lines = code.value.split("\n");
    const start = lines.slice(0, n - 1).reduce((a, l) => a + l.length + 1, 0);
    code.focus(); code.setSelectionRange(start, start + (lines[n - 1] || "").length);
    code.scrollTop = Math.max(0, (n - 4) * 20); caret();
  };

  // ---- Wann
  const PH = [["", "jede Phase"]].concat(Object.entries(d.phasen));
  const sel = (value, opts, onchange, label) => h("select", { "aria-label": label, disabled: !mine, onchange: (e) => { onchange(e.target.value); dirty(); } },
    opts.map(([v, t]) => h("option", { value: v, selected: String(v) === String(value ?? "") ? "" : null }, t)));
  const whenBox = h("div", { class: "stack-s" });
  const drawWhen = () => {
    const w = P.wann;
    const parts = [sel(w.art, [["zeitplan", "Zu festen Zeiten"], ["intervall", "In festem Abstand"], ["einmalig", "Einmal"], ["ereignis", "Sofort bei einem Ereignis"]], (v) => {
      P.wann = v === "zeitplan" ? { art: v, tage: [0, 1, 2, 3, 4], uhrzeit: "09:00" } : v === "intervall" ? { art: v, alle: 1, einheit: "tage" }
        : v === "ereignis" ? { art: v, ereignis: "phase", phase: "" } : { art: v, am: "" };
      drawWhen();
    }, "Wann")];
    if (w.art === "zeitplan") {
      const on = new Set(w.tage || []);
      parts.push(h("div", { class: "row" }, h("div", { class: "seg", role: "group", "aria-label": "Wochentage" }, ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((lbl, i) => {
        const b = h("button", { type: "button", disabled: !mine, class: on.has(i) ? "on" : null, "aria-pressed": on.has(i) ? "true" : "false" }, lbl);
        b.onclick = () => { on.has(i) ? on.delete(i) : on.add(i); w.tage = [...on].sort(); b.classList.toggle("on"); b.setAttribute("aria-pressed", on.has(i)); dirty(); };
        return b;
      })), h("input", { type: "time", "aria-label": "Uhrzeit", disabled: !mine, value: w.uhrzeit || "09:00", style: { width: "120px" }, oninput: (e) => { w.uhrzeit = e.target.value; dirty(); } })));
    } else if (w.art === "intervall") {
      parts.push(h("div", { class: "row" }, h("span", {}, "alle"), h("input", { type: "number", "aria-label": "Abstand", min: 1, disabled: !mine, value: w.alle, style: { width: "90px" }, oninput: (e) => { w.alle = Number(e.target.value); dirty(); } }),
        sel(w.einheit, [["minuten", "Minuten"], ["stunden", "Stunden"], ["tage", "Tage"]], (v) => { w.einheit = v; }, "Einheit")));
    } else if (w.art === "ereignis") {
      parts.push(h("div", { class: "row" }, sel(w.ereignis, [["phase", "Kandidat kommt in eine Phase"], ["mail", "Neue Mail im Posteingang"]], (v) => { w.ereignis = v; drawWhen(); }, "Ereignis"),
        w.ereignis === "phase" ? sel(w.phase || "", PH, (v) => { w.phase = v || null; }, "Phase") : null),
        h("p", { class: "small muted", style: { margin: 0 } }, "Im Skript steht dann ", h("code", {}, "ereignis"), " bereit (art, phase, kandidat_id, auftrag_id)."));
    } else {
      parts.push(h("input", { type: "datetime-local", "aria-label": "Zeitpunkt", disabled: !mine, value: typeof w.am === "number" ? tsToLocal(w.am) : (w.am || "").replace(" ", "T"), oninput: (e) => { w.am = e.target.value.replace("T", " "); dirty(); } }));
    }
    whenBox.replaceChildren(...parts);
  };
  drawWhen();
  const perRun = h("input", { type: "number", min: 1, max: 200, value: P.pro_lauf || 20, disabled: !mine, oninput: (e) => { P.pro_lauf = Number(e.target.value) || 20; dirty(); } });
  const modes = [["review", "Jede Mail zur Freigabe"], ["draft", "Als Entwurf ins Postfach"]].concat(d.darf_autonom || mode === "auto" ? [["auto", "Selbst senden (nur Admin)"]] : []);
  const modeSel = sel(mode, modes, (v) => { mode = v; }, "Was mit den Mails passiert");

  // ---- Seitenteil: Ergebnis · Bausteine · Fassungen
  const out = h("div", { class: "ws-out" }, h("p", { class: "muted small", style: { margin: 0 } }, "Der Probelauf führt das Skript mit den echten Daten aus und zeigt, was passieren würde. Es wird nichts angelegt und nichts verschickt. Kurzbefehl: Strg+Enter."));
  const ref = h("div", { class: "ws-ref" }, d.bausteine.map(([title, items]) => h("section", {}, h("h3", {}, title),
    items.map(([sig, txt]) => h("div", { class: "ws-item" },
      mine && /^[a-z_]+\(/.test(sig) ? h("button", { type: "button", class: "ws-sig", "data-tip": "Einfügen", onclick: () => insert(sig.split("(")[0] + "(") }, sig) : h("code", { class: "ws-sig" }, sig),
      h("div", { class: "small muted" }, txt))))),
    h("section", {}, h("h3", {}, "Beispiel"), h("pre", { class: "ws-pre" }, d.beispiel),
      mine ? h("button", { type: "button", class: "btn", onclick: () => { code.value = d.beispiel; drawGutter(); dirty(); } }, "Beispiel übernehmen") : null));
  const vers = h("div", {});
  const drawVersions = () => {
    const list = r ? r.versions : [];
    vers.replaceChildren(list.length ? h("ul", { class: "list ws-list" }, list.map((v, i) => h("li", {},
      h("div", { class: "grow" }, h("div", { class: "title" }, fmtDT(v.created), i === 0 ? " · aktuell" : ""), h("div", { class: "sub" }, v.user_name, v.note ? " · " + v.note : "")),
      mine && i > 0 ? h("button", { class: "btn", onclick: async () => {
        const x = await act(() => api("GET", "/api/werkstatt/" + id + "/versionen/" + v.id));
        if (!x) return;
        code.value = x.source; if (x.wann && x.wann.art) { P.wann = x.wann; drawWhen(); }
        drawGutter(); dirty(); toast("Fassung geladen. Zum Übernehmen speichern.");
      } }, "Laden") : null))) : emptyState("Noch keine Fassungen", "Jedes Speichern legt eine Fassung an."));
  };
  drawVersions();
  const panes = { out, ref, vers };
  const paneBox = h("div", { class: "ws-pane" }, out);
  const tabs = h("div", { class: "seg", role: "tablist", "aria-label": "Seitenteil" }, [["out", "Ergebnis"], ["ref", "Bausteine"]].concat(r ? [["vers", "Fassungen"]] : []).map(([k, t], i) => {
    const b = h("button", { type: "button", role: "tab", class: i === 0 ? "on" : null, "aria-selected": i === 0 ? "true" : "false" }, t);
    b.onclick = () => { showPane(k); };
    b.dataset.k = k;
    return b;
  }));
  const showPane = (k) => {
    for (const b of tabs.children) { const on = b.dataset.k === k; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false"); }
    paneBox.replaceChildren(panes[k]);
  };

  const showResult = (res) => {
    errLine = res.ok ? null : res.zeile; drawGutter();
    const mails = res.mails.map((m) => h("details", { class: "ws-mail" },
      h("summary", {}, h("span", { class: "grow clip" }, h("b", {}, m.an), " · ", m.betreff), m.claude ? h("span", { class: "badge" }, "Claude schreibt") : null, m.antwort ? h("span", { class: "badge" }, "Antwort") : null),
      h("pre", { class: "ws-pre", dir: "auto" }, m.text)));
    out.replaceChildren(...[
      res.ok ? h("p", { class: "ws-status ok" }, icon("check"), " Ohne Fehler · ", res.mails.length, " Mail", res.mails.length === 1 ? "" : "s", " · ",
        res.uebersprungen.length, " übersprungen · ", res.ms, " ms")
        : h("div", { class: "ws-status bad", role: "alert" }, h("b", {}, res.fehler), res.zeile ? h("button", { type: "button", class: "btn", onclick: () => goLine(res.zeile) }, "Zu Zeile " + res.zeile) : null,
          h("p", { class: "small muted", style: { margin: "6px 0 0" } }, "Bei einem Fehler passiert im echten Lauf gar nichts.")),
      mails.length ? h("section", {}, h("h3", {}, "Mails, die angelegt würden"), mails) : res.ok ? h("p", { class: "muted small" }, "Gerade würde keine Mail angelegt.") : null,
      res.uebersprungen.length ? h("section", {}, h("h3", {}, "Übersprungen"), h("ul", { class: "small muted ws-ul" }, res.uebersprungen.map((x) => h("li", {}, x.to, x.subject ? " – " + x.subject : "", ": ", h("b", {}, x.reason))))) : null,
      res.bericht.length ? h("section", {}, h("h3", {}, "Bericht an dich"), h("ul", { class: "small ws-ul" }, res.bericht.map((b) => h("li", {}, b)))) : null,
      res.notizen.length ? h("section", {}, h("h3", {}, "Notizen bei Kandidaten"), h("ul", { class: "small ws-ul" }, res.notizen.map((n) => h("li", {}, "#" + n.kandidat + ": " + n.text)))) : null,
      res.ausgabe.length ? h("section", {}, h("h3", {}, "Ausgabe"), h("pre", { class: "ws-pre" }, res.ausgabe.join("\n"))) : null].filter(Boolean));
    showPane("out");
  };
  const body = () => ({ id: r ? r.id : null, name: name.value.trim(), skript: code.value, wann: P.wann, pro_lauf: P.pro_lauf, beschreibung: desc.value.trim(), mode });
  const runBtn = h("button", { class: "btn", type: "button" }, icon("play"), "Probelauf");
  const tryRun = async () => {
    runBtn.disabled = true; out.replaceChildren(h("p", { class: "muted" }, "Probelauf läuft …")); showPane("out");
    try { showResult(await api("POST", "/api/werkstatt/probelauf", body())); }
    catch (e) { out.replaceChildren(h("div", { class: "err" }, e.message)); }
    runBtn.disabled = false;
  };
  runBtn.onclick = tryRun;
  const saveBtn = h("button", { class: "btn primary", type: "button" }, "Speichern");
  saveBtn.onclick = async () => {
    if (!name.value.trim()) { name.focus(); toast("Gib dem Skript einen Namen.", true); return; }
    const res = await act(() => r ? api("PUT", "/api/werkstatt/" + r.id, body()) : api("POST", "/api/werkstatt", body()),
      r && r.status !== "proposed" ? "Gespeichert. Es läuft erst wieder nach der Freigabe." : "Gespeichert. Noch nicht freigegeben.");
    if (!res) return;
    if (!r) { location.hash = "#/mail/werkstatt/" + res.id; return; }
    render();
  };
  const approve = async () => {
    if (r.mode === "auto" && !(await confirmDanger("„" + r.name + "“ selbst senden lassen?", "Mails gehen ohne Freigabe raus, höchstens " + r.daily_limit + " am Tag.", "Freigeben"))) return;
    if (await act(() => api("POST", "/api/routines/" + r.id + "/approve"), "Freigegeben. Das Skript läuft jetzt.")) render();
  };
  const remove = async () => {
    if (!(await confirmDanger("Skript „" + r.name + "“ löschen?", "Wartende Freigaben dieses Skripts werden verworfen. Das lässt sich nicht rückgängig machen.", "Skript löschen"))) return;
    if (await act(() => api("DELETE", "/api/routines/" + r.id), "Gelöscht")) location.hash = "#/mail/werkstatt";
  };
  const approveBtn = r && r.status === "proposed" && mine ? h("button", { class: "btn primary", type: "button", onclick: approve }, icon("check"), "Freigeben") : null;
  const dirty = () => {
    const changed = !r || snap() !== saved;
    saveBtn.disabled = !changed || !mine;
    saveBtn.classList.toggle("primary", changed);
    if (approveBtn) { approveBtn.disabled = changed; approveBtn.dataset.tip = changed ? "Erst speichern" : ""; }
  };
  const actions = [runBtn, mine ? saveBtn : null, approveBtn,
    r && r.status !== "proposed" && mine ? h("button", { class: "btn", type: "button", disabled: r.running || ME.kill_switch, onclick: () => runNow(r.id).then(() => render()) }, icon("play"), "Jetzt ausführen") : null,
    r && r.status !== "proposed" && mine ? h("button", { class: "btn", type: "button", onclick: async () => { if (await act(() => api("POST", "/api/routines/" + r.id + "/" + (r.status === "active" ? "pause" : "resume")), r.status === "active" ? "Pausiert" : "Fortgesetzt")) render(); } },
      icon(r.status === "active" ? "pause" : "play"), r.status === "active" ? "Pausieren" : "Fortsetzen") : null,
    r && mine ? h("button", { class: "btn ghost", type: "button", onclick: remove }, "Löschen") : null];

  const state = r ? h("div", { class: "row ws-state" }, routineBadge(r), modeBadge(r.mode),
    h("span", { class: "small muted" }, r.status === "proposed" ? "Läuft erst nach der Freigabe." : r.next_run ? "Nächster Lauf " + fmtDT(r.next_run) : r.params.wann.art === "ereignis" ? "Wartet auf das Ereignis." : "",
      " · von ", r.owner, " · Postfach ", r.mailbox)) : null;
  const runs = r && s.runs.length ? h("div", { class: "card flush", style: { marginTop: "16px" } }, h("h2", {}, "Läufe"), h("ul", { class: "list" }, s.runs.map((x) => h("li", {},
    h("div", { class: "grow" }, h("a", { href: "#/mail/laeufe/" + x.id, class: "title" }, fmtDT(x.started)), h("div", { class: "sub" }, x.started_by, " · ", x.queued, " zur Freigabe, ", x.sent, " gesendet", x.error ? " · " + x.error : "")),
    badge(RUN_STATUS, x.status))))) : null;
  drawGutter(); dirty();
  return h("div", {},
    pageHead(r ? r.name : "Neues Skript", tip("Schreib das Skript selbst oder lass es Claude schreiben. Probelauf zeigt, was passieren würde. Speichern legt eine Fassung an; danach ist das Skript „nicht freigegeben“, bis du es freigibst."), ...actions),
    state,
    h("div", { class: "ws" },
      h("div", { class: "ws-main" },
        h("div", { class: "card" },
          h("div", { class: "inline" }, field("Name", name), field("Beschreibung", desc)),
          h("div", { class: "ws-editor" }, gutter, code),
          h("div", { class: "row", style: { justifyContent: "space-between", marginTop: "6px" } }, pos, h("span", { class: "small muted" }, "Tab rückt ein · Strg+Enter startet den Probelauf"))),
        h("div", { class: "card" }, h("h2", {}, "Wann und wie"),
          h("div", { class: "inline3" }, h("div", { class: "f" }, h("span", {}, "Wann"), whenBox), field("Höchstens Mails je Lauf", perRun, "Auch die Tageslimits aus den Einstellungen gelten."),
            field("Mails", modeSel, "Selbst senden kann nur ein Admin einschalten.")))),
      h("div", { class: "card ws-side" }, tabs, paneBox)),
    runs);
}

// ------------------------------------------------------------ Posteingang wie Outlook
// Drei Spalten wie in Outlook: links Ordner (Kategorien, Mir zugewiesen, Nachverfolgt), Mitte die Mails (nach Tagen, oben
// „Relevant“ und „Sonstige“), rechts der Lesebereich mit Aktionen: Antworten (selbst oder Claude), Nachverfolgen, Zuweisen,
// Datenbank, Notizen. Beim Öffnen ist keine Mail gewählt. Pfeiltasten wechseln, Esc schließt. Alles nur in der Software;
// Antworten landen als Entwurf in Outlook oder unter Freigaben, gesendet wird von hier nie.
// Mailtexte sind fremder Inhalt: nur als Text einsetzen (dir=auto für gemischte Schriften wie Arabisch und Deutsch).
const SORT_SOURCE = { regel: "Regel", haiku: "Haiku", hand: "von Hand" };
const PHONE = window.matchMedia("(max-width: 760px)");
const FOLDER_ICON = { kandidat: "users", bewerbung: "file", kunde: "briefcase", termin: "calendar", rechnung: "receipt", intern: "chat",
  sonstiges: "mail", benachrichtigung: "bell", newsletter: "megaphone", automatisch: "repeat" };
const ENTITY = { kandidat: ["Kandidat", "kandidaten"], auftrag: ["Auftrag", "auftraege"], kunde: ["Kunde", "kunden"] };
let INBOX_SEL = null;
let INBOX_VIEW = { folder: "", tab: "relevant" };
window.addEventListener("hashchange", () => { if (!location.hash.startsWith("#/mail/posteingang")) INBOX_SEL = null; });

function shortTime(ts) {
  const d = new Date(ts * 1000), now = new Date();
  if (d.toDateString() === now.toDateString()) return fmtTime(ts);
  const diff = (startOfDay(now) - startOfDay(d)) / 86400000;
  if (diff < 7) return wdName(d) + " " + fmtTime(ts);
  return pad(d.getDate()) + "." + pad(d.getMonth() + 1) + "." + (d.getFullYear() !== now.getFullYear() ? String(d.getFullYear()).slice(2) : "");
}
function dayGroup(ts) {
  const now = new Date(), d = new Date(ts * 1000);
  const diff = Math.round((startOfDay(now) - startOfDay(d)) / 86400000);
  if (diff <= 0) return "Heute";
  if (diff === 1) return "Gestern";
  if (startOfDay(d) >= startOfWeek(now)) return "Diese Woche";
  if (startOfDay(d) >= addDays(startOfWeek(now), -7)) return "Letzte Woche";
  if (d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear()) return "Diesen Monat";
  return "Älter";
}

function categorySelect(m, cats, after) {
  const sel = h("select", { "aria-label": "Kategorie", disabled: !perm("mail.bearbeiten") },
    cats.map((c) => h("option", { value: c.key, selected: c.key === m.category ? "" : null }, c.label)));
  sel.onchange = async () => {
    const r = await act(() => api("PUT", "/api/inbox/" + m.id, { category: sel.value, remember: true }));
    toast("Gemerkt: Mails von " + (m.from_email || "diesem Absender") + " landen künftig in „" + r.label + "“" + (r.moved ? " (" + r.moved + " weitere umsortiert)" : ""));
    if (after) after();
  };
  return sel;
}

function senderInitials(m) {
  const n = (m.from_name || m.from_email || "?").replace(/<.*?>/g, "").trim();
  const w = n.split(/[\s@._-]+/).filter((x) => /[\p{L}\p{N}]/u.test(x));
  return ((w[0] || "?")[0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase();
}
function senderHue(m) { let x = 0; for (const c of (m.from_email || m.from_name || "")) x = (x * 31 + c.charCodeAt(0)) % 360; return x; }
function senderAvatar(m, cls) {
  return h("span", { class: "ol-av " + (cls || ""), style: "--h:" + senderHue(m), "aria-hidden": "true" }, senderInitials(m));
}

function mailParagraphs(text) {
  const parts = String(text || "").split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
  return parts.length ? parts.map((p) => h("p", { dir: "auto" }, p)) : [h("p", { class: "muted" }, "(kein Text)")];
}

// ---- Aktionen an einer Mail (Lesebereich und Handy-Seite)
function replyDialog(m, done) {
  const text = h("textarea", { rows: 7, placeholder: "z. B. „Danke, ich melde mich bis Freitag mit dem Stand beim Kunden.“" });
  const err = h("div", { class: "err" });
  const send = async (claude) => {
    err.textContent = "";
    try {
      const r = await api("POST", "/api/inbox/" + m.id + "/reply", claude ? { anweisung: text.value, ziel: "entwurf" } : { text: text.value, ziel: "entwurf" });
      dlg.close();
      toast(claude ? "Claude-Aufgabe angelegt: Sag deinem Claude „schreib meine offenen Antworten“." : r.status === "draft" ? "Entwurf liegt in Outlook" : "Antwort: " + (r.error || r.status), r.status === "error");
      if (done) done();
    } catch (e) { err.textContent = e.message; }
  };
  const own = h("button", { type: "button", class: "btn primary", onclick: () => text.value.trim().length < 10 ? (err.textContent = "Bitte mindestens einen kurzen Satz schreiben.") : send(false) }, "Als Entwurf in Outlook");
  const dlg = openDialog("Antworten an " + (m.from_name || m.from_email), [
    h("p", { class: "muted" }, "Nur den Hauptteil schreiben. Anrede, Gruß, Signatur und DIN 5008 setzt die Software in deinem Mail-Format. Gesendet wird von hier nichts: Die Antwort liegt danach als Entwurf in Outlook."),
    field("Text oder Stichpunkte für Claude", text), err,
    h("p", { class: "small muted" }, "„Claude schreiben lassen“: Was du hier einträgst, ist die Anweisung. Dein Claude schreibt die Mail mit dem Verlauf als Hintergrund.")],
  [h("button", { type: "button", class: "btn", onclick: () => send(true) }, icon("spark"), "Claude schreiben lassen"), own]);
  text.focus();
}

function followMenu(anchor, m, refresh) {
  const at = (days, hour) => { const d = addDays(startOfDay(new Date()), days); d.setHours(hour, 0, 0, 0); return sec(d); };
  const monday = () => { const d = addDays(startOfWeek(new Date()), 7); d.setHours(9, 0, 0, 0); return sec(d); };
  const set = async (due) => { await act(() => api("PUT", "/api/inbox/" + m.id + "/follow", { due, only_no_reply: true })); toast("Erinnerung " + fmtDT(due) + ", falls du bis dahin nicht geantwortet hast"); refresh(); };
  openMenu(anchor, [{ title: "Erinnern, falls keine Antwort von dir" },
    { icon: "flag", label: "Heute 17:00", onclick: () => set(at(0, 17)) },
    { icon: "flag", label: "Morgen 9:00", onclick: () => set(at(1, 9)) },
    { icon: "flag", label: "In 3 Tagen", onclick: () => set(at(3, 9)) },
    { icon: "flag", label: "Nächste Woche (Mo 9:00)", onclick: () => set(monday()) },
    { icon: "calendar", label: "Datum wählen …", onclick: () => {
      const inp = h("input", { type: "datetime-local", value: new Date(at(2, 9) * 1000 - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16) });
      const dlg = openDialog("Nachverfolgen am", [field("Zeitpunkt", inp)], [h("button", { type: "button", class: "btn", onclick: () => dlg.close() }, "Abbrechen"),
        h("button", { type: "button", class: "btn primary", onclick: () => { dlg.close(); set(sec(new Date(inp.value))); } }, "Erinnerung setzen")]);
      inp.focus();
    } },
    m.followup ? "sep" : null,
    m.followup ? { icon: "x", label: "Nicht mehr nachverfolgen", onclick: async () => { await act(() => api("DELETE", "/api/inbox/" + m.id + "/follow")); refresh(); } } : null],
  { label: "Nachverfolgen" });
}

function assignMenu(anchor, m, team, refresh) {
  const set = async (pid) => { const r = await act(() => api("PUT", "/api/inbox/" + m.id + "/assign", { person_id: pid })); toast(r.name ? "Zugewiesen an " + r.name : "Zuweisung aufgehoben"); refresh(); };
  const cur = m.assigned ? m.assigned.id : null;
  openMenu(anchor, [{ title: "Wer kümmert sich?" }, ...team.map((p) => ({ icon: "user", label: p.name + (p.id === ME.user.id ? " (ich)" : ""), on: p.id === cur, onclick: () => set(p.id) })),
    cur ? "sep" : null, cur ? { icon: "x", label: "Niemand", onclick: () => set(null) } : null], { label: "Zuweisen" });
}

function linkDialog(m, refresh) {
  const q = h("input", { type: "search", placeholder: "Name, Position oder Firma", autocomplete: "off" });
  const list = h("ul", { class: "list pick-list" });
  let t = null;
  const link = async (entity, id) => { await act(() => api("POST", "/api/inbox/" + m.id + "/link", { entity, id }), "Verknüpft"); dlg.close(); refresh(); };
  q.oninput = () => { clearTimeout(t); t = setTimeout(async () => {
    if (q.value.trim().length < 2) return list.replaceChildren();
    const r = await api("GET", "/api/rc/search?q=" + encodeURIComponent(q.value));
    const row = (entity, id, title, sub) => h("li", {}, h("div", { class: "grow" }, h("b", {}, title), sub ? h("div", { class: "sub" }, sub) : null),
      h("button", { type: "button", class: "btn sm", onclick: () => link(entity, id) }, "Verknüpfen"));
    list.replaceChildren(...r.candidates.map((c) => row("kandidat", c.id, c.name, "Kandidat · " + [c.position, c.city].filter(Boolean).join(", "))),
      ...r.jobs.map((j) => row("auftrag", j.id, j.title, "Auftrag · " + (j.company || ""))), ...r.companies.map((c) => row("kunde", c.id, c.name, "Kunde · " + (c.city || ""))));
    if (!list.children.length) list.append(h("li", { class: "muted" }, "Nichts gefunden."));
  }, 200); };
  const dlg = openDialog("Mit der Datenbank verknüpfen", [field("Suchen", q), list], null);
  q.focus();
}

function dbMenu(anchor, m, refresh) {
  const create = async (force) => {
    try {
      const r = await api("POST", "/api/inbox/" + m.id + "/candidate", { force });
      toast("Kandidat " + r.name + " angelegt"); refresh();
    } catch (e) {
      if (/schon vorhanden/i.test(e.message) && await confirmDanger("Trotzdem neu anlegen?", e.message + " Lieber verknüpfen, wenn es dieselbe Person ist.", "Neu anlegen", true)) create(true);
      else toast(e.message, true);
    }
  };
  openMenu(anchor, [{ icon: "plus", label: "Als Kandidat anlegen", onclick: () => create(false) },
    { icon: "database", label: "Mit Kandidat, Auftrag oder Kunde verknüpfen …", onclick: () => linkDialog(m, refresh) }], { label: "Datenbank" });
}

function readerView(m, cats, opts) {
  opts = opts || {};
  const edit = perm("mail.bearbeiten");
  const to = (m.to || []).map((t) => Array.isArray(t) ? (t[0] || t[1]) : (t.name || t.address || t)).filter(Boolean).join(", ");
  const refresh = opts.refresh || (() => render(true));
  const btn = (ic, label, fn, cls) => h("button", { type: "button", class: "btn sm tip-down " + (cls || "ghost"), "aria-label": label, "data-tip": cls === "primary" ? null : label,
    "aria-haspopup": cls === "mbtn" ? "menu" : null, onclick: (e) => fn(e.currentTarget) }, icon(ic), h("span", { class: "lbl", "aria-hidden": "true" }, label));
  const summaryBox = h("div", { class: "ol-summary", hidden: true });
  const summarize = async () => {
    summaryBox.hidden = false; summaryBox.replaceChildren(h("span", { class: "muted" }, "Claude fasst zusammen …"));
    try { const r = await api("POST", "/api/inbox/" + m.id + "/summary"); summaryBox.replaceChildren(h("b", {}, "Zusammenfassung"), mailParagraphs(r.summary)); }
    catch (e) { summaryBox.replaceChildren(h("span", { class: "err" }, e.message)); }
  };
  const noteInput = h("input", { type: "text", placeholder: "Notiz für dich und dein Team …", "aria-label": "Notiz", maxlength: 4000 });
  const addNote = async () => { if (!noteInput.value.trim()) return; await act(() => api("POST", "/api/inbox/" + m.id + "/notes", { text: noteInput.value })); refresh(); };
  noteInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addNote(); } });
  const chips = [
    m.assigned ? h("span", { class: "ol-chip" }, icon("user"), "Zugewiesen an ", h("b", {}, m.assigned.name)) : null,
    m.followup ? h("span", { class: "ol-chip warn" }, icon("flag"), "Nachverfolgen ", fmtDT(m.followup.due)) : null,
    ...(m.links || []).map((l) => h("a", { class: "ol-chip link", href: "#/datenbank/" + ENTITY[l.entity][1] + "/" + l.entity_id, title: l.auto ? "Erkannt an der Mail-Adresse" : "Verknüpft" },
      icon(l.entity === "kandidat" ? "users" : l.entity === "auftrag" ? "file" : "briefcase"), ENTITY[l.entity][0] + ": ", h("b", {}, l.label))),
  ].filter(Boolean);
  return [
    h("div", { class: "ol-rbar" },
      edit ? btn("reply", "Antworten", () => replyDialog(m, refresh), "primary") : null,
      edit ? btn("flag", m.followup ? "Nachverfolgt" : "Nachverfolgen", (a) => followMenu(a, m, refresh), "mbtn") : null,
      edit && opts.team ? btn("user", "Zuweisen", (a) => assignMenu(a, m, opts.team, refresh), "mbtn") : null,
      edit && perm("datenbank.bearbeiten") ? btn("database", "Datenbank", (a) => dbMenu(a, m, refresh), "mbtn") : null,
      opts.ai ? btn("spark", "Zusammenfassen", summarize) : null,
      opts.onUnread && edit ? iconBtn("mail", "Als ungelesen markieren", opts.onUnread, "sm tip-down") : null,
      h("span", { class: "grow" }),
      h("span", { class: "ol-rcat" }, h("span", { class: "cat-dot c-" + m.category, "aria-hidden": "true" }), categorySelect(m, cats, opts.after),
        tip("Sortiert: " + (SORT_SOURCE[m.source] || m.source) + (m.reason ? " · " + m.reason : "") + ". Änderst du die Kategorie, merkt sich die Software den Absender.")),
      opts.close ? iconBtn("x", "Schließen (Esc)", opts.close, "sm tip-left") : null),
    h("div", { class: "ol-rhead" },
      h("h2", { dir: "auto" }, m.subject || "(ohne Betreff)"),
      h("div", { class: "ol-rfrom" }, senderAvatar(m, "lg"),
        h("div", { class: "grow" },
          h("div", { class: "clip" }, h("b", { dir: "auto" }, m.from_name || m.from_email || "(ohne Absender)"),
            m.from_name ? h("span", { class: "muted" }, " <" + m.from_email + ">") : null),
          to ? h("div", { class: "small muted clip" }, "An: ", to) : null),
        h("span", { class: "small muted ol-rdate" }, fmtDT(m.at))),
      chips.length ? h("div", { class: "ol-chips" }, chips) : null),
    h("div", { class: "ol-rbody" }, m.error ? h("p", { class: "small err" }, m.error) : null, summaryBox,
      h("div", { class: "reader-text" }, mailParagraphs(m.text || m.preview)),
      m.notes ? h("section", { class: "ol-notes", "aria-label": "Notizen" },
        h("h3", {}, "Notizen", m.notes.length ? h("span", { class: "muted" }, " " + m.notes.length) : null),
        m.notes.map((n) => h("div", { class: "ol-note" }, h("b", {}, n.name || "?"), h("span", { class: "muted small" }, " · " + fmtRel(n.created)), h("div", { dir: "auto" }, n.text))),
        edit ? h("div", { class: "row" }, noteInput, h("button", { type: "button", class: "btn sm", onclick: addNote }, "Notiz speichern")) : null) : null),
  ];
}

async function pageInbox() {
  const d = await api("GET", "/api/inbox");
  scheduleRefresh(60000);
  const canEdit = perm("mail.bearbeiten");
  const quiet = new Set(d.quiet || []);
  const q0 = new URLSearchParams(location.hash.split("?")[1] || "");
  if (q0.get("cat") !== null) INBOX_VIEW.folder = q0.get("cat");
  if (q0.get("mail")) INBOX_SEL = Number(q0.get("mail"));       // Link aus einer Benachrichtigung
  const run = async () => { const r = await act(() => api("POST", "/api/inbox/run")); toast(r.new ? r.new + " neue Mails sortiert" : "Keine neuen Mails"); boot(); };
  const items = d.items.map((m) => Object.assign(m, { unread: !m.read_at }));
  const total = items.length;
  const SPECIAL = { zugewiesen: (m) => m.assigned_to === ME.user.id, nachverfolgt: (m) => !!m.follow_due };

  // ---- Ordner links
  const inFolder = (m, key) => !key || (SPECIAL[key] ? SPECIAL[key](m) : m.category === key);
  const folderRows = {};
  const folderItem = (key, label, ic) => {
    const n = h("span", { class: "ol-fn" });
    const a = h("button", { type: "button", class: "ol-f", onclick: () => setFolder(key) }, icon(ic), h("span", { class: "grow clip" }, label), n);
    folderRows[key] = { a, n };
    return a;
  };
  const folders = h("nav", { class: "ol-folders", "aria-label": "Ordner" },
    h("div", { class: "ol-fh" }, "Posteingang"),
    folderItem("", "Alle Mails", "inbox"),
    folderItem("zugewiesen", "Mir zugewiesen", "user"),
    folderItem("nachverfolgt", "Nachverfolgt", "flag"),
    h("div", { class: "ol-fh" }, "Kategorien"),
    d.categories.filter((c) => d.counts[c.key]).map((c) => folderItem(c.key, c.label, FOLDER_ICON[c.key] || "mail")),
    h("div", { class: "ol-fnote small muted" }, "Sortiert automatisch, nur in der Software.",
      tip("Neue Mails bekommen im Hintergrund eine Kategorie. Outlook bleibt unverändert. ",
        d.ai.on && d.ai.available ? "Unklare Mails sortiert Claude Haiku." : d.ai.available ? "Haiku ist aus (Einstellungen)." : "Feste Regeln sortieren, Haiku braucht einen API-Schlüssel.")),
    !d.enabled ? h("div", { class: "ol-fnote small muted" }, "Automatische Sortierung ist aus (Einstellungen → Posteingang).") : null);
  const phoneFolder = h("select", { class: "ol-fsel", "aria-label": "Ordner", onchange: () => setFolder(phoneFolder.value) },
    h("option", { value: "" }, "Alle Mails (" + total + ")"), h("option", { value: "zugewiesen" }, "Mir zugewiesen"), h("option", { value: "nachverfolgt" }, "Nachverfolgt"),
    d.categories.filter((c) => d.counts[c.key]).map((c) => h("option", { value: c.key }, c.label + " (" + d.counts[c.key] + ")")));
  const updateCounts = () => {
    for (const [k, r] of Object.entries(folderRows)) {
      const u = items.filter((m) => inFolder(m, k) && (SPECIAL[k] ? true : m.unread)).length;
      r.n.textContent = u || ""; r.a.classList.toggle("has-unread", !!u && !SPECIAL[k]);
    }
    tabRel.querySelector(".n").textContent = items.filter((m) => m.unread && !quiet.has(m.category)).length || "";
    tabOth.querySelector(".n").textContent = items.filter((m) => m.unread && quiet.has(m.category)).length || "";
  };

  // ---- Mails in der Mitte
  const reader = h("section", { class: "ol-reader", "aria-label": "Lesebereich", tabindex: "-1" });
  const emptyReader = () => reader.replaceChildren(h("div", { class: "ol-empty" }, icon("mail"), h("b", {}, "Wähle eine Mail aus, um sie zu lesen."), h("div", { class: "small" }, "Nichts ausgewählt")));
  const rowFor = (m) => {
    const li = h("li", { role: "option", tabindex: "-1", "aria-selected": "false", class: m.unread ? "unread" : "" },
      senderAvatar(m),
      h("div", { class: "ol-mt" },
        h("div", { class: "ol-l1" }, h("span", { class: "ol-from", dir: "auto" }, m.from_name || m.from_email || "(ohne Absender)"),
          m.follow_due ? h("span", { class: "ol-flag", title: "Nachverfolgen " + fmtDT(m.follow_due) }, icon("flag")) : null,
          h("span", { class: "ol-time" }, shortTime(m.at))),
        h("div", { class: "ol-subj", dir: "auto" }, m.subject || "(ohne Betreff)"),
        h("div", { class: "ol-l3" }, h("span", { class: "ol-prev", dir: "auto" }, m.preview || ""),
          m.assigned_name ? h("span", { class: "ol-tag", title: "Zugewiesen" }, icon("user"), m.assigned_name.split(" ")[0]) : null,
          h("span", { class: "ol-tag" }, h("span", { class: "cat-dot c-" + m.category, "aria-hidden": "true" }), m.label))));
    li._m = m;
    li.onclick = () => select(li, true);
    return li;
  };
  const rows = items.map(rowFor);
  const list = h("ul", { class: "ol-mails", role: "listbox", "aria-label": "Mails" });
  const listHead = h("div", { class: "ol-lh" });
  const tabRel = h("button", { type: "button", class: "ol-tab", onclick: () => setTab("relevant") }, "Relevant", h("span", { class: "n" }));
  const tabOth = h("button", { type: "button", class: "ol-tab", onclick: () => setTab("sonstige") }, "Sonstige", h("span", { class: "n" }));
  const tabs = h("div", { class: "ol-tabs", role: "group", "aria-label": "Relevant oder Sonstige" }, tabRel, tabOth);
  const search = h("input", { type: "search", placeholder: "Suchen", "aria-label": "Posteingang durchsuchen", oninput: () => fill() });

  const shown = () => {
    const q = search.value.trim().toLowerCase();
    const f = INBOX_VIEW.folder;
    return rows.filter((r) => {
      const m = r._m;
      if (q) return ((m.from_name || "") + " " + (m.from_email || "") + " " + (m.subject || "") + " " + (m.preview || "")).toLowerCase().includes(q);
      if (f) return inFolder(m, f);
      return INBOX_VIEW.tab === "sonstige" ? quiet.has(m.category) : !quiet.has(m.category);
    });
  };
  const folderLabel = (f) => ({ zugewiesen: "Mir zugewiesen", nachverfolgt: "Nachverfolgt" })[f] || (d.categories.find((c) => c.key === f) || {}).label || "Alle Mails";
  function fill() {
    const f = INBOX_VIEW.folder, q = search.value.trim();
    for (const [k, r] of Object.entries(folderRows)) { r.a.classList.toggle("on", k === f); r.a.setAttribute("aria-current", k === f ? "page" : "false"); }
    phoneFolder.value = f;
    tabRel.classList.toggle("on", INBOX_VIEW.tab === "relevant"); tabOth.classList.toggle("on", INBOX_VIEW.tab === "sonstige");
    tabRel.setAttribute("aria-pressed", INBOX_VIEW.tab === "relevant" ? "true" : "false"); tabOth.setAttribute("aria-pressed", INBOX_VIEW.tab === "sonstige" ? "true" : "false");
    listHead.replaceChildren(h("h2", {}, q ? "Suchergebnisse" : folderLabel(f)), !f && !q ? tabs : null);
    const vis = shown();
    const kids = [];
    let last = null;
    for (const r of vis) {
      const g = dayGroup(r._m.at);
      if (g !== last) { kids.push(h("li", { class: "ol-group", role: "presentation" }, g)); last = g; }
      kids.push(r);
    }
    list.replaceChildren(...kids);
    rows.forEach((r) => (r.tabIndex = -1));
    const cur = vis.find((r) => r._m.id === INBOX_SEL) || vis[0];
    if (cur) cur.tabIndex = 0;
    empty.hidden = !!vis.length;
    empty.replaceChildren(h("b", {}, total ? (q ? "Nichts gefunden" : "Hier ist nichts") : "Noch nichts sortiert"),
      h("div", {}, f === "zugewiesen" ? "Mails, die dir jemand zuweist, erscheinen hier." : f === "nachverfolgt" ? "Markiere eine Mail mit „Nachverfolgen“, dann erinnert dich die Software." :
        total ? (q ? "Andere Wörter versuchen." : "Neue Mails erscheinen hier, sobald sie sortiert sind.") : "Neue Mails erscheinen nach dem nächsten Hintergrund-Lauf."),
      !total && canEdit ? h("div", { style: { marginTop: "12px" } }, h("button", { class: "btn", onclick: run }, "Jetzt sortieren")) : null);
    updateCounts();
  }
  const empty = h("div", { class: "empty ol-none", hidden: true });
  function setFolder(k) { INBOX_VIEW.folder = k; history.replaceState(null, "", "#/mail/posteingang" + (k ? "?cat=" + k : "")); fill(); }
  function setTab(t) { INBOX_VIEW.tab = t; fill(); }

  const box = h("div", { class: "ol" });
  let seq = 0;
  const close = () => {
    INBOX_SEL = null; seq++;
    const was = rows.find((r) => r.getAttribute("aria-selected") === "true");
    rows.forEach((r) => r.setAttribute("aria-selected", "false"));
    box.classList.remove("reading"); emptyReader();
    if (was && was.isConnected) was.focus();
  };
  const setUnread = (m, li, on) => { m.unread = on; li.classList.toggle("unread", on); updateCounts(); };
  async function show(li) {
    const m = li._m, my = ++seq;
    const opts = { close, team: d.team, ai: d.ai.available, after: () => render(true), refresh: () => show(li).then(() => render(true)),
      onUnread: async () => { await act(() => api("PUT", "/api/inbox/" + m.id + "/read", { read: false })); setUnread(m, li, true); close(); boot(); } };
    if (my === 1 || !reader.querySelector(".ol-rhead")) reader.replaceChildren(...readerView(m, d.categories, opts));
    try {
      const full = await api("GET", "/api/inbox/" + m.id);
      if (my !== seq) return;
      reader.replaceChildren(...readerView(full, d.categories, opts));
      if (m.unread) { setUnread(m, li, false); if (ME.inbox_new) { ME.inbox_new = Math.max(0, ME.inbox_new - (quiet.has(m.category) ? 0 : 1)); document.querySelectorAll(".inbox-btn .count").forEach((c) => { c.textContent = ME.inbox_new; c.hidden = !ME.inbox_new; }); } }
    } catch (e) { /* Vorschau bleibt stehen */ }
  }
  function select(li, focus) {
    if (PHONE.matches) { location.hash = "#/mail/posteingang/" + li._m.id; return; }
    INBOX_SEL = li._m.id;
    rows.forEach((r) => { r.setAttribute("aria-selected", r === li ? "true" : "false"); r.tabIndex = r === li ? 0 : -1; });
    box.classList.add("reading");
    if (focus) li.focus();
    li.scrollIntoView({ block: "nearest" });
    show(li);
  }
  list.addEventListener("keydown", (e) => {
    const vis = shown(); const i = vis.indexOf(document.activeElement);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const n = vis[Math.max(0, Math.min(vis.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))];
      if (n) select(n, true);
    } else if (e.key === "Enter" && i >= 0) { e.preventDefault(); select(vis[i], false); reader.focus(); }
  });
  box.addEventListener("keydown", (e) => { if (e.key === "Escape" && box.classList.contains("reading") && !document.querySelector(".menu, dialog[open]") && !/SELECT|INPUT|TEXTAREA/.test(e.target.tagName)) { e.preventDefault(); close(); } });

  box.append(
    h("div", { class: "ol-bar" },
      canEdit ? h("button", { class: "btn sm", onclick: run }, icon("repeat"), "Jetzt sortieren") : null,
      h("label", { class: "search ol-search" }, icon("search"), search),
      phoneFolder),
    folders,
    h("div", { class: "ol-list" }, listHead, list, empty),
    reader);
  fill();
  const keep = !PHONE.matches && rows.find((r) => r._m.id === INBOX_SEL);
  if (keep) setTimeout(() => select(keep, false), 0); else { INBOX_SEL = null; emptyReader(); }
  return box;
}

async function pageInboxMail(m) {
  const id = Number(m[1]);
  const [full, d] = await Promise.all([api("GET", "/api/inbox/" + id), api("GET", "/api/inbox")]);
  return h("div", {},
    h("div", { class: "head" }, h("a", { href: "#/mail/posteingang", class: "btn sm ghost" }, icon("chevl"), "Posteingang")),
    h("section", { class: "ol-reader ol-page", "aria-label": "Mail" }, readerView(full, d.categories, { team: d.team, ai: d.ai.available, after: () => render(true) })));
}

// ------------------------------------------------------------ Freigaben
async function pageOutbox() {
  const status = new URLSearchParams(location.hash.split("?")[1] || "").get("status") || "pending";
  const d = await api("GET", "/api/outbox?status=" + status);
  const tabs = [["pending", "Wartend"], ["claude", "Wartet auf Claude"], ["sent", "Gesendet"], ["draft", "Entwürfe"], ["error", "Fehler"], ["discarded", "Verworfen"]];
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
    pageHead("Freigaben", tip("Mails prüfen, bevor sie rausgehen. Klick auf einen Eintrag zeigt die Mail.")),
    h("div", { class: "tabs", role: "tablist" }, tabs.map(([k, l]) => h("a", { href: "#/mail/freigaben?status=" + k, class: k === status ? "on" : null, role: "tab", "aria-selected": k === status ? "true" : "false" }, l))),
    h("div", { class: "card flush" }, toolbar, items.length ? h("ul", { class: "list" }, items) : emptyState(status === "pending" ? "Nichts wartet" : "Keine Einträge", status === "pending" ? "Neue Erinnerungen erscheinen hier nach dem nächsten Lauf." : "")));
}

// ------------------------------------------------------------ Läufe
async function pageRuns() {
  const d = await api("GET", "/api/runs");
  scheduleRefresh(15000);
  return h("div", {}, pageHead("Läufe", tip("Jeder Lauf einer Routine mit Ergebnis.")),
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
  return h("div", {}, pageHead("Vorlagen", tip("Der feste Text deiner Routine-Mails. Namen, Daten und Betreffe setzt die Software ein."),
      can("staff") ? h("a", { class: "btn primary", href: "#/mail/vorlagen/neu" }, icon("plus"), "Neue Vorlage") : null),
    h("div", { class: "card flush" }, d.templates.length ? h("ul", { class: "list" }, d.templates.map((t) => h("li", {},
      h("div", { class: "grow" }, h("a", { href: "#/mail/vorlagen/" + t.id, class: "title" }, t.name), h("div", { class: "sub" }, "Betreff: ", t.subject || "–", " · in ", t.used_by, " Routine(n)")),
      h("span", { class: "small faint" }, fmtDate(t.updated))))) : emptyState("Keine Vorlagen", "")));
}

async function pageTemplateForm(id) {
  const d = await api("GET", "/api/templates");
  const t = id ? d.templates.find((x) => x.id === id) : { name: "", subject: "", salutation: "", body: "", body_du: "", closing: "" };
  if (!t) throw new Error("Vorlage nicht gefunden.");
  const ro = !can("staff");
  const name = h("input", { type: "text", value: t.name, required: true, disabled: ro });
  const subject = h("input", { type: "text", value: t.subject, disabled: ro });
  const salutation = h("input", { type: "text", value: t.salutation || "", placeholder: "leer = automatisch (Kontakt, sonst „Guten Tag Vorname Nachname,“)", disabled: ro });
  const body = h("textarea", { style: { minHeight: "220px" }, disabled: ro }, t.body);
  body.value = t.body;
  const bodyDu = h("textarea", { style: { minHeight: "120px" }, disabled: ro, placeholder: "leer = es gibt nur die Sie-Form" });
  bodyDu.value = t.body_du || "";
  const closing = h("input", { type: "text", value: t.closing || "", placeholder: "leer = Gruß aus „Meine Mails“", disabled: ro });
  const duBox = h("input", { type: "checkbox" });
  let last = body;
  [subject, salutation, body, bodyDu, closing].forEach((el) => el.addEventListener("focus", () => { last = el; }));
  const chips = h("div", { class: "chips" }, Object.entries(d.fields).map(([k, desc]) => h("button", { type: "button", class: "chip", title: desc, disabled: ro,
    onclick: () => { const v = "{{" + k + "}}"; const s = last.selectionStart ?? last.value.length; last.value = last.value.slice(0, s) + v + last.value.slice(last.selectionEnd ?? s); last.focus(); last.selectionStart = last.selectionEnd = s + v.length; refresh(); } }, "{{" + k + "}}")));
  const prev = h("div", {});
  let timer;
  const refresh = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const r = await api("POST", "/api/templates/preview", { subject: subject.value || "AW: Angebot Lagerfläche Halle 3", salutation: salutation.value, body: body.value, body_du: bodyDu.value, closing: closing.value, du: duBox.checked });
        prev.replaceChildren(mailPreview(Object.assign({ to_label: "Anna Becker <anna.becker@example.com> (Beispiel)" }, r)),
          r.fixes.length || r.warnings.length ? h("ul", { class: "notes" }, [...r.fixes, ...r.warnings].map((f) => h("li", {}, f))) : h("p", { class: "small muted", style: { marginTop: "8px" } }, "Norm-Prüfung ohne Befund."));
      } catch (e) { prev.replaceChildren(h("div", { class: "err" }, e.message)); }
    }, 350);
  };
  [subject, salutation, body, bodyDu, closing].forEach((el) => el.addEventListener("input", refresh));
  duBox.addEventListener("change", refresh);
  refresh();
  const err = h("div", { class: "err", role: "alert" });
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = "";
      try {
        await api(id ? "PUT" : "POST", id ? "/api/templates/" + id : "/api/templates", { name: name.value, subject: subject.value, salutation: salutation.value, body: body.value, body_du: bodyDu.value, closing: closing.value });
        toast("Vorlage gespeichert"); location.hash = "#/mail/vorlagen";
      } catch (ex) { err.textContent = ex.message; }
    },
  }, field("Name", name), field("Betreff", subject, "Leer = Antwort im selben Verlauf mit „AW: …“, so wie in Outlook."), field("Anrede", salutation, "Leer = automatisch: aus den Kontakten, sonst „Guten Tag Vorname Nachname,“. Bei Du-Form „Hallo Vorname,“."),
  h("div", { class: "f" }, h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "5px" } }, "Text"), body,
    h("small", { class: "muted", style: { display: "block", marginTop: "4px" } }, "Ohne Anrede, Gruß und Unterschrift. Platzhalter einfügen:"), chips),
  field("Text in Du-Form (optional)", bodyDu, "Wird genommen, wenn der Kontakt auf „du“ steht oder im Verlauf geduzt wurde."),
  field("Gruß", closing), h("label", { class: "check" }, duBox, h("span", {}, "Vorschau in Du-Form")), err,
  ro ? null : h("div", { class: "row" }, h("button", { class: "btn primary", type: "submit" }, "Speichern"),
    h("a", { class: "btn ghost", href: "#/mail/vorlagen" }, "Abbrechen"),
    id && !t.used_by ? h("button", { type: "button", class: "btn danger", onclick: async () => { if (!(await confirmDanger("Vorlage „" + t.name + "“ löschen?", "Die Vorlage wird von keiner Routine benutzt. Das lässt sich nicht rückgängig machen.", "Vorlage löschen"))) return; await act(() => api("DELETE", "/api/templates/" + id), "Gelöscht"); location.hash = "#/mail/vorlagen"; } }, "Löschen") : null));
  return h("div", {}, pageHead(id ? t.name : "Neue Vorlage", tip("Rechts siehst du die Mail mit Beispieldaten, gesetzt nach DIN 5008.")),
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
  return h("div", {}, pageHead("Kontakte", tip("Optional: sorgt für die richtige Anrede („Sehr geehrte Frau Becker,“) und Ausnahmen.")),
    h("div", { class: "grid g3" },
      h("div", { class: "card flush scroll-x" }, d.contacts.length ? h("table", {}, h("thead", {}, h("tr", {}, ["Name", "E-Mail", "Firma", "Anrede", ""].map((t) => h("th", {}, t)))),
        h("tbody", {}, d.contacts.map((c) => h("tr", { class: "click", onclick: () => fill(c) },
          h("td", {}, [c.title, c.first_name, c.last_name].filter(Boolean).join(" ") || "–"), h("td", {}, c.email), h("td", {}, c.company || "–"),
          h("td", {}, c.address === "du" ? "du" : "Sie", c.no_reminders ? h("span", { class: "badge warn", style: { marginLeft: "6px" } }, "keine Erinnerungen") : null),
          h("td", {}, can("staff") ? h("button", { class: "btn sm ghost", onclick: async (e) => { e.stopPropagation(); if (!(await confirmDanger("Kontakt „" + c.email + "“ löschen?", "Anrede und Einstellungen für diese Adresse gehen verloren.", "Kontakt löschen"))) return; await act(() => api("DELETE", "/api/contacts/" + encodeURIComponent(c.email)), "Gelöscht"); render(); } }, "Löschen") : null)))))
        : emptyState("Keine Kontakte", "Ohne Kontakt nutzt die Software den Namen aus der Mail: „Guten Tag Anna Becker,“.")),
      can("staff") ? h("div", { class: "card" }, h("h2", {}, "Kontakt anlegen oder ändern"), form) : null));
}
