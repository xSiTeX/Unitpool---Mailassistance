"""Vorlagen füllen und nach DIN 5008 setzen (Technik aus dem Claude-x-Email-Plugin)."""
import re
import time

from . import db, din5008

PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z_äöüÄÖÜß]+)\s*\}\}")
FIELDS = {
    "vorname": "Vorname des Empfängers",
    "nachname": "Nachname des Empfängers",
    "name": "Voller Name des Empfängers",
    "email": "Adresse des Empfängers",
    "firma": "Firma aus den Kontakten",
    "betreff": "Betreff der ursprünglichen Mail (ohne AW:/Re:)",
    "gesendet_am": "Datum der ursprünglichen Mail (TT.MM.JJJJ)",
    "tage": "Tage seit der ursprünglichen Mail",
    "heute": "Heutiges Datum (TT.MM.JJJJ)",
    "absender": "Name des Absenders",
    "auftrag": "Titel des Auftrags (Recruiting)",
    "kunde": "Firma des Kunden (Recruiting)",
    "kandidat": "Name des Kandidaten (Recruiting)",
    "stufe": "Nummer der Mail in der Reihe (1, 2, 3 …)",
    "termin": "Datum und Uhrzeit des Termins aus der Mail (Routinen „ab Termin“)",
}

DEFAULT_TEMPLATES = [
    {
        "name": "Erinnerung keine Antwort",
        "subject": "Erinnerung: {{betreff}}",
        "salutation": "",
        "body": "ich möchte kurz an meine Nachricht vom {{gesendet_am}} zum Thema „{{betreff}}“ erinnern.\n\n"
                "Haben Sie schon Gelegenheit gehabt, sich das anzusehen? Über eine kurze Rückmeldung "
                "freue ich mich, gern auch telefonisch.",
        "closing": "",
    },
    {
        "name": "Erinnerung Angebot",
        "subject": "Unser Angebot: {{betreff}}",
        "salutation": "",
        "body": "am {{gesendet_am}} habe ich Ihnen unser Angebot zu „{{betreff}}“ geschickt.\n\n"
                "Gibt es dazu noch Fragen oder Änderungswünsche? Ich passe es gern an und stehe für "
                "ein kurzes Gespräch zur Verfügung.",
        "closing": "",
    },
]


class TemplateError(Exception):
    pass


def clean_subject(s):
    s = (s or "").strip()
    while True:
        t = re.sub(r"^(aw|wg|re|fw|fwd|antw)\s*:\s*", "", s, flags=re.I)
        if t == s:
            return s
        s = t


def ddmmyyyy(ts):
    return time.strftime("%d.%m.%Y", time.localtime(ts))


def seed_templates():
    if db.one("SELECT COUNT(*) AS n FROM templates")["n"]:
        return
    for t in DEFAULT_TEMPLATES:
        db.x("INSERT INTO templates(name, subject, salutation, body, closing, updated) VALUES(?,?,?,?,?,?)",
             (t["name"], t["subject"], t["salutation"], t["body"], t["closing"], db.now()))


def contact_for(email):
    return db.one("SELECT * FROM contacts WHERE email=?", ((email or "").lower(),))


def split_name(name, email):
    name = (name or "").strip().strip('"')
    if "," in name:  # "Müller, Anna"
        last, first = [p.strip() for p in name.split(",", 1)]
        return first, last
    if not name or "@" in name:
        return "", ""
    parts = name.split()
    return (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (parts[0], "")


def fields_for(recipients, original_subject, sent_at, sender_name, now=None):
    """Platzhalter-Werte für eine Erinnerung. recipients: Liste von (name, email)."""
    now = now or time.time()
    name, email = recipients[0] if recipients else ("", "")
    c = contact_for(email) or {}
    first, last = split_name(name, email)
    first, last = c.get("first_name") or first, c.get("last_name") or last
    return {
        "vorname": first, "nachname": last, "name": (" ".join(x for x in (first, last) if x)),
        "email": email, "firma": c.get("company") or "",
        "betreff": clean_subject(original_subject), "gesendet_am": ddmmyyyy(sent_at),
        "tage": str(int((now - sent_at) // 86400)), "heute": ddmmyyyy(now), "absender": sender_name or "",
    }, c


def fill(text, fields, missing):
    def rep(m):
        key = m.group(1).lower()
        val = fields.get(key)
        if val is None or val == "":
            missing.add(key)
            return ""
        return val
    return PLACEHOLDER.sub(rep, text or "")


SALUTATION_STYLES = {"sehr_geehrt": "Sehr geehrte Frau Becker,", "guten_tag": "Guten Tag Frau Becker,"}


def auto_salutation(fields, contact, many, style="sehr_geehrt", du=False):
    """Anrede nach DIN 5008. style: sehr_geehrt oder guten_tag. Ohne bekanntes Geschlecht: „Guten Tag Vorname Nachname,“."""
    if many:
        return "Hallo zusammen," if du else "Guten Tag zusammen,"
    c = contact or {}
    if c.get("salutation"):
        return c["salutation"]
    first = c.get("first_name") or fields.get("vorname") or ""
    last = c.get("last_name") or fields.get("nachname") or ""
    if du and first:
        return "Hallo %s," % first
    g = (c.get("gender") or "").lower()[:1]
    if last and g in ("f", "w", "m"):
        who = ("Frau" if g in ("f", "w") else "Herr") + " " + " ".join(x for x in ((c.get("title") or "").strip(), last) if x)
        if style == "guten_tag":
            return "Guten Tag %s," % who
        return ("Sehr geehrte %s," if g in ("f", "w") else "Sehr geehrter %s,") % who
    if fields.get("name"):
        return "Guten Tag %s," % fields["name"]
    return "Guten Tag,"


# ---------------------------------------------------------------- Mail-Format je Mitarbeiter
PREF_KEYS = ("font", "font_size", "salutation_style", "closing", "show_name", "signature", "signature_html")


def default_prefs(s=None):
    s = s or db.settings()
    return {"font": s.get("font") or "Calibri", "font_size": s.get("font_size") or "11pt",
            "salutation_style": s.get("salutation_style") or "sehr_geehrt", "closing": s.get("closing") or "Freundliche Grüße",
            "show_name": True, "signature": s.get("signature") or "", "signature_html": ""}


def user_prefs(user_id, s=None):
    """Format eines Mitarbeiters: Firmen-Standard, überschrieben mit seinen eigenen Einstellungen."""
    import json
    p = default_prefs(s)
    row = db.one("SELECT data FROM mail_prefs WHERE user_id=?", (user_id,)) if user_id else None
    if row:
        own = json.loads(row["data"] or "{}")
        p.update({k: own[k] for k in PREF_KEYS if k in own})
    return p


def prefs_for_mailbox(mailbox, s=None):
    u = db.one("SELECT id FROM users WHERE mailbox=? OR email=? ORDER BY id LIMIT 1", (mailbox or "", mailbox or ""))
    return user_prefs(u["id"] if u else None, s)


def _clean_prefs(data):
    clean = {}
    for k in PREF_KEYS:
        if k not in data:
            continue
        v = data[k]
        if k == "show_name":
            clean[k] = bool(v)
        elif k == "salutation_style":
            if v not in SALUTATION_STYLES:
                raise TemplateError("Anrede: sehr_geehrt oder guten_tag.")
            clean[k] = v
        elif k == "signature_html":
            clean[k] = clean_html(str(v or ""))[:20000]
        elif k == "font_size":
            clean[k] = din5008.clean_size(str(v or "11pt"))
        else:
            clean[k] = str(v or "")[:4000]
    return clean


FORMAT_MAX = 12


def _load_raw(user_id):
    import json
    row = db.one("SELECT data FROM mail_prefs WHERE user_id=?", (user_id,))
    raw = json.loads(row["data"] or "{}") if row else {}
    raw.setdefault("presets", {})
    return raw


def _store_raw(user_id, raw):
    import json
    db.x("INSERT INTO mail_prefs(user_id, data) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET data=excluded.data",
         (user_id, json.dumps(raw, ensure_ascii=False)))


def save_prefs(user_id, data):
    """Aktuelles Format ändern. Ist ein gespeichertes Format aktiv, wird es mit geändert."""
    raw = _load_raw(user_id)
    clean = _clean_prefs(data)
    raw.update(clean)
    if raw.get("active") in raw["presets"]:
        raw["presets"][raw["active"]].update(clean)
    _store_raw(user_id, raw)
    return user_prefs(user_id)


def _format_name(name):
    name = " ".join(str(name or "").split())[:40]
    if not name:
        raise TemplateError("Bitte dem Format einen Namen geben, z. B. „Calibri 11“.")
    return name


def formats(user_id):
    """Gespeicherte Mail-Formate eines Mitarbeiters und welches gerade gilt."""
    raw = _load_raw(user_id)
    base = default_prefs()
    items = [dict(base, **{k: v for k, v in p.items() if k in PREF_KEYS}, name=n) for n, p in sorted(raw["presets"].items(), key=lambda x: x[0].lower())]
    active = raw.get("active") if raw.get("active") in raw["presets"] else None
    return {"active": active, "items": items}


def save_format(user_id, name, data):
    """Format unter einem Namen speichern und gleich verwenden (gleicher Name = überschreiben)."""
    name = _format_name(name)
    raw = _load_raw(user_id)
    if name not in raw["presets"] and len(raw["presets"]) >= FORMAT_MAX:
        raise TemplateError("Höchstens %d Formate. Lösch zuerst eins, das du nicht mehr brauchst." % FORMAT_MAX)
    clean = _clean_prefs(data)
    raw["presets"][name] = clean
    raw.update(clean)
    raw["active"] = name
    _store_raw(user_id, raw)
    return formats(user_id)


def use_format(user_id, name):
    """Zu einem gespeicherten Format wechseln: gilt ab sofort für neue Mails aus Routinen und für Claude-Texte."""
    raw = _load_raw(user_id)
    if name not in raw["presets"]:
        raise TemplateError("Das Format „%s“ gibt es nicht." % name)
    raw.update(raw["presets"][name])
    raw["active"] = name
    _store_raw(user_id, raw)
    return formats(user_id)


def delete_format(user_id, name):
    """Gespeichertes Format löschen. Das aktuelle Format bleibt, wie es ist."""
    raw = _load_raw(user_id)
    if name not in raw["presets"]:
        raise TemplateError("Das Format „%s“ gibt es nicht." % name)
    del raw["presets"][name]
    if raw.get("active") == name:
        raw["active"] = None
    _store_raw(user_id, raw)
    return formats(user_id)


ALLOWED_TAGS = {"p", "br", "b", "strong", "i", "em", "u", "a", "div"}


def clean_html(src):
    """Signatur-HTML auf wenige harmlose Elemente beschränken: Absätze, Umbrüche, fett, kursiv, Links (http, mailto, tel)."""
    import html as _html
    from html.parser import HTMLParser

    out, skip = [], [0]

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "head", "title"):
                skip[0] += 1
                return
            if skip[0] or tag not in ALLOWED_TAGS:
                return
            tag = "p" if tag == "div" else tag
            if tag == "a":
                href = dict(attrs).get("href") or ""
                if not re.match(r"^(https?://|mailto:|tel:)", href.strip(), re.I):
                    out.append("<a>")
                    return
                out.append('<a href="%s">' % _html.escape(href.strip(), quote=True))
            elif tag == "br":
                out.append("<br>")
            else:
                out.append("<%s>" % tag)

        def handle_startendtag(self, tag, attrs):
            if tag == "br" and not skip[0]:
                out.append("<br>")

        def handle_endtag(self, tag):
            if tag in ("script", "style", "head", "title"):
                skip[0] = max(0, skip[0] - 1)
                return
            if skip[0] or tag not in ALLOWED_TAGS or tag == "br":
                return
            out.append("</%s>" % ("p" if tag == "div" else tag))

        def handle_data(self, data):
            if not skip[0]:
                out.append(_html.escape(data, quote=False))

    p = P(convert_charrefs=True)
    p.feed(src or "")
    p.close()
    return "".join(out).strip()


def render(template, fields, contact=None, many=False, sender_name="", settings=None, prefs=None, du=None):
    """Gibt subject, plain, html, fixes, warnings zurück. Fehlt ein Platzhalterwert: TemplateError.
    prefs: Format des Absenders (Schrift, Anrede-Stil, Gruß, Name, Signatur). du: Du-Form erzwingen (None = aus dem Kontakt)."""
    s = settings or db.settings()
    p = prefs or default_prefs(s)
    use_du = bool(du) if du is not None else (contact or {}).get("address") == "du"
    missing = set()
    subject = fill(template.get("subject"), fields, missing)
    body_t = template.get("body_du") if use_du and (template.get("body_du") or "").strip() else template.get("body")
    body = fill(body_t, fields, missing)
    sal_t = (template.get("salutation") or "").strip()
    salutation = fill(sal_t, fields, missing) if sal_t else auto_salutation(fields, contact, many, p.get("salutation_style"), use_du)
    closing = fill(template.get("closing"), fields, missing) if (template.get("closing") or "").strip() else (p.get("closing") or "")
    unknown = [k for k in missing if k not in FIELDS]
    if unknown:
        raise TemplateError("Unbekannter Platzhalter: %s" % ", ".join("{{%s}}" % k for k in sorted(unknown)))
    if missing:
        raise TemplateError("Kein Wert für %s" % ", ".join("{{%s}}" % k for k in sorted(missing)))
    name = sender_name if p.get("show_name", True) else ""
    prof = {"name": name, "closing": closing, "signature": p.get("signature") or "",
            "signature_html": clean_html(p.get("signature_html") or ""), "language": "de"}
    c = din5008.compose({"subject": subject, "salutation": salutation, "body": body, "closing": closing.strip(),
                         "name": name, "language": "de"}, prof)
    size = din5008.clean_size(p.get("font_size") or "11pt")
    html = din5008.render_html(c["blocks"], p.get("font") or "Calibri", size, "de")
    return {"subject": c["subject"], "plain": c["plain"], "html": html,
            "fixes": c["fixes"], "warnings": c["warnings"]}


def placeholders_in(template):
    keys = set()
    for part in ("subject", "salutation", "body", "body_du", "closing"):
        keys |= {m.group(1).lower() for m in PLACEHOLDER.finditer(template.get(part) or "")}
    return sorted(keys)
