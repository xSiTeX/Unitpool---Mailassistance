/* Unitpool-Umgebung – Anmeldung mit Zugangs-ID, Einrichtung, Admin-Login. Gemeinsame Bausteine stehen in core.js und rahmen.js. */
"use strict";

// ------------------------------------------------------------ Anmeldung
function authPage(kind) {
  const err = h("div", { class: "err", role: "alert" });
  const inputs = {};
  const inp = (name, type, label, attrs) => { inputs[name] = h("input", Object.assign({ type, name, id: "f-" + name, required: true }, attrs || {})); return field(label, inputs[name]); };
  const brand = h("img", { src: "/static/logo.png", alt: "Unitpool", class: "logo", width: 152, height: 32 });
  let title, sub, body, btn, path, switcher;
  if (kind === "setup") {
    title = "Einrichtung"; sub = "Lege das erste Admin-Konto an. Den Einrichtungs-Code zeigt das Server-Fenster beim Start.";
    body = [inp("token", "text", "Einrichtungs-Code", { autocomplete: "off" }), inp("name", "text", "Dein Name", { autocomplete: "name" }),
      inp("email", "email", "E-Mail-Adresse (= Postfach)", { autocomplete: "email" }), inp("password", "password", "Passwort (mind. 10 Zeichen)", { autocomplete: "new-password", minlength: 10 })];
    btn = "Admin-Konto anlegen"; path = "/api/setup";
  } else if (kind === "redeem") {
    title = "Zugangscode einlösen"; sub = "Den Code hast du vom Admin bekommen. Er gilt einmal und 7 Tage.";
    body = [inp("code", "text", "Zugangscode", { placeholder: "UP-XXXX-XXXX-XXXX", autocomplete: "off" }), inp("name", "text", "Dein Name", { autocomplete: "name" }),
      inp("email", "email", "Deine E-Mail-Adresse", { autocomplete: "email" }), inp("password", "password", "Passwort festlegen (mind. 10 Zeichen)", { autocomplete: "new-password", minlength: 10 })];
    btn = "Konto anlegen"; path = "/api/redeem";
    switcher = h("div", { class: "switch" }, "Schon ein Konto? ", h("a", { href: "#/" }, "Anmelden"));
  } else if (kind === "admin") {
    title = "Anmelden mit Passwort"; sub = "Für Konten mit E-Mail und Passwort (zum Beispiel das Admin-Konto aus der Einrichtung).";
    body = [inp("email", "email", "E-Mail-Adresse", { autocomplete: "username" }), inp("password", "password", "Passwort", { autocomplete: "current-password" })];
    btn = "Anmelden"; path = "/api/login";
    switcher = h("div", { class: "switch" }, h("a", { href: "#/" }, "Mit Unitpool-Zugangs-ID anmelden"));
  } else {
    title = "Anmelden"; sub = "Gib deine persönliche Unitpool-Zugangs-ID ein. Du bekommst sie von deinem Admin.";
    const idInput = h("input", { type: "password", name: "access_id", id: "f-access_id", required: true, autocomplete: "current-password",
      placeholder: "UP-XXXX-XXXX-XXXX-XXXX", spellcheck: "false", autocapitalize: "characters", class: "mono access-input", "aria-describedby": "id-hint" });
    idInput.addEventListener("input", () => {   // beim Tippen in Blöcke gliedern
      let c = idInput.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
      if (c.startsWith("UP")) c = c.slice(2);
      c = c.slice(0, 16);
      idInput.value = c ? "UP-" + c.match(/.{1,4}/g).join("-") : "";
    });
    const show = h("button", { type: "button", class: "btn sm ghost", "aria-label": "Zugangs-ID anzeigen", onclick: () => {
      const vis = idInput.type === "text"; idInput.type = vis ? "password" : "text"; show.textContent = vis ? "Anzeigen" : "Verbergen"; } }, "Anzeigen");
    inputs.access_id = idInput;
    body = [h("label", { class: "f" }, h("span", {}, "Unitpool-Zugangs-ID"), h("div", { class: "row", style: { flexWrap: "nowrap" } }, idInput, show),
      h("small", { id: "id-hint" }, "Die ID ist dein persönlicher Zugang. Gib sie nicht weiter, sie gilt wie ein Passwort."))];
    btn = "Anmelden"; path = "/api/login/id";
    switcher = h("div", { class: "switch" }, h("a", { href: "#/admin" }, "Mit E-Mail und Passwort anmelden"));
  }
  const submit = h("button", { class: "btn primary", type: "submit" }, btn);
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault(); err.textContent = ""; submit.disabled = true;
      const data = {}; for (const [k, el] of Object.entries(inputs)) data[k] = el.value;
      try { await api("POST", path, data); location.hash = "#/"; await boot(); }
      catch (ex) { err.textContent = ex.message; submit.disabled = false; }
    },
  }, body, err, submit);
  return h("div", { class: "auth" }, h("div", { class: "card" }, brand, h("h1", {}, title), h("p", { class: "muted" }, sub), h("div", { style: { height: "14px" } }), form, switcher));
}
