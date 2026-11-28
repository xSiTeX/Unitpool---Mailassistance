/* Unitpool-Umgebung – Recruiting-Datenbank: Kandidaten, Kunden, Aufträge, Pipeline. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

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
  const consent = d.consent.length ? h("div", { class: "card flush" }, h("ul", { class: "list" }, d.consent.map((c) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/kandidaten/" + c.id }, ((c.first_name || "") + " " + c.last_name).trim())),
    h("span", { class: "badge " + (c.consent_until < d.today ? "bad" : "warn") }, h("span", { class: "dot" }), c.consent_until < d.today ? "abgelaufen " : "bis ", fmtDate(Date.parse(c.consent_until) / 1000)))))) : null;
  const recent = d.recent.length ? h("ul", { class: "list" }, d.recent.slice(0, 5).map((a) => h("li", {},
    h("div", { class: "grow" }, h("a", { class: "title", href: "#/datenbank/" + ({ kandidat: "kandidaten", auftrag: "auftraege", kunde: "kunden" }[a.entity]) + "/" + a.entity_id }, a.label || "?"),
      h("div", { class: "sub" }, a.text)), h("span", { class: "small muted", style: { whiteSpace: "nowrap" } }, fmtRel(a.created))))) : h("div", { class: "empty" }, "Noch keine Aktivität.");
  return h("div", {},
    pageHead("Datenbank", tip("Kandidaten, Kunden und Suchaufträge von Unitpool."),
      can("staff") ? h("a", { class: "btn", href: "#/datenbank/auftraege/neu" }, icon("plus"), "Auftrag anlegen") : null,
      can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/kandidaten/neu" }, icon("plus"), "Kandidat anlegen") : null),
    h("div", { class: "rc-search" }, h("label", { for: "rc-search", class: "smart-l" }, "Suche in der Datenbank"), search, results),
    h("div", { class: "stats" }, stat(s.open_jobs, "Offene Aufträge", "#/datenbank/auftraege"), stat(s.active, "Aktive Kandidaten", "#/datenbank/kandidaten"),
      stat(s.in_process, "In heißer Phase", "#/datenbank/auftraege"), stat(s.placed_month, "Platziert in diesem Monat", "#/datenbank/kandidaten?status=platziert")),
    h("div", { class: "hub-grid" },
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Heiße Phase")), h("div", { class: "card flush" }, hot)),
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Offene Aufträge"), h("a", { href: "#/datenbank/auftraege" }, "Alle Aufträge")), h("div", { class: "card flush" }, jobsList))),
    h("div", { class: "hub-grid", style: { marginTop: "24px" } },
      h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Zuletzt passiert")), h("div", { class: "card flush" }, recent)),
      consent ? h("section", {}, h("div", { class: "sec-h" }, h("h2", {}, "Einwilligung läuft ab", tip("Datenschutz: Ohne gültige Einwilligung dürfen Kandidatendaten nicht weiter gespeichert werden."))), consent) : null));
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
        h("div", { class: "card flush" }, h("h2", {}, "Dokumente"), filesBlock("kandidat", c.id, c.files)),
        perm("mail") ? h("div", { class: "card flush" }, h("h2", {}, "Mails", tip("Mails von dieser Adresse oder mit dem Kandidaten verknüpft. Klick öffnet die Mail im Posteingang.")),
          (c.mails || []).length ? h("ul", { class: "list" }, c.mails.map((x) => h("li", {},
            h("div", { class: "grow" }, h("a", { href: "#/mail/posteingang?mail=" + x.id, class: "title" + (x.unread ? " strong" : ""), dir: "auto" }, x.subject || "(ohne Betreff)"),
              h("div", { class: "sub" }, x.from, " · ", fmtDT(x.at)))))) : h("div", { class: "empty" }, "Noch keine Mails von diesem Kandidaten.")) : null),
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
    pageHead("Aufträge", tip("Suchaufträge der Kunden mit Kandidaten-Pipeline."), can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/auftraege/neu" }, icon("plus"), "Auftrag anlegen") : null),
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
    pageHead("Kunden", tip("Firmen, für die Unitpool sucht, mit Ansprechpartnern."), can("staff") ? h("a", { class: "btn primary", href: "#/datenbank/kunden/neu" }, icon("plus"), "Kunde anlegen") : null),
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
