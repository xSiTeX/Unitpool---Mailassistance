"""Mail-Anbindung. DemoProvider: Testdaten in der Datenbank, verschickt nichts.
GraphProvider: Microsoft 365 über Microsoft Graph (App-Registrierung, Client Credentials).

Einheitliches Nachrichtenformat (dict):
  id, conversation_id, direction ("out"|"in"), from_email, from_name, to [(name, email)], subject, at, auto
"""
import json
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
        rows = db.q("SELECT * FROM demo_messages WHERE mailbox=? AND conversation_id=? ORDER BY at",
                    (mailbox, conversation_id))
        return [self._msg(r) for r in rows]

    def _msg(self, r):
        return {"id": r["id"], "conversation_id": r["conversation_id"], "direction": r["direction"],
                "from_email": r["from_email"], "from_name": r["from_name"],
                "to": [tuple(t) for t in json.loads(r["to_json"] or "[]")], "subject": r["subject"],
                "at": r["at"], "auto": bool(r["auto"])}

    def _store(self, mailbox, conv, mail, sender_name):
        mid = "demo-" + uuid.uuid4().hex[:12]
        db.x("INSERT INTO demo_messages VALUES(?,?,?,?,?,?,?,?,?,0)",
             (mid, mailbox, conv, "out", mailbox, sender_name, json.dumps(mail["to"]), mail["subject"], db.now()))
        return mid

    def send_reply(self, mailbox, message_id, mail, sender_name=""):
        orig = db.one("SELECT conversation_id FROM demo_messages WHERE id=?", (message_id,))
        return self._store(mailbox, orig["conversation_id"] if orig else "demo-" + uuid.uuid4().hex, mail, sender_name)

    def draft_reply(self, mailbox, message_id, mail, sender_name=""):
        return "demo-draft-" + uuid.uuid4().hex[:12]   # Demo: Entwurf wird nur vermerkt

    def send_new(self, mailbox, mail, sender_name=""):
        return self._store(mailbox, "demo-test-" + uuid.uuid4().hex[:8], mail, sender_name)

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
        db.x("INSERT INTO demo_messages VALUES(?,?,?,?,?,?,?,?,?,0)",
             ("demo-out-%d-%s" % (i, mailbox), mailbox, conv, "out", mailbox, "", json.dumps([[name, email]]), subj, at))
        if replied or auto:
            db.x("INSERT INTO demo_messages VALUES(?,?,?,?,?,?,?,?,?,?)",
                 ("demo-in-%d-%s" % (i, mailbox), mailbox, conv, "in", email, name, json.dumps([["", mailbox]]),
                  ("Automatische Antwort: " if auto else "AW: ") + subj, at + 86400, 1 if auto else 0))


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

    def _call(self, method, path, body=None):
        url = path if path.startswith("http") else GRAPH + path
        headers = {"Authorization": "Bearer " + self._get_token(), "Content-Type": "application/json"}
        return self._raw(method, url, json.dumps(body).encode() if body is not None else None, headers)

    def _pages(self, path, limit=2000):
        out, url = [], path
        while url and len(out) < limit:
            r = self._call("GET", url)
            out += r.get("value", [])
            url = r.get("@odata.nextLink")
        return out

    def _msg(self, m, mailbox):
        frm = (m.get("from") or {}).get("emailAddress") or {}
        addr = (frm.get("address") or "").lower()
        when = m.get("sentDateTime") or m.get("receivedDateTime")
        return {"id": m["id"], "conversation_id": m.get("conversationId"),
                "direction": "out" if addr == mailbox.lower() else "in",
                "from_email": addr, "from_name": frm.get("name") or "",
                "to": [((r["emailAddress"].get("name") or ""), (r["emailAddress"].get("address") or "").lower())
                       for r in m.get("toRecipients") or []],
                "subject": m.get("subject") or "", "at": from_iso(when) if when else 0,
                "auto": is_auto(m.get("subject"))}

    def sent(self, mailbox, since, until):
        mb = urllib.parse.quote(mailbox)
        flt = urllib.parse.quote("sentDateTime ge %s and sentDateTime le %s" % (iso(since), iso(until)))
        path = ("/users/%s/mailFolders('sentitems')/messages?$filter=%s&$top=100&$orderby=sentDateTime desc"
                "&$select=id,conversationId,subject,toRecipients,sentDateTime,from" % (mb, flt))
        return [self._msg(m, mailbox) for m in self._pages(path)]

    def thread(self, mailbox, conversation_id):
        mb = urllib.parse.quote(mailbox)
        flt = urllib.parse.quote("conversationId eq '%s'" % conversation_id.replace("'", "''"))
        path = ("/users/%s/messages?$filter=%s&$top=50"
                "&$select=id,conversationId,subject,from,toRecipients,sentDateTime,receivedDateTime,isDraft" % (mb, flt))
        msgs = [m for m in self._pages(path, 200) if not m.get("isDraft")]
        return sorted((self._msg(m, mailbox) for m in msgs), key=lambda m: m["at"])

    def _reply_draft(self, mailbox, message_id, mail):
        """Antwort im selben Verlauf: Outlook legt den Entwurf mit zitierter Originalmail an,
        unser Text kommt davor. Empfänger setzen wir selbst (Antwort auf eigene Mail ginge sonst an uns)."""
        mb = urllib.parse.quote(mailbox)
        d = self._call("POST", "/users/%s/messages/%s/createReply" % (mb, urllib.parse.quote(message_id)), {})
        quoted = ((d.get("body") or {}).get("content") or "")
        self._call("PATCH", "/users/%s/messages/%s" % (mb, urllib.parse.quote(d["id"])), {
            "subject": mail["subject"],
            "body": {"contentType": "HTML", "content": merge_reply(mail["html"], quoted)},
            "toRecipients": [{"emailAddress": {"address": e, "name": n}} for n, e in mail["to"]]})
        return d["id"]

    def draft_reply(self, mailbox, message_id, mail, sender_name=""):
        return self._reply_draft(mailbox, message_id, mail)

    def send_reply(self, mailbox, message_id, mail, sender_name=""):
        did = self._reply_draft(mailbox, message_id, mail)
        self._call("POST", "/users/%s/messages/%s/send" % (urllib.parse.quote(mailbox), urllib.parse.quote(did)))
        return did

    def probe(self, mailbox):
        """Nur lesend: Anmeldung und Zugriff auf 'Gesendete Elemente' eines Postfachs prüfen."""
        self._get_token()
        r = self._call("GET", "/users/%s/mailFolders('sentitems')/messages?$top=1&$select=subject,sentDateTime"
                       % urllib.parse.quote(mailbox))
        items = r.get("value", [])
        return items[0] if items else None

    def send_new(self, mailbox, mail, sender_name=""):
        self._call("POST", "/users/%s/sendMail" % urllib.parse.quote(mailbox), {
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


_provider = None


def get():
    global _provider
    if _provider is None:
        _provider = GraphProvider() if config.PROVIDER == "graph" else DemoProvider()
    return _provider


def set_provider(p):
    global _provider
    _provider = p
