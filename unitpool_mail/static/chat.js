/* Unitpool-Umgebung – Chat: Kanäle, Gruppen, Direktnachrichten, Dateien, Claude. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

// ------------------------------------------------------------ Chat
let chatState = { id: null, last: 0, timer: null };
function stopChatPoll() { clearInterval(chatState.timer); chatState.timer = null; }
const IMG_TYPES = new Set(["image/png", "image/jpeg", "image/gif", "image/webp"]);

async function uploadFile(cid, file, caption) {
  if (file.size > 25 * 1024 * 1024) throw new Error(file.name + " ist größer als 25 MB.");
  const r = await fetch("/api/chat/" + cid + "/files", { method: "POST", credentials: "same-origin", body: file,
    headers: { "X-Requested-With": "unitpool", "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(file.name), "X-Caption": encodeURIComponent(caption || "") } });
  let d = {}; try { d = await r.json(); } catch (e) { /* leer */ }
  if (!r.ok) throw new Error(d.error || ("Fehler " + r.status));
  return d;
}

function fileChip(f) {
  const url = "/api/files/" + f.id;
  return h("div", { class: "file" },
    IMG_TYPES.has(f.type) ? h("a", { href: url, download: f.name, class: "file-img" }, h("img", { src: url + "?inline=1", alt: f.name, loading: "lazy" })) : null,
    h("a", { href: url, download: f.name, class: "file-chip", "aria-label": f.name + " herunterladen" }, icon("file"), h("span", { class: "clip" }, f.name), h("span", { class: "small muted" }, fmtSize(f.size || 0)), icon("download")));
}

function peoplePicker(people, selected, disabled) {
  const box = h("div", { class: "pick" }, people.map((p) => h("label", { class: "pick-i" },
    h("input", { type: "checkbox", value: p.id, checked: selected.has(p.id), disabled: !!disabled }), h("span", {}, p.name))));
  box.values = () => [...box.querySelectorAll("input:checked")].map((i) => Number(i.value));
  return box;
}

function newChannelDialog(isPrivate, people) {
  const name = h("input", { type: "text", placeholder: isPrivate ? "bewerber-team" : "kandidaten", maxlength: 40, required: true });
  const topic = h("input", { type: "text", placeholder: "Worum geht es hier?", maxlength: 200 });
  const pick = isPrivate ? peoplePicker(people, new Set()) : null;
  const err = h("div", { class: "err", role: "alert" });
  const ok = h("button", { class: "btn primary", onclick: async () => {
    err.textContent = "";
    try {
      const r = await api("POST", "/api/chat/channels", { name: name.value, topic: topic.value, private: isPrivate, members: pick ? pick.values() : [] });
      dlg.close(); toast(isPrivate ? "Gruppe angelegt" : "Kanal angelegt"); location.hash = "#/chat/" + r.id;
    } catch (e) { err.textContent = e.message; }
  } }, isPrivate ? "Gruppe anlegen" : "Kanal anlegen");
  const dlg = openDialog(isPrivate ? "Neue Gruppe" : "Neuer Kanal für alle", [
    h("p", { class: "small muted" }, isPrivate ? "Nur die Mitglieder sehen die Gruppe, ihre Nachrichten und Dateien. Du bist automatisch dabei." : "Alle im Team sehen den Kanal."),
    field("Name", name), field("Beschreibung (freiwillig)", topic), pick ? field("Mitglieder", pick) : null, err], [ok]);
  name.focus();
}

async function membersDialog(cid, people, onChange) {
  const m = await api("GET", "/api/chat/" + cid + "/members");
  const pick = peoplePicker([{ id: ME.user.id, name: ME.user.name + " (du)" }, ...people], new Set(m.members.map((x) => x.id)), !m.can_edit);
  const err = h("div", { class: "err", role: "alert" });
  const save = m.can_edit ? h("button", { class: "btn primary", onclick: async () => {
    err.textContent = "";
    try { await api("PUT", "/api/chat/" + cid + "/members", { members: pick.values() }); dlg.close(); toast("Mitglieder gespeichert"); onChange(); }
    catch (e) { err.textContent = e.message; }
  } }, "Speichern") : null;
  const dlg = openDialog("Mitglieder der Gruppe", [h("p", { class: "small muted" }, m.can_edit ? "Wer nicht mehr angehakt ist, sieht die Gruppe nicht mehr." : "Mitglieder ändert, wer die Gruppe angelegt hat, oder ein Admin."), pick, err], save ? [save] : null);
}

async function filesDialog(cid) {
  const d = await api("GET", "/api/chat/" + cid + "/files");
  openDialog("Dateien in diesem Chat", d.files.length ? h("ul", { class: "list", style: { margin: "0 -18px" } }, d.files.map((f) => h("li", {},
    h("div", { class: "grow" }, h("a", { href: "/api/files/" + f.id, download: f.name, class: "title" }, f.name), h("div", { class: "sub" }, fmtSize(f.size), " · ", f.author || "?", " · ", fmtDT(f.created))))))
    : emptyState("Noch keine Dateien", "Mit der Büroklammer oder per Ziehen ins Fenster legst du Dateien ab."));
}

async function pageChat(m) {
  const want = m && m[1];
  let list = await api("GET", "/api/chat");
  let cid = null;
  if (want === "claude") { cid = (await api("POST", "/api/chat/claude")).id; history.replaceState(null, "", "#/chat/" + cid); list = await api("GET", "/api/chat"); }
  else if (want) cid = Number(want);
  else { const first = list.channels.find((c) => c.kind === "channel"); cid = first ? first.id : null; }

  const chanLink = (c) => h("a", { href: "#/chat/" + c.id, class: "ch" + (c.id === cid ? " on" : "") + (c.unread ? " unread" : ""), "aria-current": c.id === cid ? "page" : null },
    c.private ? icon("lock") : null, h("span", { class: "ch-n" }, c.kind === "channel" && !c.private ? "# " + c.name : c.name), c.unread && c.id !== cid ? h("span", { class: "count" }, c.unread) : null);
  const plus = (label, fn) => iconBtn("plus", label, fn, "sm tip-left");
  const people = h("select", { "aria-label": "Direktnachricht an", onchange: async (e) => {
    if (!e.target.value) return; const r = await act(() => api("POST", "/api/chat/dm", { user_id: Number(e.target.value) })); location.hash = "#/chat/" + r.id; } },
    h("option", { value: "" }, "Neue Nachricht an …"), list.people.map((p) => h("option", { value: p.id }, p.name)));
  const claudeCh = list.channels.find((c) => c.kind === "claude");
  const rail = h("div", { class: "chat-rail" },
    h("a", { href: claudeCh ? "#/chat/" + claudeCh.id : "#/chat/claude", class: "ch claude" + (claudeCh && claudeCh.id === cid ? " on" : "") },
      icon("spark"), h("span", { class: "ch-n" }, "Claude"), claudeCh && claudeCh.unread && claudeCh.id !== cid ? h("span", { class: "count" }, claudeCh.unread) : null),
    h("div", { class: "rail-h" }, h("span", {}, "Kanäle"), can("staff") ? plus("Neuen Kanal anlegen", () => newChannelDialog(false, list.people)) : null),
    list.channels.filter((c) => c.kind === "channel" && !c.private).map(chanLink),
    h("div", { class: "rail-h" }, h("span", {}, "Gruppen"), plus("Neue Gruppe anlegen", () => newChannelDialog(true, list.people))),
    list.channels.filter((c) => c.kind === "channel" && c.private).map(chanLink),
    h("div", { class: "rail-h" }, h("span", {}, "Direkt")), list.channels.filter((c) => c.kind === "dm").map(chanLink),
    h("div", { class: "rail-pick" }, people));

  if (!cid) return h("div", { class: "chat" }, rail, h("div", { class: "chat-main" }, emptyState("Kein Kanal", "Lege einen Kanal an.")));
  const data = await api("GET", "/api/chat/" + cid + "/messages");
  const ch = data.channel;
  const feed = h("div", { class: "feed", role: "log", "aria-live": "polite", "aria-label": "Nachrichten" });
  const typing = h("div", { class: "typing small muted", "aria-live": "polite" });
  let lastDay = "", lastAuthor = null, lastAt = 0;
  const addMsg = (msg) => {
    const day = fmtDate(msg.created);
    if (day !== lastDay) { feed.append(h("div", { class: "day" }, h("span", {}, day === fmtDate(Date.now() / 1000) ? "Heute" : day))); lastDay = day; lastAuthor = null; }
    const who = (msg.author || "?") + (msg.bot ? "#bot" : "");
    const grouped = lastAuthor === who && msg.created - lastAt < 300;
    feed.append(h("div", { class: "msg" + (grouped ? " cont" : "") + (msg.bot ? " bot" : "") },
      grouped ? null : h("div", { class: "msg-h" }, h("span", { class: "av" + (msg.bot ? " ai" : ""), "aria-hidden": "true" }, msg.bot ? icon("spark") : (msg.author || "?").slice(0, 1).toUpperCase()),
        h("b", {}, msg.author || "?"), msg.bot ? h("span", { class: "badge acc" }, "KI") : null, h("span", { class: "small muted" }, fmtTime(msg.created))),
      msg.body ? h("div", { class: "msg-b" }, msg.body) : null,
      msg.file_id ? h("div", { class: "msg-f" }, fileChip({ id: msg.file_id, name: msg.file_name, size: msg.file_size, type: msg.file_type })) : null));
    lastAuthor = who; lastAt = msg.created; chatState.last = Math.max(chatState.last, msg.id);
  };
  stopChatPoll();
  chatState = { id: cid, last: 0, timer: null };
  data.messages.forEach(addMsg);
  if (!data.messages.length) feed.append(emptyState(ch.kind === "claude" ? "Frag Claude etwas" : "Noch keine Nachrichten",
    ch.kind === "claude" ? "Zum Beispiel: Formuliere eine freundliche Erinnerung an einen Kunden. Claude sieht hier auch das Lagebild des Mail-Assistenten." : "Schreib die erste Nachricht oder leg eine Datei ab. Mit @claude holst du Claude dazu."));
  const setBusy = (b) => { typing.textContent = b ? "Claude schreibt …" : ""; };
  setBusy(data.claude_busy);

  const target = ch.kind === "claude" ? "Claude" : ch.kind === "channel" ? "#" + ch.name : ch.name;
  const box = h("textarea", { rows: 1, placeholder: "Nachricht an " + target + (ch.kind === "claude" ? "" : " (@claude holt Claude dazu)"), "aria-label": "Nachricht", maxlength: 4000 });
  const grow = () => { box.style.height = "auto"; box.style.height = Math.min(box.scrollHeight, 180) + "px"; };
  const sendBtn = h("button", { class: "btn primary icon-btn tip-left", type: "submit", "aria-label": "Nachricht senden", "data-tip": "Nachricht senden (Enter)" }, icon("send"));
  const poll = async () => {
    if (document.hidden || chatState.id !== cid) return;
    try {
      const r = await api("GET", "/api/chat/" + cid + "/messages?after=" + chatState.last);
      const atBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
      if (r.messages.length) { const e = feed.querySelector(".empty"); if (e) e.remove(); r.messages.forEach(addMsg); if (atBottom) feed.scrollTop = feed.scrollHeight; }
      setBusy(r.claude_busy);
    } catch (e) { /* nächster Versuch */ }
  };
  const sendFiles = async (files) => {
    for (const f of files) {
      try { typing.textContent = "Lade " + f.name + " hoch …"; await uploadFile(cid, f, ""); }
      catch (e) { toast(e.message, true); }
    }
    typing.textContent = ""; await poll(); feed.scrollTop = feed.scrollHeight;
  };
  const fileIn = h("input", { type: "file", multiple: true, hidden: true, onchange: () => { sendFiles([...fileIn.files]); fileIn.value = ""; } });
  const attach = ch.kind === "claude" ? null : iconBtn("clip", "Datei ablegen (bis 25 MB)", () => fileIn.click());
  const form = h("form", { class: "composer", onsubmit: async (e) => {
    e.preventDefault(); const body = box.value.trim(); if (!body) return;
    sendBtn.disabled = true;
    try { await api("POST", "/api/chat/" + cid + "/messages", { body }); box.value = ""; grow(); await poll(); feed.scrollTop = feed.scrollHeight; }
    catch (ex) { toast(ex.message, true); }
    sendBtn.disabled = false; box.focus();
  } }, attach, fileIn, box, sendBtn);
  box.addEventListener("input", grow);
  box.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  chatState.timer = setInterval(poll, 3000);

  const actions = [];
  if (ch.private) actions.push(h("button", { class: "btn sm", onclick: () => membersDialog(cid, list.people, () => render()) }, icon("users"), "Mitglieder"));
  if (ch.kind !== "claude") actions.push(h("button", { class: "btn sm", onclick: () => filesDialog(cid) }, icon("file"), "Dateien"));
  if (ch.kind === "channel" && can("admin")) actions.push(h("button", { class: "btn sm ghost", onclick: async () => {
    const what = ch.private ? "Gruppe" : "Kanal";
    if (!(await confirmDanger(what + " „" + ch.name + "“ archivieren?", "Der " + what + " verschwindet für alle aus der Liste, samt Nachrichten und Dateien. Zurückholen kann ihn nur ein Admin direkt in der Datenbank.", what + " archivieren"))) return;
    await act(() => api("DELETE", "/api/chat/" + cid), "Archiviert"); location.hash = "#/chat"; } }, "Archivieren"));
  const sub = ch.kind === "claude" ? "Privat. Claude liest mit, versendet aber nichts und speichert nichts." : ch.kind === "dm" ? "Direktnachricht" : ch.private ? "Gruppe, nur für Mitglieder" + (ch.topic ? " · " + ch.topic : "") : ch.topic || "Kanal für alle";
  const head = h("div", { class: "chat-head" }, h("div", { class: "grow" }, h("h1", {}, ch.kind === "channel" && !ch.private ? "# " + ch.name : ch.name), h("div", { class: "small muted" }, sub)), h("div", { class: "row" }, actions));
  const main = h("div", { class: "chat-main" }, head, feed, typing, form);
  if (attach) {
    main.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("Files")) { e.preventDefault(); main.classList.add("drop"); } });
    main.addEventListener("dragleave", (e) => { if (e.target === main) main.classList.remove("drop"); });
    main.addEventListener("drop", (e) => { e.preventDefault(); main.classList.remove("drop"); if (e.dataTransfer.files.length) sendFiles([...e.dataTransfer.files]); });
  }
  setTimeout(() => { feed.scrollTop = feed.scrollHeight; box.focus(); }, 0);
  ME.unread = Math.max(0, (ME.unread || 0) - ((list.channels.find((c) => c.id === cid) || {}).unread || 0));
  return h("div", { class: "chat" }, rail, main);
}
