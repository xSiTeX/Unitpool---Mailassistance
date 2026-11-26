/* Unitpool-Umgebung – Kalender: Termine, Termin per Satz, Überschneidungen. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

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
  return h("div", {}, pageHead(isNew ? "Neuer Termin" : "Termin bearbeiten", isNew ? tip("Trag einen Termin für dich oder für Kollegen ein.") : "Angelegt von " + (ev.creator || "?") + "."), form);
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
    pageHead("Kalender", tip("Termine für dich und für Kollegen. Private Termine sehen nur die Teilnehmer."),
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
