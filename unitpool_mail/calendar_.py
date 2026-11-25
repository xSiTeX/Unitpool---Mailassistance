"""Kalender der Unitpool-Umgebung: Termine für sich selbst und für Kollegen (zum Beispiel Kundengespräche).

Sichtbarkeit: "team" sehen alle, "privat" nur die Teilnehmer und wer den Termin angelegt hat.
Ändern und löschen darf, wer den Termin angelegt hat, oder ein Admin."""
from . import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL,
  all_day INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'termin', location TEXT, note TEXT,
  visibility TEXT NOT NULL DEFAULT 'team', created_by INTEGER, created INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS event_people(
  event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(event_id, user_id));
CREATE INDEX IF NOT EXISTS events_start ON events(start);
"""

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
        e["can_edit"] = e["created_by"] == user["id"] or user["role"] == "admin"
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
    valid = {r["id"] for r in db.q("SELECT id FROM users WHERE active=1")}
    people = {int(p) for p in (data.get("people") or []) if str(p).isdigit() and int(p) in valid}
    if not people:
        people = {user["id"]}
    return {"title": title, "start": start, "end": end, "all_day": 1 if data.get("all_day") else 0, "kind": kind,
            "location": (data.get("location") or "").strip()[:200], "note": (data.get("note") or "").strip()[:4000],
            "visibility": vis}, people


def _set_people(eid, people):
    db.x("DELETE FROM event_people WHERE event_id=?", (eid,))
    for uid in people:
        db.x("INSERT INTO event_people(event_id, user_id) VALUES(?,?)", (eid, uid))


def save(user, data, eid=None):
    if user["role"] == "viewer":
        raise CalendarError("Leser können keine Termine anlegen.", 403)
    e, people = _clean(data, user)
    if eid:
        old = get(user, eid)
        if not old["can_edit"]:
            raise CalendarError("Ändern darf nur, wer den Termin angelegt hat, oder ein Admin.", 403)
        db.x("UPDATE events SET title=?, start=?, end=?, all_day=?, kind=?, location=?, note=?, visibility=?, updated=? "
             "WHERE id=?", (e["title"], e["start"], e["end"], e["all_day"], e["kind"], e["location"], e["note"],
                           e["visibility"], db.now(), eid))
    else:
        eid = db.x("INSERT INTO events(title, start, end, all_day, kind, location, note, visibility, created_by, created, updated) "
                   "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (e["title"], e["start"], e["end"], e["all_day"], e["kind"],
                                                     e["location"], e["note"], e["visibility"], user["id"], db.now(), db.now()))
    _set_people(eid, people)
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
