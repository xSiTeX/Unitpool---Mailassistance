"""Termine aus einem deutschen Satz, Überschneidungen und freie Zeiten. Feste Regeln, keine KI nötig.

Beispiel: "Morgen 14 Uhr Call mit Lisa wegen Angebot Müller" -> Titel, Beginn, Ende, Teilnehmer, Art, Ort.
Claude nutzt dieselben Funktionen über die Werkzeuge in agent.py."""
import re
import time
from datetime import date, datetime, timedelta

from . import db

WEEKDAYS = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6,
            "mo": 0, "di": 1, "mi": 2, "do": 3, "fr": 4, "sa": 5, "so": 6}
CALL_WORDS = ("call", "anruf", "telefonat", "telefon", "rückruf", "zurückrufen", "anrufen", "telefonieren")
KIND_WORDS = [
    ("abwesend", ("urlaub", "krank", "abwesend", "frei ", "freier tag", "homeoffice")),
    ("kunde", ("kunde", "kunden", "kundengespräch", "bewerber", "bewerberin", "kandidat", "kandidatin", "vorstellungsgespräch",
               "interview", "mandant", "klient", "rückruf")),
    ("intern", ("meeting", "teamrunde", "team-meeting", "besprechung", "intern", "jour fixe", "abstimmung", "weekly", "daily")),
]
FILLER = r"\b(bitte|erstelle|erstell|lege|leg|trag|trage|mach|mache|plane|planen|mir|uns|einen|eine|ein|neuen|neues|neue|termin|ereignis|event|an|ein)\b"
TZ_NOTE = "Zeiten gelten in der Zeitzone des Servers."


def ts(dt):
    return int(time.mktime(dt.timetuple()))


def _norm(text):
    return " " + re.sub(r"\s+", " ", (text or "").strip()) + " "


def parse(text, user, now=None, people=None):
    """Satz -> Terminvorschlag. Gibt immer etwas zurück; was geraten wurde, steht in 'hinweise'."""
    now = now or datetime.now()
    people = people if people is not None else db.q("SELECT id, name FROM users WHERE active=1")
    raw = _norm(text)
    low = raw.lower()
    used = []          # erkannte Textstellen, die nicht in den Titel sollen
    notes = []

    # ---- Datum
    day = None
    m = re.search(r"\b(heute|morgen|übermorgen|uebermorgen)\b", low)
    if m:
        day = now.date() + timedelta(days={"heute": 0, "morgen": 1}.get(m.group(1), 2))
        used.append(m.group(0))
    m2 = re.search(r"\bin (\d{1,2}) (tagen|tag|wochen|woche)\b", low)
    if not day and m2:
        n = int(m2.group(1))
        day = now.date() + timedelta(days=n * (7 if m2.group(2).startswith("woche") else 1))
        used.append(m2.group(0))
    m3 = re.search(r"\b(?:am |den )?(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", low)
    if not day and m3:
        d, mo = int(m3.group(1)), int(m3.group(2))
        y = int(m3.group(3)) if m3.group(3) else now.year
        if y < 100:
            y += 2000
        try:
            day = date(y, mo, d)
            if not m3.group(3) and day < now.date():
                day = date(y + 1, mo, d)
            used.append(m3.group(0))
        except ValueError:
            notes.append("Datum „%s“ gibt es nicht." % m3.group(0).strip())
    m4 = re.search(r"\b(?:(nächsten|naechsten|kommenden|diesen|am)\s+)?(montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b", low)
    if not day and m4:
        wd = WEEKDAYS[m4.group(2)]
        delta = (wd - now.weekday()) % 7 or 7      # gleicher Wochentag heißt nächste Woche
        day = now.date() + timedelta(days=delta)
        used.append(m4.group(0))
    if not day and re.search(r"\bnächste[n]? woche\b|\bnaechste[n]? woche\b", low):
        day = now.date() + timedelta(days=7 - now.weekday())
        used.append(re.search(r"\bn\S+ woche\b", low).group(0))
        notes.append("Kein Wochentag genannt, ich nehme Montag.")

    # ---- Uhrzeit
    start_t = end_t = None
    m = re.search(r"\b(?:von |zwischen )?(\d{1,2})(?:[:.](\d{2}))?\s*(?:uhr)?\s*(?:-|–|bis|und)\s*(\d{1,2})(?:[:.](\d{2}))?\s*uhr\b", low)
    if m:
        start_t = (int(m.group(1)), int(m.group(2) or 0))
        end_t = (int(m.group(3)), int(m.group(4) or 0))
        used.append(m.group(0))
    if not start_t:
        m = re.search(r"\b(?:um |ab |gegen )?(\d{1,2})[:.](\d{2})(?:\s*uhr)?\b", low) or re.search(r"\b(?:um |ab |gegen )?(\d{1,2})\s*uhr\b", low) \
            or re.search(r"\bum (\d{1,2})\b(?![.:])", low)
        if m:
            start_t = (int(m.group(1)), int(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else 0)
            used.append(m.group(0))
    if not start_t:
        for word, hh in (("nachmittag", 15), ("vormittag", 10), ("mittag", 12), ("abend", 18), ("früh", 8)):
            m = re.search(r"\b\w*%s\w*\b" % word, low)
            if m:
                start_t = (hh, 0)
                used.append(m.group(0))
                notes.append("Keine genaue Uhrzeit, ich nehme %02d:00." % hh)
                break
    if start_t and not (0 <= start_t[0] <= 23 and 0 <= start_t[1] <= 59):
        notes.append("Uhrzeit ungültig, bitte prüfen.")
        start_t = None
    if start_t and start_t[0] < 7 and not re.search(r"\b0\d", low):
        start_t = (start_t[0] + 12, start_t[1])   # "um 3" heißt im Büro 15 Uhr

    # ---- Dauer
    minutes = None
    m = re.search(r"\b(\d+(?:[,.]\d+)?)\s*(stunden|stunde|std\.?|h|minuten|minute|min\.?)\b", low)
    if m:
        n = float(m.group(1).replace(",", "."))
        minutes = int(n * 60) if m.group(2).startswith(("st", "h")) else int(n)
        used.append(m.group(0))
    if re.search(r"\bhalbe stunde\b", low):
        minutes = 30
        used.append("halbe stunde")

    # ---- Art und Ort
    is_call = any(re.search(r"\b%s\b" % re.escape(w), low) for w in CALL_WORDS)
    kind = "termin"
    for k, words in KIND_WORDS:
        if any(w in low for w in words):
            kind = k
            break
    location = ""
    if is_call:
        location = "Telefon"
    elif re.search(r"\b(online|teams|zoom|video|videocall|google meet)\b", low):
        location = "Online"
    m = re.search(r"\b(?:im|in der|ort:?)\s+(büro|besprechungsraum|konferenzraum|lager|filiale)\b", low)
    if m:
        location = m.group(1).capitalize()
        used.append(m.group(0))

    # ---- Personen (Vor- oder ganzer Name), der Ersteller ist immer dabei
    found = []
    for p in sorted(people, key=lambda x: -len(x["name"])):
        first = p["name"].split()[0]
        for cand in (p["name"], first):
            if len(cand) >= 3 and re.search(r"(?<![\wäöüß])%s(?![\wäöüß])" % re.escape(cand.lower()), low):
                if p["id"] not in [f["id"] for f in found]:
                    found.append(p)
                break
    others = [p["id"] for p in found if p["id"] != user["id"]]
    pids = others if (kind == "abwesend" and others) else [user["id"]] + others   # "Lisa Urlaub" betrifft nur Lisa

    # ---- Zusammensetzen
    all_day = False
    if not day:
        day = now.date() + timedelta(days=1) if not start_t else now.date()
        notes.append("Kein Datum erkannt, ich nehme %s." % ("morgen" if not start_t else "heute"))
    if kind == "abwesend" and not start_t:
        all_day = True
    if not start_t and not all_day:
        start_t = (9, 0)
        notes.append("Keine Uhrzeit erkannt, ich nehme 09:00.")
    if all_day:
        start = datetime(day.year, day.month, day.day)
        end = start + timedelta(days=max(1, (minutes or 0) // 1440 or 1))
    else:
        start = datetime(day.year, day.month, day.day, start_t[0], start_t[1])
        if end_t:
            end = datetime(day.year, day.month, day.day, end_t[0], end_t[1])
            if end <= start:
                end = start + timedelta(minutes=30 if is_call else 60)
                notes.append("Ende lag vor dem Beginn, ich nehme die übliche Dauer.")
        else:
            end = start + timedelta(minutes=minutes or (30 if is_call else 60))
    if start < now and not all_day:
        notes.append("Der Termin liegt in der Vergangenheit.")

    # ---- Titel: Satz ohne Datum, Uhrzeit, Dauer und Füllwörter
    # direkt auf dem Originaltext, damit Groß- und Kleinschreibung erhalten bleibt
    title = raw
    for u in sorted(used, key=len, reverse=True):
        title = re.sub(re.escape(u.strip()), " ", title, count=1, flags=re.I)
    title = re.sub(FILLER, " ", title, flags=re.I)
    title = re.sub(r"\b(am|um|für|fuer|von|bis|ab|den|dem|der|zum|zur)\s*(?=$|[\s,.;:])", " ", title, flags=re.I)
    title = re.sub(r"\s+", " ", title).strip(" ,.;:-–")
    if title:
        title = title[0].upper() + title[1:]
    else:
        title = "Telefonat" if is_call else "Termin"
    return {"title": title[:120], "start": ts(start), "end": ts(end), "all_day": all_day, "kind": kind,
            "location": location, "people": pids, "notes": notes}


# ---------------------------------------------------------------- Überschneidungen und freie Zeit
def busy(person_ids, start, end, exclude=None):
    """Belegte Zeiten der Personen. Gibt nur Zeit und Sichtbarkeit zurück, den Titel prüft der Aufrufer."""
    if not person_ids:
        return []
    marks = ",".join("?" * len(person_ids))
    rows = db.q("SELECT e.id, e.title, e.start, e.end, e.visibility, e.created_by, p.user_id, u.name AS person "
                "FROM events e JOIN event_people p ON p.event_id=e.id JOIN users u ON u.id=p.user_id "
                "WHERE p.user_id IN (%s) AND e.start<? AND e.end>? AND e.id<>? ORDER BY e.start" % marks,
                list(person_ids) + [end, start, exclude or 0])
    return rows


def conflicts(viewer, person_ids, start, end, exclude=None):
    out = []
    for r in busy(person_ids, start, end, exclude):
        visible = r["visibility"] == "team" or r["created_by"] == viewer["id"] or \
            db.one("SELECT 1 AS ok FROM event_people WHERE event_id=? AND user_id=?", (r["id"], viewer["id"]))
        out.append({"person": r["person"], "user_id": r["user_id"], "start": r["start"], "end": r["end"],
                    "title": r["title"] if visible else "belegt"})
    return out


def free_slots(person_ids, minutes, after, days=10, count=3, day_start=8, day_end=18, step=15):
    """Erste freie Zeiten für alle Personen gemeinsam, nur Mo-Fr zwischen 8 und 18 Uhr."""
    minutes = max(5, min(int(minutes or 30), 8 * 60))
    t = datetime.fromtimestamp(after)
    t = t.replace(second=0, microsecond=0)
    t += timedelta(minutes=(-t.minute) % step)
    stop = t + timedelta(days=days)
    rows = busy(person_ids, ts(t), ts(stop))
    blocks = [(r["start"], r["end"]) for r in rows]
    out = []
    while t < stop and len(out) < count:
        if t.weekday() >= 5:
            t = datetime(t.year, t.month, t.day) + timedelta(days=1, hours=day_start)
            continue
        if t.hour < day_start:
            t = datetime(t.year, t.month, t.day, day_start)
            continue
        end = t + timedelta(minutes=minutes)
        if end > datetime(t.year, t.month, t.day, day_end):
            t = datetime(t.year, t.month, t.day) + timedelta(days=1, hours=day_start)
            continue
        s, e = ts(t), ts(end)
        clash = [b for b in blocks if b[0] < e and b[1] > s]
        if clash:
            t = datetime.fromtimestamp(max(b[1] for b in clash))
            t += timedelta(minutes=(-t.minute) % step)
            continue
        out.append({"start": s, "end": e})
        t = end + timedelta(minutes=step)
    return out
