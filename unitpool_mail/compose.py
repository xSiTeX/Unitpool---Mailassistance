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


def auto_salutation(fields, contact, many):
    if many:
        return "Guten Tag zusammen,"
    if contact and (contact.get("salutation") or (contact.get("last_name") and contact.get("gender"))):
        c = dict(contact)
        c["name"] = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or fields["name"]
        return din5008.contact_salutation(c, "de")
    if fields.get("name"):
        return "Guten Tag %s," % fields["name"]
    return "Guten Tag,"


def render(template, fields, contact=None, many=False, sender_name="", settings=None):
    """Gibt subject, plain, html, fixes, warnings zurück. Fehlt ein Platzhalterwert: TemplateError."""
    s = settings or db.settings()
    missing = set()
    subject = fill(template.get("subject"), fields, missing)
    body = fill(template.get("body"), fields, missing)
    sal_t = (template.get("salutation") or "").strip()
    salutation = fill(sal_t, fields, missing) if sal_t else auto_salutation(fields, contact, many)
    closing = fill(template.get("closing"), fields, missing) if (template.get("closing") or "").strip() else s["closing"]
    unknown = [k for k in missing if k not in FIELDS]
    if unknown:
        raise TemplateError("Unbekannter Platzhalter: %s" % ", ".join("{{%s}}" % k for k in sorted(unknown)))
    if missing:
        raise TemplateError("Kein Wert für %s" % ", ".join("{{%s}}" % k for k in sorted(missing)))
    prof = {"name": sender_name, "closing": closing, "signature": s.get("signature", ""), "language": "de"}
    c = din5008.compose({"subject": subject, "salutation": salutation, "body": body, "closing": closing,
                         "name": sender_name, "language": "de"}, prof)
    size = din5008.clean_size(s.get("font_size") or "11pt")
    html = din5008.render_html(c["blocks"], s.get("font") or "Calibri", size, "de")
    return {"subject": c["subject"], "plain": c["plain"], "html": html,
            "fixes": c["fixes"], "warnings": c["warnings"]}


def placeholders_in(template):
    keys = set()
    for part in ("subject", "salutation", "body", "closing"):
        keys |= {m.group(1).lower() for m in PLACEHOLDER.finditer(template.get(part) or "")}
    return sorted(keys)
