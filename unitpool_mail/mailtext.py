"""Mailtexte lesen, ohne KI: Stichworte finden, Du oder Sie erkennen, Termine (Datum und Uhrzeit) finden.
Alles feste Regeln. Was nicht eindeutig ist, meldet die Routine unter „Bitte selbst prüfen“."""
import re
from datetime import datetime, timedelta

QUOTE_START = re.compile(
    r"^\s*(von:|from:|gesendet:|sent:|-{2,}\s*(ursprüngliche nachricht|original message)|am .{5,80} schrieb|on .{5,80} wrote|>)",
    re.I | re.M)
MONTHS = {"januar": 1, "jänner": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7,
          "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12}
DATE_NUM = re.compile(r"(?<![\d.])(\d{1,2})\.\s?(\d{1,2})\.(?:\s?(\d{4}|\d{2})(?!\d))?")
DATE_WORD = re.compile(r"(?<!\d)(\d{1,2})\.\s?(%s)(?:\s+(\d{4}))?" % "|".join(MONTHS), re.I)
TIME = re.compile(r"(?:um\s+|ab\s+|gegen\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*uhr|(?:um|ab|gegen)\s+(\d{1,2})[:.](\d{2})(?!\.\d)", re.I)
DU_WORDS = re.compile(r"\b(du|dir|dich|dein|deine|deinen|deinem|deiner|deines)\b", re.I)
SIE_WORDS = re.compile(r"(?<![.!?]\s)(?<!^)\b(Ihnen|Ihr|Ihre|Ihren|Ihrem|Ihrer|Ihres)\b")
DU_GREETING = re.compile(r"^\s*(hallo|hi|hey|liebe|lieber|moin|servus)\s+[A-ZÄÖÜ][\wäöüß-]+\s*[,!]", re.I | re.M)
SIE_GREETING = re.compile(r"^\s*(sehr geehrte|guten tag (herr|frau)|hallo (herr|frau))", re.I | re.M)


def norm(text):
    t = (text or "").lower().replace("„", '"').replace("“", '"').replace("”", '"').replace("’", "'").replace("‚", "'")
    return re.sub(r"\s+", " ", t).strip()


def own_part(text):
    """Nur der eigene Text einer Mail, ohne zitierte ältere Nachrichten darunter."""
    m = QUOTE_START.search(text or "")
    return (text or "")[:m.start()] if m else (text or "")


def phrases(value):
    if isinstance(value, str):
        value = re.split(r"[\n;]|,(?=\s*[\"„])", value)
    return [p.strip().strip('"„“').strip() for p in (value or []) if p and str(p).strip().strip('"„“').strip()]


def contains_any(text, words):
    t = norm(text)
    return [w for w in words if norm(w) and norm(w) in t]


def du_form(text):
    """True = Du, False = Sie, None = nicht erkennbar. Betrachtet nur den eigenen Teil der Mail."""
    t = own_part(text)
    if SIE_GREETING.search(t):
        return False
    if DU_GREETING.search(t):
        return True
    du, sie = len(DU_WORDS.findall(t)), len(SIE_WORDS.findall(t))
    if du and not sie:
        return True
    if sie and not du:
        return False
    return None


def _year(day, month, year, ref):
    if year:
        y = int(year)
        return y + 2000 if y < 100 else y
    base = datetime.fromtimestamp(ref)
    y = base.year
    try:
        if datetime(y, month, day) < base - timedelta(days=1):
            y += 1
    except ValueError:
        pass
    return y


def find_dates(text, ref):
    """Termine im eigenen Text einer Mail: Liste von (datetime, hat_uhrzeit). ref = Sendezeit (für das Jahr)."""
    t = own_part(text)
    found = []
    for rx, word in ((DATE_NUM, False), (DATE_WORD, True)):
        for m in rx.finditer(t):
            d = int(m.group(1))
            mo = MONTHS[m.group(2).lower()] if word else int(m.group(2))
            try:
                when = datetime(_year(d, mo, m.group(3), ref), mo, d)
            except ValueError:
                continue
            tail = t[m.end():m.end() + 40]
            tm = TIME.search(tail)
            has_time = False
            if tm:
                hh = int(tm.group(1) or tm.group(3))
                mm = int(tm.group(2) or tm.group(4) or 0)
                if 0 <= hh < 24 and 0 <= mm < 60:
                    when, has_time = when.replace(hour=hh, minute=mm), True
            found.append((when, has_time))
    days = {}
    for when, has_time in sorted(found, key=lambda x: (x[0].date(), not x[1])):
        days.setdefault(when.date(), (when, has_time))
    return list(days.values())


def appointment(text, ref):
    """Genau ein Termin in der Mail? Gibt (datetime, hat_uhrzeit) oder (None, Grund) zurück."""
    ds = [d for d in find_dates(text, ref) if d[0] >= datetime.fromtimestamp(ref) - timedelta(days=1)]
    if not ds:
        return None, "kein Datum in der Mail gefunden"
    if len(ds) > 1:
        return None, "mehrere Daten in der Mail (%s)" % ", ".join(d[0].strftime("%d.%m.") for d in ds[:4])
    return ds[0], ""
