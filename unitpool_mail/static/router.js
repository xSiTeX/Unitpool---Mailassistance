/* Unitpool-Umgebung – Seitenwechsel und Start der Oberfläche (zuletzt laden). Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

// ------------------------------------------------------------ Router
const ROUTES = [
  [/^#?\/?$/, pageHub, "#/", "hub"],
  [/^#\/chat(?:\/(\w+))?$/, pageChat, "#/chat", "chat"],
  [/^#\/mail$/, pageOverview, "#/mail", "mail"],
  [/^#\/mail\/posteingang$/, pageInbox, "#/mail/posteingang", "mail"],
  [/^#\/mail\/posteingang\/(\d+)$/, pageInboxMail, "#/mail/posteingang", "mail"],
  [/^#\/mail\/routinen$/, pageRoutines, "#/mail/routinen", "mail"],
  [/^#\/mail\/werkstatt$/, pageWerkstatt, "#/mail/werkstatt", "mail"],
  [/^#\/mail\/werkstatt\/neu$/, () => pageWerkstattEdit(null), "#/mail/werkstatt", "mail"],
  [/^#\/mail\/werkstatt\/(\d+)$/, (m) => pageWerkstattEdit(Number(m[1])), "#/mail/werkstatt", "mail"],
  [/^#\/mail\/routinen\/neu/, () => pageRoutineForm(null), "#/mail/routinen", "mail"],
  [/^#\/mail\/routinen\/(\d+)\/bearbeiten$/, (m) => pageRoutineForm(Number(m[1])), "#/mail/routinen", "mail"],
  [/^#\/mail\/routinen\/(\d+)$/, (m) => pageRoutineDetail(Number(m[1])), "#/mail/routinen", "mail"],
  [/^#\/mail\/freigaben$/, pageOutbox, "#/mail/freigaben", "mail"],
  [/^#\/mail\/laeufe$/, pageRuns, "#/mail/laeufe", "mail"],
  [/^#\/mail\/laeufe\/(\d+)$/, (m) => pageRunDetail(Number(m[1])), "#/mail/laeufe", "mail"],
  [/^#\/mail\/vorlagen$/, pageTemplates, "#/mail/vorlagen", "mail"],
  [/^#\/mail\/vorlagen\/neu$/, () => pageTemplateForm(null), "#/mail/vorlagen", "mail"],
  [/^#\/mail\/vorlagen\/(\d+)$/, (m) => pageTemplateForm(Number(m[1])), "#/mail/vorlagen", "mail"],
  [/^#\/mail\/kontakte$/, pageContacts, "#/mail/kontakte", "mail"],
  [/^#\/datenbank$/, pageDatabase, "#/datenbank", "db"],
  [/^#\/datenbank\/kandidaten$/, pageCandidates, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/kandidaten\/(neu)$/, pageCandidateForm, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/kandidaten\/(\d+)\/bearbeiten$/, pageCandidateForm, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/kandidaten\/(\d+)$/, pageCandidate, "#/datenbank/kandidaten", "db"],
  [/^#\/datenbank\/auftraege$/, pageJobs, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/auftraege\/(neu)$/, pageJobForm, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/auftraege\/(\d+)\/bearbeiten$/, pageJobForm, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/auftraege\/(\d+)$/, pageJob, "#/datenbank/auftraege", "db"],
  [/^#\/datenbank\/kunden$/, pageCompanies, "#/datenbank/kunden", "db"],
  [/^#\/datenbank\/kunden\/(neu)$/, pageCompanyForm, "#/datenbank/kunden", "db"],
  [/^#\/datenbank\/kunden\/(\d+)\/bearbeiten$/, pageCompanyForm, "#/datenbank/kunden", "db"],
  [/^#\/datenbank\/kunden\/(\d+)$/, pageCompany, "#/datenbank/kunden", "db"],
  [/^#\/kalender$/, pageCalendar, "#/kalender", "cal"],
  [/^#\/kalender\/termin\/(neu|\d+)$/, pageEventForm, "#/kalender", "cal"],
  [/^#\/team$/, pageTeam, "#/team", "admin"],
  [/^#\/rechte$/, pageRights, "#/rechte", "admin"],
  [/^#\/protokoll$/, pageAudit, "#/protokoll", "admin"],
  [/^#\/einstellungen(?:\/(\w+))?$/, pageSettings, "#/einstellungen", "admin"],
];
const OLD = /^#\/(routinen|freigaben|laeufe|vorlagen|kontakte)(.*)$/;   // Adressen aus Version 0.4

let renderSeq = 0;
const loadbar = document.body.appendChild(h("div", { class: "loadbar", "aria-hidden": "true" }));
async function render(quiet) {
  const seq = ++renderSeq;
  const slow = quiet ? null : setTimeout(() => loadbar.classList.add("on"), 150);
  try { await renderInner(quiet, seq); } finally { clearTimeout(slow); if (seq === renderSeq) loadbar.classList.remove("on"); }
}
async function renderInner(quiet, seq) {
  if (!quiet) { clearInterval(refreshTimer); stopChatPoll(); }
  if (!ME || !ME.user) {
    clearInterval(refreshTimer); stopChatPoll();
    root.replaceChildren(authPage(ME && ME.needs_setup ? "setup" : location.hash.startsWith("#/code") ? "redeem" : location.hash.startsWith("#/admin") ? "admin" : "login"));
    const first = root.querySelector("input"); if (first) first.focus();
    return;
  }
  const old = location.hash.match(OLD);
  if (old) { location.replace("#/mail/" + old[1] + old[2]); return; }
  const hash = location.hash.split("?")[0];
  const hit = ROUTES.map(([rx, fn, nav, app]) => [hash.match(rx), fn, nav, app]).find((x) => x[0]);
  const [m, fn, nav, app] = hit || [null, pageHub, "#/", "hub"];
  CUR_APP = app;
  let content;
  try { content = await fn(m); } catch (e) { content = h("div", { class: "card" }, h("div", { class: "err" }, e.message)); }
  if (seq !== renderSeq) return;
  const scroll = window.scrollY;
  root.replaceChildren(shell(content, nav, app));
  if (quiet) window.scrollTo(0, scroll);
}

async function boot() {
  try { ME = await api("GET", "/api/me"); } catch (e) { ME = null; }
  if (ME && ME.user) startNotifications(); else clearInterval(notifTimer);
  document.title = (ME && ME.company ? ME.company : "Unitpool") + " Umgebung";
  await render();
}

window.addEventListener("hashchange", () => render());
boot();
