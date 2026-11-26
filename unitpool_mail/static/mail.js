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
  } else r = { name: "", kind: "no_reply", mode: "review", daily_limit: 20, params: Object.assign({}, rs.defaults.params), schedule: { days: [0, 1, 2, 3, 4], time: "09:00" }, template_id: ts.templates[0] && ts.templates[0].id };
  r.schedule = r.schedule || { days: [], time: "09:00" };
  let kind = r.kind || "no_reply";
  const P = kind === "no_reply" ? r.params : Object.assign({}, rs.defaults.params);
  const T = kind === "test_mail" ? r.params : Object.assign({}, rs.defaults.test);
  const every = h("input", { type: "number", min: 5, max: 1440, value: T.every_minutes });
  const maxMails = h("input", { type: "number", min: 1, max: 50, value: T.max_mails });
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
    name: name.value, kind, template_id: tplSel.value === "new" ? null : Number(tplSel.value), mode, daily_limit: Number(limit.value),
    mailbox: mailbox.value, schedule: kind === "no_reply" && dayOn.size ? { days: [...dayOn].sort(), time: time.value } : null,
    params: kind === "test_mail" ? { every_minutes: Number(every.value), max_mails: Number(maxMails.value) }
      : { days: Number(days.value), max_age_days: Number(maxAge.value), only_domains: only.value, exclude_domains: excl.value,
        exclude_emails: exclMails.value, subject_contains: subj.value, subject_excludes: subjNot.value },
  });
  // Art: Erinnerung (Regeln, Zeitplan, Modus) oder Testmail (Abstand, Anzahl, nur an die Testadresse)
  const replyOnly = [], testOnly = [];
  const R = (el) => (replyOnly.push(el), el), TT = (el) => (testOnly.push(el), el);
  const kinds = [["no_reply", "Erinnerung", "An alle, die auf eine gesendete Mail nicht geantwortet haben."],
    ["test_mail", "Testmail", "Im festen Abstand an deine Testadresse, stoppt von selbst. Nur Admin."]];
  const kindWrap = h("div", { class: "radio-cards", role: "radiogroup", "aria-label": "Art" });
  const drawKinds = () => {
    kindWrap.replaceChildren(...kinds.map(([v, t, s]) => {
      const dis = v === "test_mail" && !can("admin");
      return h("label", { class: (kind === v ? "on" : "") + (dis ? " disabled" : "") },
        h("input", { type: "radio", name: "kind", value: v, checked: kind === v, disabled: dis || (id && kind !== v) || null, onchange: () => { kind = v; drawKinds(); } }), h("b", {}, t), h("span", {}, s));
    }));
    replyOnly.forEach((el) => { el.hidden = kind !== "no_reply"; });
    testOnly.forEach((el) => { el.hidden = kind !== "test_mail"; });
    previewBtn.replaceChildren(icon("eye"), kind === "test_mail" ? "Vorschau der Testmail" : "Vorschau: wen würde es treffen?");
  };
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
  h("div", { class: "card", style: { marginBottom: "16px" } }, h("h2", {}, "Art"), kindWrap),
  h("div", { class: "grid g2" },
    h("div", { class: "card" }, h("h2", {}, "Was und wen"),
      field("Name", name), field("Vorlage", tplSel, newTemplate ? "Claude hat aus deinem Text eine Vorlage gemacht. Sie wird beim Speichern angelegt." : h("a", { href: "#/mail/vorlagen" }, "Vorlagen bearbeiten")),
      ...[
        h("div", { class: "inline" }, field("Erinnern nach (Tagen)", days, "ohne Antwort"), field("Ältere ignorieren ab (Tagen)", maxAge)),
        h("div", { class: "inline" }, field("Nur diese Domains", only), field("Domains ausschließen", excl)),
        field("Adressen ausschließen", exclMails),
        h("div", { class: "inline" }, field("Betreff enthält", subj), field("Betreff enthält nicht", subjNot))].map(R),
      ...[h("p", { class: "small muted" }, "Empfänger ist immer die Testadresse aus ", h("a", { href: "#/einstellungen" }, "Einstellungen"), ". Kunden bekommen nichts.")].map(TT)),
    h("div", { class: "card" }, h("h2", {}, "Wann und wie"),
      ...[h("div", {},
        h("div", { class: "f" }, h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "5px" } }, "Zeitplan"),
          h("div", { class: "row" }, h("div", { class: "seg", role: "group", "aria-label": "Wochentage" }, dayBtns), time),
          h("small", { class: "muted", style: { display: "block", marginTop: "4px" } }, "Keine Tage gewählt = nur von Hand starten.")),
        h("div", { style: { height: "12px" } }),
        h("span", { style: { display: "block", fontWeight: 580, fontSize: "13px", marginBottom: "6px" } }, "Modus"), modeWrap)].map(R),
      ...[h("div", { class: "inline" }, field("Alle (Minuten)", every, "mindestens 5"), field("Stopp nach (Mails)", maxMails, "danach pausiert die Routine"))].map(TT),
      h("div", { class: "inline" }, field("Tageslimit", limit, "höchstens so viele Mails pro Tag"), field("Postfach", mailbox, can("admin") ? "aus dem gesendet wird" : "dein eigenes Postfach")))),
  err, h("div", { class: "row", style: { marginTop: "16px" } }, save, previewBtn, h("a", { class: "btn ghost", href: id ? "#/mail/routinen/" + id : "#/mail/routinen" }, "Abbrechen")),
  h("div", { style: { marginTop: "16px" } }, previewBox));
  drawKinds();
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
  const rules = r.kind === "test_mail" ? [["Abstand", "alle " + P.every_minutes + " Minuten"], ["Stopp nach", P.max_mails + " Mails"],
    ["Empfänger", "Testadresse aus den Einstellungen"], ["Postfach", r.mailbox], ["Tageslimit", r.daily_limit], ["Angelegt von", r.owner + ", " + fmtDate(r.created)]]
    : [["Erinnert nach", P.days + " Tagen ohne Antwort"], ["Ältere ignoriert", "ab " + P.max_age_days + " Tagen"],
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
