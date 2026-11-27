"""Mail-Anbindung. DemoProvider: Testdaten in der Datenbank, verschickt nichts.
GraphProvider: Microsoft 365 über Microsoft Graph (App-Registrierung, Client Credentials).

Einheitliches Nachrichtenformat (dict):
  id, conversation_id, direction ("out"|"in"), from_email, from_name, to [(name, email)], subject, at, auto, text
  text: Inhalt als reiner Text (gekürzt), für Stichworte, Du/Sie und Termine.
Zusätzlich: drafts(postfach, verlauf) = Entwürfe im Verlauf, search(postfach, seit, sender, query) = Mails ab einem Zeitpunkt.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

from . import config, db

AUTO_SUBJECT = re.compile(
    r"^(automatische antwort|abwesenheitsnotiz|abwesend|out of office|automatic reply|autoreply|"
    r"auto-reply|unzustellbar|undeliverable|delivery status notification|mail delivery failed)", re.I)


def is_auto(subject):
    return bool(AUTO_SUBJECT.match((subject or "").strip()))


# Massenmails: Absender ohne Menschen dahinter und Abmelde-Hinweise im Text (an echten Postfächern geprüft)
NOREPLY_SENDER = re.compile(r"(^|[._+-])(no-?reply|do-?not-?reply|donotreply|mailer-daemon|postmaster|notifications?|notify|alerts?|"
                            r"news(letter)?|marketing|mailer|bounces?|benachrichtigung(en)?|automail|system|promo(tions?)?\d*|"
                            r"recommendations?|updates?|reminders?|order-update|account-update|shipment-tracking|"
                            r"versandbestaetigung|bestellbestaetigung|friendsuggestion|[a-z_]*_updates)([._+-]|@)", re.I)
# Versand-Subdomains von Newsletter-Diensten (mail.firma.de, e.firma.com, n.firma.com …)
BULK_DOMAIN = re.compile(r"^(mail|email|e|em|m|n|news|newsletter|info|updates?|explore|ideas|discover|trx|communication|send\d*|"
                         r"mailing|campaign|crm|promo)\.", re.I)
UNSUBSCRIBE = re.compile(r"unsubscribe|abbestellen|newsletter[^\n]{0,40}abmelden|abmelden[^\n]{0,15}(<https?:|newsletter)|"
                         r"hier abmelden|vom newsletter|e-mail-einstellungen|benachrichtigungseinstellungen|manage (your )?(e-?mail )?preferences|"
                         r"email preferences|keine e-mails mehr", re.I)


PROMO_SENDER = re.compile(r"(^|[._+-])(news(letter)?|marketing|promo(tions?)?\d*|recommendations?|deals?|angebote?|offers?|"
                          r"werbung|aktion(en)?)([._+-]|@)", re.I)
PROMO_DOMAIN = re.compile(r"^(mail|email|e|em|n|news|newsletter|explore|ideas|discover|mailing|campaign|crm|promo)\.", re.I)


def bulk_kind(sender, text=""):
    """None (Mensch), "newsletter" (Werbung, Newsletter) oder "benachrichtigung" (Konto, Bestellung, Versand …)."""
    local, _, dom = (sender or "").lower().partition("@")
    unsub = bool(UNSUBSCRIBE.search((text or "")[-6000:]))
    sub = dom.count(".") >= 2
    if PROMO_SENDER.search(local + "@") or (sub and PROMO_DOMAIN.match(dom)) or unsub:
        return "newsletter"
    if NOREPLY_SENDER.search(local + "@") or (sub and BULK_DOMAIN.match(dom)):
        return "benachrichtigung"
    return None


def is_bulk(sender, text=""):
    """Newsletter, Werbung und Benachrichtigungen: keine Antwort eines Menschen."""
    return bulk_kind(sender, text) is not None


class ProviderError(Exception):
    pass


# ---------------------------------------------------------------- Demo
class DemoProvider:
    name = "demo"
    label = "Demo (Testdaten, es wird nichts verschickt)"

    def sent(self, mailbox, since, until):
        rows = db.q("SELECT * FROM demo_messages WHERE mailbox=? AND direction='out' AND at BETWEEN ? AND ?",
                    (mailbox, since, until))
        return [self._msg(r) for r in rows]

    def thread(self, mailbox, conversation_id):
        rows = db.q("SELECT * FROM demo_messages WHERE mailbox=? AND conversation_id=? AND direction!='draft' ORDER BY at",
                    (mailbox, conversation_id))
        return [self._msg(r) for r in rows]

    def drafts(self, mailbox, conversation_id):
        rows = db.q("SELECT * FROM demo_messages WHERE mailbox=? AND conversation_id=? AND direction='draft'",
                    (mailbox, conversation_id))
        return [self._msg(r) for r in rows]

    def search(self, mailbox, since, sender=None, query=None):
        sql, args = "SELECT * FROM demo_messages WHERE mailbox=? AND direction!='draft' AND at>=?", [mailbox, since]
        if sender:
            sql += " AND (lower(from_email)=? OR lower(from_email) LIKE ?)"
            args += [sender.lower(), "%@" + sender.lower().lstrip("@")]
        for word in re.findall(r"[\wäöüÄÖÜß]{3,}", query or "")[:6]:   # wie bei Outlook: alle Stichworte müssen vorkommen
            sql += " AND (lower(subject) LIKE ? OR lower(COALESCE(body,'')) LIKE ?)"
            args += ["%" + word.lower() + "%"] * 2
        return [self._msg(r) for r in db.q(sql + " ORDER BY at", args)]

    def _msg(self, r):
        kind = bulk_kind(r["from_email"], r.get("body") or "") if r["direction"] == "in" else None
        return {"id": r["id"], "conversation_id": r["conversation_id"], "direction": r["direction"],
                "from_email": r["from_email"], "from_name": r["from_name"],
                "to": [tuple(t) for t in json.loads(r["to_json"] or "[]")], "subject": r["subject"],
                "at": r["at"], "auto": bool(r["auto"]) or bool(kind), "bulk": kind, "text": r.get("body") or ""}

    def message(self, mailbox, message_id):
        r = db.one("SELECT * FROM demo_messages WHERE mailbox=? AND id=?", (mailbox, message_id))
        return self._msg(r) if r else None

    def inbox(self, mailbox, since, limit=200):
        """Eingegangene Mails ab einem Zeitpunkt, neueste zuerst."""
        rows = db.q("SELECT * FROM demo_messages WHERE mailbox=? AND direction='in' AND at>? ORDER BY at DESC LIMIT ?", (mailbox, since, limit))
        return [self._msg(r) for r in rows]

    def _store(self, mailbox, conv, mail, sender_name, direction="out"):
        return demo_add(mailbox, conv, direction, mailbox, sender_name, mail["to"], mail["subject"], db.now(), mail.get("plain") or "")

    def _conv_of(self, message_id):
        orig = db.one("SELECT conversation_id FROM demo_messages WHERE id=?", (message_id,))
        return orig["conversation_id"] if orig else "demo-" + uuid.uuid4().hex

    def send_reply(self, mailbox, message_id, mail, sender_name=""):
        return self._store(mailbox, self._conv_of(message_id), mail, sender_name)

    def draft_reply(self, mailbox, message_id, mail, sender_name=""):
        return self._store(mailbox, self._conv_of(message_id), mail, sender_name, "draft")   # Demo: Entwurf im Verlauf

    def send_new(self, mailbox, mail, sender_name=""):
        return self._store(mailbox, "demo-test-" + uuid.uuid4().hex[:8], mail, sender_name)

    def draft_new(self, mailbox, mail, sender_name=""):
        return self._store(mailbox, "demo-new-" + uuid.uuid4().hex[:8], mail, sender_name, "draft")

    def check(self):
        return True, "Demo-Daten aktiv."


DEMO_PEOPLE = [
    # (name, email, Betreff, Tage her, Antwort?, Abwesenheitsnotiz?)
    ("Anna Becker", "anna.becker@becker-bau.de", "Angebot Lagerfläche Halle 3", 23, False, False),
    ("Thomas Krüger", "t.krueger@krueger-logistik.de", "Rückfrage zur Rechnung 2026-114", 25, True, False),
    ("Sabine Wolf", "sabine.wolf@wolf-handel.de", "Termin für die Besichtigung", 30, False, True),
    ("Jonas Hoffmann", "jonas@hoffmann-it.de", "Ihre Anfrage: Container 40 Fuß", 22, False, False),
    ("Lea Schäfer", "l.schaefer@schaefer-gmbh.de", "Vertragsverlängerung 2027", 10, False, False),
    ("Markus Weber", "markus.weber@weber-transporte.de", "Angebot Stellplätze", 41, False, False),
    ("Kollegin Intern", "intern@unitpool.de", "Interne Abstimmung", 28, False, False),
    ("Petra Lange", "petra.lange@lange-co.de", "AW: Mietbeginn Lager B", 75, False, False),
]


def demo_add(mailbox, conv, direction, from_email, from_name, to, subject, at, body="", auto=False, mid=None):
    """Eine Demo-Nachricht ablegen (auch für Tests): direction out, in oder draft."""
    mid = mid or "demo-" + uuid.uuid4().hex[:12]
    db.x("INSERT INTO demo_messages(id, mailbox, conversation_id, direction, from_email, from_name, to_json, subject, at, auto, body) "
         "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (mid, mailbox, conv, direction, from_email, from_name, json.dumps([list(t) for t in to]),
                                           subject, at, 1 if auto else 0, body or ""))
    return mid


def seed_demo(mailbox):
    """Legt Beispiel-Verläufe für ein Postfach an (nur einmal)."""
    if db.one("SELECT COUNT(*) AS n FROM demo_messages WHERE mailbox=?", (mailbox,))["n"]:
        return
    now = db.now()
    own_domain = mailbox.rsplit("@", 1)[-1]
    for i, (name, email, subj, days, replied, auto) in enumerate(DEMO_PEOPLE):
        if email.endswith("@unitpool.de"):   # interner Kollege: immer die eigene Domain
            email = email.split("@")[0] + "@" + own_domain
        conv = "demo-conv-%d-%s" % (i, mailbox)
        at = now - days * 86400 - 3600 * (i + 1)
        demo_add(mailbox, conv, "out", mailbox, "", [(name, email)], subj, at, mid="demo-out-%d-%s" % (i, mailbox))
        if replied or auto:
            demo_add(mailbox, conv, "in", email, name, [("", mailbox)], ("Automatische Antwort: " if auto else "AW: ") + subj,
                     at + 86400, auto=auto, mid="demo-in-%d-%s" % (i, mailbox))


# ---------------------------------------------------------------- Microsoft Graph
GRAPH = "https://graph.microsoft.com/v1.0"
BODY_OPEN = re.compile(r"<body[^>]*>", re.I)
BODY_INNER = re.compile(r"<body[^>]*>(.*)</body>", re.I | re.S)


def merge_reply(ours, quoted):
    """Unseren Mailtext vor den von Outlook erzeugten Antwort-Entwurf (mit Zitat) setzen."""
    m = BODY_INNER.search(ours or "")
    inner = m.group(1) if m else (ours or "")
    if not quoted.strip():
        return ours
    spacer = '<p style="margin:0">&nbsp;</p>'
    if BODY_OPEN.search(quoted):
        return BODY_OPEN.sub(lambda b: b.group(0) + inner + spacer, quoted, count=1)
    return inner + spacer + quoted


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(s):
    return int(datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


class GraphProvider:
    name = "graph"
    label = "Microsoft 365 (Graph)"

    def __init__(self):
        self._token, self._exp, self._lock = None, 0, threading.Lock()

    def _get_token(self):
        with self._lock:
            if self._token and time.time() < self._exp - 120:
                return self._token
            if not (config.GRAPH_TENANT_ID and config.GRAPH_CLIENT_ID and config.GRAPH_CLIENT_SECRET):
                raise ProviderError("GRAPH_TENANT_ID, GRAPH_CLIENT_ID und GRAPH_CLIENT_SECRET fehlen.")
            data = urllib.parse.urlencode({
                "client_id": config.GRAPH_CLIENT_ID, "client_secret": config.GRAPH_CLIENT_SECRET,
                "scope": "https://graph.microsoft.com/.default", "grant_type": "client_credentials"}).encode()
            url = "https://login.microsoftonline.com/%s/oauth2/v2.0/token" % config.GRAPH_TENANT_ID
            r = self._raw("POST", url, data, {"Content-Type": "application/x-www-form-urlencoded"})
            self._token, self._exp = r["access_token"], time.time() + int(r.get("expires_in", 3600))
            return self._token

    def _raw(self, method, url, data=None, headers=None):
        req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    body = resp.read()
                    return json.loads(body) if body else {}
            except urllib.error.HTTPError as e:
                if e.code in (429, 503, 504) and attempt < 3:
                    time.sleep(min(int(e.headers.get("Retry-After") or 2 ** attempt), 30))
                    continue
                detail = e.read().decode("utf-8", "replace")[:400]
                hint = {
                    400: "Anfrage abgelehnt.",
                    401: "Anmeldung abgelehnt: Mandanten-ID, Client-ID oder geheimer Schlüssel prüfen (Schlüssel abgelaufen?).",
                    403: "Kein Zugriff auf dieses Postfach: Exchange-Rollenzuweisung prüfen. "
                         "Neue Zuweisungen wirken erst nach 30 Minuten bis 2 Stunden.",
                    404: "Postfach oder Nachricht nicht gefunden: Adresse prüfen.",
                }.get(e.code, "")
                raise ProviderError("Microsoft Graph %s. %s Details: %s" % (e.code, hint, detail))
            except urllib.error.URLError as e:
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise ProviderError("Microsoft Graph nicht erreichbar: %s" % e.reason)

    def _call(self, method, path, body=None, extra_headers=None):
        url = path if path.startswith("http") else GRAPH + path
        headers = {"Authorization": "Bearer " + self._get_token(), "Content-Type": "application/json"}
        headers.update(extra_headers or {})
        return self._raw(method, url, json.dumps(body).encode() if body is not None else None, headers)

    def _pages(self, path, limit=2000, text=False):
        out, url = [], path
        while url and len(out) < limit:
            r = self._call("GET", url, extra_headers={"Prefer": 'outlook.body-content-type="text"'} if text else None)
            out += r.get("value", [])
            url = r.get("@odata.nextLink")
        return out

    def _msg(self, m, mailbox):
        frm = (m.get("from") or {}).get("emailAddress") or {}
        addr = (frm.get("address") or "").lower()
        when = m.get("sentDateTime") or m.get("receivedDateTime")
        text = (m.get("body") or {}).get("content") or ""
        incoming = addr != mailbox.lower()
        bulk = bulk_kind(addr, text) if incoming else None
        return {"id": m["id"], "conversation_id": m.get("conversationId"),
                "direction": "in" if incoming else "out",
                "from_email": addr, "from_name": frm.get("name") or "",
                "to": [((r["emailAddress"].get("name") or ""), (r["emailAddress"].get("address") or "").lower())
                       for r in m.get("toRecipients") or []],
                "subject": m.get("subject") or "", "at": from_iso(when) if when else 0,
                "auto": is_auto(m.get("subject")) or bool(bulk), "bulk": bulk, "text": text[:8000]}

    def message(self, mailbox, message_id):
        """Eine Mail vollständig als Text (nur lesen)."""
        m = self._call("GET", self._base(mailbox) + "/messages/%s?$select=id,conversationId,subject,from,toRecipients,receivedDateTime,body"
                       % urllib.parse.quote(message_id), extra_headers={"Prefer": 'outlook.body-content-type="text"'})
        x = self._msg(m, mailbox)
        x["text"] = ((m.get("body") or {}).get("content") or "")[:30000]
        return x

    def inbox(self, mailbox, since, limit=200):
        """Eingegangene Mails ab einem Zeitpunkt (nur lesen), neueste zuerst."""
        flt = urllib.parse.quote("receivedDateTime gt %s" % iso(since))
        path = (self._base(mailbox) + "/mailFolders('inbox')/messages?$filter=%s&$top=50&$orderby=receivedDateTime%%20desc"
                "&$select=id,conversationId,subject,from,toRecipients,receivedDateTime,body" % flt)
        return [self._msg(m, mailbox) for m in self._pages(path, limit, text=True)]

    def _base(self, mailbox):
        """Firmen-Zugang (App-Rechte) spricht jedes Postfach über /users/<adresse> an."""
        return "/users/" + urllib.parse.quote(mailbox)

    def sent(self, mailbox, since, until):
        flt = urllib.parse.quote("sentDateTime ge %s and sentDateTime le %s" % (iso(since), iso(until)))
        path = (self._base(mailbox) + "/mailFolders('sentitems')/messages?$filter=%s&$top=100&$orderby=sentDateTime%%20desc"
                "&$select=id,conversationId,subject,toRecipients,sentDateTime,from,body" % flt)
        return [self._msg(m, mailbox) for m in self._pages(path, text=True)]

    def thread(self, mailbox, conversation_id):
        flt = urllib.parse.quote("conversationId eq '%s'" % conversation_id.replace("'", "''"))
        path = (self._base(mailbox) + "/messages?$filter=%s&$top=50"
                "&$select=id,conversationId,subject,from,toRecipients,sentDateTime,receivedDateTime,isDraft,body" % flt)
        msgs = [m for m in self._pages(path, 200, text=True) if not m.get("isDraft")]
        return sorted((self._msg(m, mailbox) for m in msgs), key=lambda m: m["at"])

    def drafts(self, mailbox, conversation_id):
        flt = urllib.parse.quote("conversationId eq '%s'" % conversation_id.replace("'", "''"))
        path = self._base(mailbox) + "/mailFolders('drafts')/messages?$filter=%s&$top=20&$select=id,conversationId,subject,toRecipients,from" % flt
        return [self._msg(m, mailbox) for m in self._pages(path, 40)]

    def search(self, mailbox, since, sender=None, query=None):
        """Mails ab einem Zeitpunkt, nach Absender (Adresse oder Domain) und/oder Stichworten (Betreff und Text)."""
        kql = ["received>=%s" % datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m-%d")]
        if sender:
            kql.append("from:%s" % re.sub(r"[^\w@.\-]", "", sender))
        if query:
            kql += re.findall(r"[\wäöüÄÖÜß]{3,}", query)[:6]   # Stichworte, alle müssen vorkommen
        path = (self._base(mailbox) + '/messages?$search=%s&$top=50&$select=id,conversationId,subject,from,toRecipients,'
                'sentDateTime,receivedDateTime,isDraft,body' % urllib.parse.quote('"%s"' % " AND ".join(kql)))
        msgs = [m for m in self._pages(path, 100, text=True) if not m.get("isDraft")]
        return [x for x in (self._msg(m, mailbox) for m in msgs) if x["at"] >= since]

    def _reply_draft(self, mailbox, message_id, mail):
        """Antwort im selben Verlauf: Outlook legt den Entwurf mit zitierter Originalmail an,
        unser Text kommt davor. Empfänger setzen wir selbst (Antwort auf eigene Mail ginge sonst an uns)."""
        base = self._base(mailbox)
        d = self._call("POST", "%s/messages/%s/createReply" % (base, urllib.parse.quote(message_id)), {})
        quoted = ((d.get("body") or {}).get("content") or "")
        self._call("PATCH", "%s/messages/%s" % (base, urllib.parse.quote(d["id"])), {
            "subject": mail["subject"],
            "body": {"contentType": "HTML", "content": merge_reply(mail["html"], quoted)},
            "toRecipients": [{"emailAddress": {"address": e, "name": n}} for n, e in mail["to"]]})
        return d["id"]

    def draft_reply(self, mailbox, message_id, mail, sender_name=""):
        return self._reply_draft(mailbox, message_id, mail)

    def send_reply(self, mailbox, message_id, mail, sender_name=""):
        did = self._reply_draft(mailbox, message_id, mail)
        self._call("POST", "%s/messages/%s/send" % (self._base(mailbox), urllib.parse.quote(did)))
        return did

    def probe(self, mailbox):
        """Nur lesend: Anmeldung und Zugriff auf 'Gesendete Elemente' eines Postfachs prüfen."""
        self._get_token()
        r = self._call("GET", self._base(mailbox) + "/mailFolders('sentitems')/messages?$top=1&$select=subject,sentDateTime")
        items = r.get("value", [])
        return items[0] if items else None

    def draft_new(self, mailbox, mail, sender_name=""):
        """Neue Mail (nicht als Antwort) als Entwurf ablegen."""
        d = self._call("POST", self._base(mailbox) + "/messages", {
            "subject": mail["subject"], "body": {"contentType": "HTML", "content": mail["html"]},
            "toRecipients": [{"emailAddress": {"address": e, "name": n}} for n, e in mail["to"]]})
        return d.get("id", "")

    def send_new(self, mailbox, mail, sender_name=""):
        self._call("POST", self._base(mailbox) + "/sendMail", {
            "message": {"subject": mail["subject"], "body": {"contentType": "HTML", "content": mail["html"]},
                        "toRecipients": [{"emailAddress": {"address": e, "name": n}} for n, e in mail["to"]]},
            "saveToSentItems": True})
        return ""

    def check(self):
        try:
            self._get_token()
            return True, "Anmeldung bei Microsoft 365 klappt."
        except ProviderError as e:
            return False, str(e)


# ---------------------------------------------------------------- Persönliches Outlook (Test)
LOGIN = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
OUTLOOK_SCOPES = ("offline_access https://graph.microsoft.com/Mail.ReadWrite "
                  "https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read")


def token_file():
    return os.path.join(config.DATA_DIR, "outlook-anmeldung.json")


class OutlookProvider(GraphProvider):
    """Ein persönliches Outlook.com-Postfach (z. B. @outlook.de) zum Testen.
    Gleiche Graph-Aufrufe wie der Firmen-Zugang, aber mit Anmeldung des Nutzers (Gerätecode)
    und /me statt /users/<adresse>. Kein Passwort in der Software: Microsoft gibt ein
    Erneuerungs-Token aus, das nur im Datenordner liegt (nie im Repo, nie in der Datenbank)."""
    name = "outlook"
    label = "Outlook.com (persönliches Postfach, Test)"

    def __init__(self, client_id=None, path=None):
        super().__init__()
        self.client_id = client_id if client_id is not None else config.OUTLOOK_CLIENT_ID
        self.path = path or token_file()

    def _base(self, mailbox):
        return "/me"

    def _form(self, url, fields):
        """POST an Microsoft-Anmeldung; gibt (HTTP-Status, Antwort) zurück, ohne bei 400 abzubrechen."""
        data = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {}
        except urllib.error.URLError as e:
            raise ProviderError("Microsoft-Anmeldung nicht erreichbar: %s" % e.reason)

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".neu"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)

    def _store_tokens(self, r):
        old = self._load()
        self._save({"refresh_token": r.get("refresh_token") or old.get("refresh_token"),
                    "account": old.get("account", ""), "saved": int(time.time())})
        self._token, self._exp = r["access_token"], time.time() + int(r.get("expires_in", 3600))

    def _get_token(self):
        with self._lock:
            if self._token and time.time() < self._exp - 120:
                return self._token
            if not self.client_id:
                raise ProviderError("OUTLOOK_CLIENT_ID fehlt (.env). Siehe ANLEITUNG-OUTLOOK-TEST.md.")
            rt = self._load().get("refresh_token")
            if not rt:
                raise ProviderError("Noch nicht angemeldet: python -m unitpool_mail outlook-anmelden")
            code, r = self._form(LOGIN + "/token", {"client_id": self.client_id, "grant_type": "refresh_token",
                                                    "refresh_token": rt, "scope": OUTLOOK_SCOPES})
            if code != 200 or "access_token" not in r:
                raise ProviderError("Outlook-Anmeldung abgelaufen oder widerrufen (%s). Neu anmelden: "
                                    "python -m unitpool_mail outlook-anmelden" % (r.get("error") or code))
            self._store_tokens(r)
            return self._token

    def device_login(self, show=print, wait=time.sleep):
        """Anmeldung mit Gerätecode: Nutzer öffnet die Microsoft-Seite und gibt den Code ein."""
        if not self.client_id:
            raise ProviderError("OUTLOOK_CLIENT_ID fehlt (.env). Siehe ANLEITUNG-OUTLOOK-TEST.md.")
        code, d = self._form(LOGIN + "/devicecode", {"client_id": self.client_id, "scope": OUTLOOK_SCOPES})
        if code != 200:
            raise ProviderError("Microsoft lehnt die Anmeldung ab: %s %s" % (
                d.get("error") or code, (d.get("error_description") or "")[:200]))
        show(d.get("message") or "Öffne %s und gib den Code %s ein." % (d["verification_uri"], d["user_code"]))
        interval, deadline = int(d.get("interval") or 5), time.time() + int(d.get("expires_in") or 900)
        while time.time() < deadline:
            wait(interval)
            code, r = self._form(LOGIN + "/token", {"client_id": self.client_id, "device_code": d["device_code"],
                                                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            err = r.get("error")
            if code == 200 and "access_token" in r:
                self._store_tokens(r)
                me = self._call("GET", "/me?$select=mail,userPrincipalName,displayName")
                account = (me.get("mail") or me.get("userPrincipalName") or "").lower()
                self._save(dict(self._load(), account=account))
                return account
            if err == "slow_down":
                interval += 5
            elif err != "authorization_pending":
                raise ProviderError("Anmeldung nicht abgeschlossen: %s" % (err or code))
        raise ProviderError("Zeit abgelaufen. Bitte neu starten.")

    def account(self):
        return self._load().get("account", "")

    def _msg(self, m, mailbox):
        # Es gibt nur ein Postfach: das angemeldete Konto. Danach richtet sich, was gesendet und was empfangen ist.
        return super()._msg(m, self.account() or mailbox)

    def check(self):
        try:
            self._get_token()
            return True, "Outlook-Anmeldung klappt (%s)." % (self.account() or "Konto")
        except ProviderError as e:
            return False, str(e)


_provider = None


def get():
    global _provider
    if _provider is None:
        _provider = {"graph": GraphProvider, "outlook": OutlookProvider}.get(config.PROVIDER, DemoProvider)()
    return _provider


def set_provider(p):
    global _provider
    _provider = p
