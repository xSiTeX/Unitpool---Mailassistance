"""Kalender der Unitpool-Umgebung: Termine für sich selbst und für Kollegen (zum Beispiel Kundengespräche).

Sichtbarkeit: "team" sehen alle, "privat" nur die Teilnehmer und wer den Termin angelegt hat.
Ändern und löschen darf, wer den Termin angelegt hat, oder ein Admin."""
from . import auth, db

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL,
  all_day INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'termin', location TEXT, note TEXT,
  visibility TEXT NOT NULL DEFAULT 'team', created_by INTEGER, created INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS event_people(
  event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(event_id, user_id));
CREATE INDEX IF NOT EXISTS events_start ON events(start);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT, title TEXT NOT NULL, body TEXT, link TEXT,
  created INTEGER, read_at INTEGER);
CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id, id);
CREATE TABLE IF NOT EXISTS agent_log(
  id INTEGER PRIMARY KEY, from_user INTEGER NOT NULL, to_user INTEGER NOT NULL, kind TEXT, request TEXT, result TEXT,
  event_id INTEGER, created INTEGER);
CREATE TABLE IF NOT EXISTS event_reminded(
  event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, start INTEGER NOT NULL, PRIMARY KEY(event_id, user_id, start));
"""
REMIND_CHOICES = (0, 5, 10, 15, 30, 60, 120, 1440)

KINDS = {"termin": "Termin", "kunde": "Kundengespräch", "intern": "Intern", "abwesend": "Abwesend"}
VISIBILITY = ("team", "privat")
MAX_SPAN = 31 * 86400


class CalendarError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def init():
    c = db.connect()
    try:
        c.executescript(SCHEMA)
        if "remind" not in {r[1] for r in c.execute("PRAGMA table_info(events)")}:
            c.execute("ALTER TABLE events ADD COLUMN remind INTEGER NOT NULL DEFAULT 15")
        if "claude_accept" not in {r[1] for r in c.execute("PRAGMA table_info(users)")}:
            # darf der Claude dieses Nutzers Termine für ihn zusagen, wenn er frei ist? Standard: ja
            c.execute("ALTER TABLE users ADD COLUMN claude_accept INTEGER NOT NULL DEFAULT 1")
    finally:
        c.close()


def _visible_sql():
    return ("(e.visibility='team' OR e.created_by=? OR EXISTS(SELECT 1 FROM event_people p "
            "WHERE p.event_id=e.id AND p.user_id=?))")


def _with_people(rows, user):
    for e in rows:
        e["people"] = db.q("SELECT u.id, u.name FROM event_people p JOIN users u ON u.id=p.user_id "
                           "WHERE p.event_id=? ORDER BY u.name", (e["id"],))
        e["mine"] = any(p["id"] == user["id"] for p in e["people"])
        e["can_edit"] = e["created_by"] == user["id"] or auth.is_admin(user)
        e["all_day"] = bool(e["all_day"])
    return rows


def events(user, start, end, person=None):
    try:
        start, end = int(start), int(end)
    except (TypeError, ValueError):
        raise CalendarError("Zeitraum fehlt.")
    if end <= start or end - start > 62 * 86400:
        raise CalendarError("Ungültiger Zeitraum.")
    sql = ("SELECT e.*, u.name AS creator FROM events e LEFT JOIN users u ON u.id=e.created_by "
           "WHERE e.start<? AND e.end>? AND " + _visible_sql())
    args = [end, start, user["id"], user["id"]]
    if person:
        sql += " AND EXISTS(SELECT 1 FROM event_people p WHERE p.event_id=e.id AND p.user_id=?)"
        args.append(int(person))
    return _with_people(db.q(sql + " ORDER BY e.start", args), user)


def get(user, eid):
    e = db.one("SELECT e.*, u.name AS creator FROM events e LEFT JOIN users u ON u.id=e.created_by "
               "WHERE e.id=? AND " + _visible_sql(), (eid, user["id"], user["id"]))
    if not e:
        raise CalendarError("Termin nicht gefunden.", 404)
    return _with_people([e], user)[0]


def upcoming(user, limit=5):
    """Nächste Termine, an denen der Nutzer teilnimmt."""
    now = db.now()
    rows = db.q("SELECT e.*, u.name AS creator FROM events e LEFT JOIN users u ON u.id=e.created_by "
                "JOIN event_people p ON p.event_id=e.id AND p.user_id=? WHERE e.end>? ORDER BY e.start LIMIT ?",
                (user["id"], now, limit))
    return _with_people(rows, user)


def _clean(data, user):
    title = (data.get("title") or "").strip()[:120]
    if not title:
        raise CalendarError("Bitte einen Titel angeben.")
    try:
        start, end = int(data.get("start")), int(data.get("end"))
    except (TypeError, ValueError):
        raise CalendarError("Beginn und Ende angeben.")
    if end <= start:
        raise CalendarError("Das Ende muss nach dem Beginn liegen.")
    if end - start > MAX_SPAN:
        raise CalendarError("Ein Termin darf höchstens 31 Tage dauern.")
    kind = data.get("kind") if data.get("kind") in KINDS else "termin"
    vis = data.get("visibility") if data.get("visibility") in VISIBILITY else "team"
    try:
        remind = int(data.get("remind", 15))
    except (TypeError, ValueError):
        remind = 15
    remind = remind if remind in REMIND_CHOICES else 15
    valid = {r["id"] for r in db.q("SELECT id FROM users WHERE active=1")}
    people = {int(p) for p in (data.get("people") or []) if str(p).isdigit() and int(p) in valid}
    if not people:
        people = {user["id"]}
    return {"title": title, "start": start, "end": end, "all_day": 1 if data.get("all_day") else 0, "kind": kind,
            "location": (data.get("location") or "").strip()[:200], "note": (data.get("note") or "").strip()[:4000],
            "visibility": vis, "remind": remind}, people


def _set_people(eid, people):
    db.x("DELETE FROM event_people WHERE event_id=?", (eid,))
    for uid in people:
        db.x("INSERT INTO event_people(event_id, user_id) VALUES(?,?)", (eid, uid))


def save(user, data, eid=None):
    if not auth.has(user, "kalender.bearbeiten"):
        raise CalendarError("Dein Zugang darf keine Termine anlegen oder ändern.", 403)
    e, people = _clean(data, user)
    if eid:
        old = get(user, eid)
        if not old["can_edit"]:
            raise CalendarError("Ändern darf nur, wer den Termin angelegt hat, oder ein Admin.", 403)
        db.x("UPDATE events SET title=?, start=?, end=?, all_day=?, kind=?, location=?, note=?, visibility=?, remind=?, updated=? "
             "WHERE id=?", (e["title"], e["start"], e["end"], e["all_day"], e["kind"], e["location"], e["note"],
                           e["visibility"], e["remind"], db.now(), eid))
    else:
        eid = db.x("INSERT INTO events(title, start, end, all_day, kind, location, note, visibility, remind, created_by, created, updated) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (e["title"], e["start"], e["end"], e["all_day"], e["kind"],
                                                       e["location"], e["note"], e["visibility"], e["remind"], user["id"], db.now(), db.now()))
    before = {r["user_id"] for r in db.q("SELECT user_id FROM event_people WHERE event_id=?", (eid,))}
    _set_people(eid, people)
    for uid in people - before - {user["id"]}:
        notify(uid, "termin", "Neuer Termin: " + e["title"], "%s hat dich eingetragen: %s." % (user["name"], when_text(e)),
               "#/kalender?d=" + _day(e["start"]))
    others = [r["name"] for r in db.q("SELECT name FROM users WHERE id IN (%s)" % ",".join("?" * len(people)), list(people))
              if r["name"] != user["name"]]
    db.audit(user, "Termin gespeichert", e["title"] + (" · für " + ", ".join(others) if others else ""))
    return get(user, eid)


def delete(user, eid):
    e = get(user, eid)
    if not e["can_edit"]:
        raise CalendarError("Löschen darf nur, wer den Termin angelegt hat, oder ein Admin.", 403)
    db.x("DELETE FROM event_people WHERE event_id=?", (eid,))
    db.x("DELETE FROM events WHERE id=?", (eid,))
    db.audit(user, "Termin gelöscht", e["title"])


# ---------------------------------------------------------------- Benachrichtigungen und Erinnerungen
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _day(t):
    import time as _t
    return _t.strftime("%Y-%m-%d", _t.localtime(t))


def when_text(e):
    import time as _t
    lt = _t.localtime(e["start"])
    day = "%s %s" % (WD[lt.tm_wday], _t.strftime("%d.%m.", lt))
    return day + (" (ganztägig)" if e.get("all_day") else _t.strftime(", %H:%M Uhr", lt))


def notify(user_id, kind, title, body="", link=""):
    return db.x("INSERT INTO notifications(user_id, kind, title, body, link, created) VALUES(?,?,?,?,?,?)",
                (user_id, kind, title[:200], (body or "")[:1000], link or "", db.now()))


def notifications(user, after=0, limit=30):
    rows = db.q("SELECT id, kind, title, body, link, created, read_at FROM notifications WHERE user_id=? AND id>? "
                "ORDER BY id DESC LIMIT ?", (user["id"], int(after or 0), limit))
    unread = db.one("SELECT COUNT(*) AS n FROM notifications WHERE user_id=? AND read_at IS NULL", (user["id"],))["n"]
    return {"items": rows, "unread": unread}


def mark_read(user, ids=None):
    if ids:
        marks = ",".join("?" * len(ids))
        db.x("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL AND id IN (%s)" % marks,
             [db.now(), user["id"]] + [int(i) for i in ids])
    else:
        db.x("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL", (db.now(), user["id"]))


def due_reminders(now=None):
    """Erinnert jeden Teilnehmer einmal vor Beginn: Glocke in der Software und Nachricht im eigenen Claude-Chat."""
    from . import chat
    now = now or db.now()
    rows = db.q("SELECT e.*, p.user_id FROM events e JOIN event_people p ON p.event_id=e.id "
                "WHERE e.remind>0 AND e.start>? AND e.start-e.remind*60<=? AND e.start<=?+86400",
                (now - 60, now, now))
    sent = 0
    for r in rows:
        if db.one("SELECT 1 AS ok FROM event_reminded WHERE event_id=? AND user_id=? AND start=?", (r["id"], r["user_id"], r["start"])):
            continue
        db.x("INSERT OR IGNORE INTO event_reminded(event_id, user_id, start) VALUES(?,?,?)", (r["id"], r["user_id"], r["start"]))
        mins = max(0, round((r["start"] - now) / 60))
        soon = "jetzt" if mins <= 1 else "in %d Minuten" % mins if mins < 120 else "um " + when_text(r).split(", ")[-1]
        what = "Call" if (r["location"] or "").lower() == "telefon" else "Termin"
        title = "%s %s: %s" % (what, soon, r["title"])
        body = when_text(r) + (" · " + r["location"] if r["location"] else "")
        notify(r["user_id"], "erinnerung", title, body, "#/kalender?d=" + _day(r["start"]))
        try:
            u = db.one("SELECT id, name FROM users WHERE id=? AND active=1", (r["user_id"],))
            if u:
                chat.bot_post(chat.claude_channel(u), "Erinnerung: %s%s." % (title, " (" + r["location"] + ")" if r["location"] else ""))
        except Exception:
            pass
        sent += 1
    return sent
