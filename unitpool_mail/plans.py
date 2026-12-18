"""Routinen nach Bauplan: frei zusammengesetzt aus Bausteinen statt fester Arten.

  wann    Zeitplan (Wochentage + Uhrzeit), Intervall (alle N Sekunden/Minuten/Stunden/Tage) oder einmalig
  wen     feste Adressen, Treffer aus dem Postfach oder aus der Recruiting-Datenbank (Phase eines Auftrags)
  stufen  Stufe 1, 2, 3 … je mit Vorlage und "nach Tagen" (gerechnet ab Bezugszeit des Treffers)
  stopp   nach N Mails insgesamt, bis zu einem Datum; Postfach: wenn geantwortet wurde
  aktion  Mail (Freigabe, Entwurf oder automatisch, je nach Modus) oder Bericht an den Ersteller

Postfach-Regeln (frei kombinierbar): Mail enthält / enthält nicht (Stichworte), Antwort zählt per Adresse, Firmendomain
oder Betreff, Stopp wenn selbst nachgefasst, Entwurf schon da, höchstens N solche Mails im Verlauf, nur eine Routine je
Verlauf. Stufen rechnen ab Versand oder ab einem Termin in der Mail (mit Uhrzeit, z. B. 07:45 am Termintag).
Eine Stufe hat eine Vorlage oder eine Anweisung an Claude: Dann schreibt Claude den Text (in der Claude-App über den
Konnektor) und die Software setzt ihn nach DIN 5008. Was die Regeln nicht eindeutig entscheiden können, landet unter
„Bitte selbst prüfen“ und geht als Hinweis an den Ersteller.

Claude und Mitarbeiter bauen den Plan, ausgeführt wird er immer gleich: feste Regeln, keine KI.
Grenzen (kürzester Abstand, Tageslimits) stellt der Admin in den Einstellungen ein, nicht der Code."""
import json
import time
from datetime import datetime

from . import compose, db, mailtext, providers, recruit

UNITS = {"sekunden": 1, "minuten": 60, "stunden": 3600, "tage": 86400}
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WHEN_KINDS = ("zeitplan", "intervall", "einmalig", "ereignis")
WHO_KINDS = ("adressen", "postfach", "recruiting", "posteingang")
EVENT_CHECK = 900          # Ereignis-Routinen: sofort beim Ereignis, sonst alle 15 Minuten geprüft (spätere Stufen)
OPEN = ("pending", "approved", "claude")
DONE = ("sent", "draft", "pending", "approved", "discarded", "claude")   # Stufe gilt als erledigt
TAKEN = ("sent", "draft", "pending", "approved", "claude")              # Verlauf ist schon von einer Routine bedient


class PlanError(Exception):
    pass


def _int(v, field, lo, hi, default=None):
    if v in (None, ""):
        if default is None:
            raise PlanError("%s fehlt." % field)
        return default
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise PlanError("%s muss eine Zahl sein." % field)
    if not lo <= v <= hi:
        raise PlanError("%s bitte zwischen %d und %d." % (field, lo, hi))
    return v


def _list(v):
    if isinstance(v, str):
        v = v.replace(";", ",").replace("\n", ",").split(",")
    return [s.strip().lower().lstrip("@") for s in (v or []) if s and str(s).strip()]


def _ts(text, field):
    try:
        return int(datetime.strptime(str(text).strip()[:16], "%Y-%m-%d %H:%M").timestamp())
    except ValueError:
        try:
            return int(datetime.strptime(str(text).strip()[:10], "%Y-%m-%d").timestamp())
        except ValueError:
            raise PlanError("%s bitte als JJJJ-MM-TT HH:MM." % field)


def min_interval():
    try:
        return max(1, int(db.setting("min_interval_seconds") or 60))
    except ValueError:
        return 60


# ---------------------------------------------------------------- prüfen
def normalize(plan):
    """Prüft einen Bauplan und bringt ihn in eine feste Form. Wirft PlanError mit verständlichem Text."""
    if not isinstance(plan, dict):
        raise PlanError("Bauplan fehlt.")
    w = plan.get("wann") or {}
    kind = w.get("art") or "zeitplan"
    if kind not in WHEN_KINDS:
        raise PlanError("Wann: zeitplan, intervall, einmalig oder ereignis.")
    when = {"art": kind}
    if kind == "zeitplan":
        days = sorted({WD.index(d) if d in WD else int(d) for d in (w.get("tage") or []) if str(d) in WD or str(d).isdigit()})
        days = [d for d in days if 0 <= d <= 6]
        t = (w.get("uhrzeit") or "09:00").strip()
        try:
            hh, mm = [int(x) for x in t.split(":")]
            assert 0 <= hh < 24 and 0 <= mm < 60
        except (ValueError, AssertionError):
            raise PlanError("Uhrzeit bitte als HH:MM.")
        when.update(tage=days, uhrzeit="%02d:%02d" % (hh, mm))
    elif kind == "intervall":
        unit = (w.get("einheit") or "minuten").lower()
        if unit not in UNITS:
            raise PlanError("Einheit: sekunden, minuten, stunden oder tage.")
        every = _int(w.get("alle"), "Abstand", 1, 100000)
        secs = every * UNITS[unit]
        if secs < min_interval():
            raise PlanError("Kürzester erlaubter Abstand ist %d Sekunden (Einstellung des Admins)." % min_interval())
        when.update(alle=every, einheit=unit)
    elif kind == "einmalig":
        when["am"] = _ts(w.get("am"), "Zeitpunkt")

    v = plan.get("wen") or {}
    wk = v.get("art") or "postfach"
    if wk not in WHO_KINDS:
        raise PlanError("An wen: adressen, postfach, recruiting oder posteingang.")
    who = {"art": wk}
    if wk == "adressen":
        addrs = [a for a in _list(v.get("adressen")) if "@" in a]
        if not addrs:
            raise PlanError("Mindestens eine Adresse angeben.")
        if len(addrs) > 500:
            raise PlanError("Höchstens 500 Adressen.")
        who["adressen"] = addrs
    elif wk == "postfach":
        reply = v.get("stopp_bei_antwort", v.get("nur_ohne_antwort"))
        z = v.get("zaehlen") or {}
        zw = mailtext.phrases(z.get("stichworte"))
        who.update(max_alter_tage=_int(v.get("max_alter_tage"), "Ältere ignorieren ab", 1, 730, 60),
                   nur_ohne_antwort=reply is not False,
                   betreff_enthaelt=(v.get("betreff_enthaelt") or "").strip(), betreff_nicht=(v.get("betreff_nicht") or "").strip(),
                   nur_domains=_list(v.get("nur_domains")), domains_aus=_list(v.get("domains_aus")), adressen_aus=_list(v.get("adressen_aus")),
                   text_enthaelt=mailtext.phrases(v.get("text_enthaelt"))[:40], text_nicht=mailtext.phrases(v.get("text_nicht"))[:40],
                   antwort_firma=bool(v.get("antwort_firma")), antwort_betreff=bool(v.get("antwort_betreff")),
                   stopp_wenn_nachgefasst=v.get("stopp_wenn_nachgefasst") is not False,
                   entwurf_da_ueberspringen=v.get("entwurf_da_ueberspringen") is not False,
                   einmal_pro_verlauf=bool(v.get("einmal_pro_verlauf")),
                   zaehlen={"stichworte": zw[:40], "max": _int(z.get("max"), "Höchstens so viele", 1, 50, 2)} if zw else None)
    elif wk == "posteingang":
        from . import sorting
        cats = [c for c in _list(v.get("kategorien") or v.get("kategorie")) if c in sorting.KEYS] or ["bewerbung"]
        who.update(kategorien=cats, max_alter_tage=_int(v.get("max_alter_tage"), "Ältere ignorieren ab", 1, 60, 14),
                   nur_ohne_antwort=v.get("nur_ohne_antwort") is not False)
    else:
        phase = v.get("phase") or "vorgestellt"
        if phase not in recruit.STAGE_LABEL:
            raise PlanError("Phase: %s." % ", ".join(recruit.STAGE_LABEL))
        job = v.get("auftrag_id")
        if job not in (None, "", 0) and not db.one("SELECT id FROM rc_jobs WHERE id=?", (int(job),)):
            raise PlanError("Auftrag %s gibt es nicht." % job)
        emp = v.get("empfaenger") or "kandidat"
        if emp not in ("kandidat", "ansprechpartner"):
            raise PlanError("Empfänger: kandidat oder ansprechpartner.")
        who.update(phase=phase, auftrag_id=int(job) if job not in (None, "", 0) else None,
                   seit_tagen=_int(v.get("seit_tagen"), "Seit Tagen", 0, 3650, 0), empfaenger=emp)

    if kind == "ereignis" and wk not in ("recruiting", "posteingang"):
        raise PlanError("Ein Ereignis löst nur aus: neue Phase (an wen: recruiting) oder neue Mail (an wen: posteingang).")
    stages = []
    for i, s in enumerate(plan.get("stufen") or []):
        label = "Stufe %d" % (i + 1)
        ref = s.get("bezug") or "versand"
        if ref not in ("versand", "termin"):
            raise PlanError("%s: Bezug versand oder termin." % label)
        if ref == "termin" and wk != "postfach":
            raise PlanError("%s: „ab Termin in der Mail“ geht nur mit Mails aus dem Postfach." % label)
        st = {"nach_tagen": _int(s.get("nach_tagen"), label + ": nach Tagen", -60 if ref == "termin" else 0, 3650, 0), "bezug": ref}
        if (s.get("uhrzeit") or "").strip():
            try:
                hh, mm = [int(x) for x in s["uhrzeit"].strip().split(":")]
                assert 0 <= hh < 24 and 0 <= mm < 60
            except (ValueError, AssertionError):
                raise PlanError("%s: Uhrzeit bitte als HH:MM." % label)
            st["uhrzeit"] = "%02d:%02d" % (hh, mm)
        elif ref == "termin":
            st["uhrzeit"] = "08:00"
        anweisung = (s.get("anweisung") or (s.get("claude") or {}).get("anweisung") or "").strip()
        tid = s.get("vorlage_id")
        if anweisung:
            st["anweisung"] = anweisung[:3000]
        elif not tid or not db.one("SELECT id FROM templates WHERE id=?", (int(tid),)):
            raise PlanError("%s: Vorlage oder Anweisung an Claude fehlt." % label)
        else:
            st["vorlage_id"] = int(tid)
        stages.append(st)
    action = plan.get("aktion") or "mail"
    if action not in ("mail", "bericht"):
        raise PlanError("Aktion: mail oder bericht.")
    if action == "mail" and not stages:
        raise PlanError("Mindestens eine Stufe mit Vorlage angeben.")
    if any(b["bezug"] == a["bezug"] and b["nach_tagen"] < a["nach_tagen"] for a, b in zip(stages, stages[1:])):
        raise PlanError("Stufen bitte in zeitlicher Reihenfolge (nach Tagen aufsteigend).")

    st = plan.get("stopp") or {}
    stop = {"nach_mails": _int(st.get("nach_mails"), "Stopp nach Mails", 1, 100000, 0) if st.get("nach_mails") else None,
            "bis": _ts(st.get("bis"), "Stopp-Datum") if st.get("bis") else None}
    repeat = bool(plan.get("wiederholen"))
    if repeat and when["art"] == "einmalig":
        repeat = False
    if repeat and not stop["nach_mails"] and not stop["bis"]:
        raise PlanError("Wer wiederholt, braucht einen Stopp (nach Mails oder Datum).")
    return {"wann": when, "wen": who, "stufen": stages, "wiederholen": repeat, "stopp": stop, "aktion": action,
            "pro_lauf": _int(plan.get("pro_lauf"), "Höchstens pro Lauf", 1, 1000, 50),
            "after_id": plan.get("after_id", 0)}


# ---------------------------------------------------------------- Zeit
def _schedule_next(when, after):
    base = datetime.fromtimestamp(after)
    hh, mm = [int(x) for x in when["uhrzeit"].split(":")]
    days = when.get("tage") or list(range(7))
    for i in range(0, 8):
        from datetime import timedelta
        d = (base + timedelta(days=i)).replace(hour=hh, minute=mm, second=0, microsecond=0)
        if d.weekday() in days and d > base:
            return int(d.timestamp())
    return None


def first_run(plan, now=None):
    now = now or time.time()
    w = plan["wann"]
    if w["art"] == "intervall":
        return int(now)                       # erste Mail beim nächsten Takt nach der Freigabe
    if w["art"] == "einmalig":
        return max(int(now), w["am"])
    if w["art"] == "ereignis":
        return int(now)
    return _schedule_next(w, now)


def next_after(plan, after):
    w = plan["wann"]
    if w["art"] == "intervall":
        return int(after + w["alle"] * UNITS[w["einheit"]])
    if w["art"] == "einmalig":
        return None
    if w["art"] == "ereignis":
        return int(after + EVENT_CHECK)
    return _schedule_next(w, after)


def when_text(w):
    if w["art"] == "ereignis":
        return "sofort beim Ereignis"
    if w["art"] == "intervall":
        unit = {"sekunden": "Sekunden", "minuten": "Minuten", "stunden": "Stunden", "tage": "Tage"}[w["einheit"]]
        return "alle %d %s" % (w["alle"], unit) if w["alle"] != 1 else "jede%s %s" % ("n" if w["einheit"] == "tage" else "", unit[:-1] if w["einheit"] != "tage" else "Tag")
    if w["art"] == "einmalig":
        return "einmal am %s" % time.strftime("%d.%m.%Y um %H:%M Uhr", time.localtime(w["am"]))
    days = w.get("tage") or []
    d = "Mo–Fr" if days == [0, 1, 2, 3, 4] else "täglich" if len(days) in (0, 7) else ", ".join(WD[i] for i in days)
    return "%s um %s Uhr" % (d, w["uhrzeit"])


def _tpl_name(tid):
    t = db.one("SELECT name FROM templates WHERE id=?", (tid,))
    return t["name"] if t else "?"


def stage_label(stage):
    """Kurzer Name einer Stufe: Vorlage oder „Text von Claude“."""
    return "Text von Claude" if stage.get("anweisung") else "„%s“" % _tpl_name(stage.get("vorlage_id"))


def stage_when(stage):
    n = stage["nach_tagen"]
    if stage.get("bezug") == "termin":
        day = "am Termintag" if n == 0 else ("%d Tage vor dem Termin" % -n if n < 0 else "%d Tage nach dem Termin" % n)
    else:
        day = "%d Tage nach Bezug" % n if n else "sofort"
    return day + (" um %s Uhr" % stage["uhrzeit"] if stage.get("uhrzeit") else "")


def describe(plan, routine=None):
    w, v, stages, stop = plan["wann"], plan["wen"], plan["stufen"], plan["stopp"]
    if v["art"] == "adressen":
        who = ", ".join(v["adressen"][:3]) + (" und %d weitere" % (len(v["adressen"]) - 3) if len(v["adressen"]) > 3 else "")
    elif v["art"] == "postfach":
        cond = [" ohne Antwort" if v["nur_ohne_antwort"] else ""]
        extra = []
        if v["betreff_enthaelt"]:
            extra.append("Betreff enthält „%s“" % v["betreff_enthaelt"])
        if v["betreff_nicht"]:
            extra.append("nicht „%s“" % v["betreff_nicht"])
        if v["nur_domains"]:
            extra.append("nur " + ", ".join(v["nur_domains"]))
        if v["domains_aus"] or v["adressen_aus"]:
            extra.append("ohne " + ", ".join(v["domains_aus"] + v["adressen_aus"]))
        if v.get("text_enthaelt"):
            extra.append("Mail enthält „%s“%s" % (v["text_enthaelt"][0], " oder %d weitere Stichworte" % (len(v["text_enthaelt"]) - 1) if len(v["text_enthaelt"]) > 1 else ""))
        if v.get("text_nicht"):
            extra.append("nicht wenn „%s“%s" % (v["text_nicht"][0], " u. a." if len(v["text_nicht"]) > 1 else ""))
        who = "Empfänger gesendeter Mails der letzten %d Tage%s%s" % (v["max_alter_tage"], cond[0], " (" + "; ".join(extra) + ")" if extra else "")
    elif v["art"] == "posteingang":
        from . import sorting
        who = "Absender neuer Mails in %s" % ", ".join("„%s“" % sorting.LABEL.get(c, c) for c in v["kategorien"])
    else:
        job = db.one("SELECT title FROM rc_jobs WHERE id=?", (v["auftrag_id"],)) if v.get("auftrag_id") else None
        who = "%s in Phase „%s“%s%s" % ("Kandidaten" if v["empfaenger"] == "kandidat" else "Ansprechpartner beim Kunden für Kandidaten",
                                       recruit.STAGE_LABEL[v["phase"]], " im Auftrag „%s“" % job["title"] if job else "",
                                       " seit mindestens %d Tagen" % v["seit_tagen"] if v["seit_tagen"] else "")
    text = "%s: %s." % (when_text(w)[0].upper() + when_text(w)[1:], who)
    if plan["aktion"] == "bericht":
        text += " Statt Mails bekommt der Ersteller einen Bericht mit allen Treffern."
    elif len(stages) == 1:
        text += " Mail %s, %s%s." % ("mit Text von Claude" if stages[0].get("anweisung") else "mit Vorlage " + stage_label(stages[0]),
                                     stage_when(stages[0]), ", bei jedem Lauf erneut" if plan["wiederholen"] else "")
    else:
        text += " " + ", ".join("Stufe %d %s: %s" % (i + 1, stage_when(s), stage_label(s))
                                for i, s in enumerate(stages)) + ("; danach die letzte Stufe bei jedem Lauf erneut" if plan["wiederholen"] else "") + "."
    stops = []
    if stop.get("nach_mails"):
        stops.append("nach %d Mails" % stop["nach_mails"])
    if stop.get("bis"):
        stops.append("am %s" % time.strftime("%d.%m.%Y", time.localtime(stop["bis"])))
    if v["art"] == "postfach" and v["nur_ohne_antwort"]:
        stops.append("für jeden, der antwortet" + (" (auch über Kollegen derselben Firma)" if v.get("antwort_firma") else ""))
    if v["art"] == "postfach" and v.get("zaehlen"):
        stops.append("nach %d solchen Mails im Verlauf (dann „Bitte selbst prüfen“)" % v["zaehlen"]["max"])
    if v["art"] == "recruiting":
        stops.append("für jeden, dessen Phase sich ändert")
    if v["art"] == "posteingang" and v["nur_ohne_antwort"]:
        stops.append("sobald du selbst geantwortet hast")
    if stops:
        text += " Stopp " + ", ".join(stops) + "."
    if routine and plan["aktion"] == "mail":
        text += {"review": " Jede Mail wartet auf Freigabe, bevor sie rausgeht.",
                 "draft": " Mails landen als Entwurf im Postfach, abgeschickt wird von Hand.",
                 "auto": " Mails gehen ohne Freigabe raus, höchstens %s am Tag." % routine.get("daily_limit", 20)}.get(routine.get("mode"), "")
    return text


# ---------------------------------------------------------------- Treffer
def _blocked():
    return {r["email"].lower() for r in db.q("SELECT email FROM contacts WHERE no_reminders=1")}


def targets(routine, provider=None, now=None):
    """Alle Treffer, unabhängig davon, ob gerade eine Stufe fällig ist.
    Ein Treffer: key, to [(name, email)], ref (Bezugszeit), subject, message_id, fields (Zusatzfelder)."""
    from . import engine
    plan, now = routine["params"], now or time.time()
    v = plan["wen"]
    blocked = _blocked()
    out, skipped = [], []
    if v["art"] == "adressen":
        ref = plan.get("approved_at") or now
        for a in v["adressen"]:
            if a in blocked:
                skipped.append({"to": a, "subject": "", "reason": "Kontakt will keine Mails"})
                continue
            out.append({"key": "adr:" + a, "to": [("", a)], "ref": ref, "subject": routine["name"], "message_id": "", "fields": {}})
        return out, skipped
    if v["art"] == "posteingang":
        from . import postfach
        since = int(plan.get("approved_at") or now - v["max_alter_tage"] * 86400)    # nach der Freigabe nur neue Mails
        since = max(since, int(now - v["max_alter_tage"] * 86400))
        rows = db.q("SELECT * FROM mail_sort WHERE mailbox=? AND category IN (%s) AND at>=? ORDER BY at" % ",".join("?" * len(v["kategorien"])),
                    [routine["mailbox"]] + v["kategorien"] + [since])
        for r in rows:
            e = (r["from_email"] or "").lower()
            if not e:
                continue
            if e in blocked:
                skipped.append({"to": e, "subject": r["subject"] or "", "reason": "Kontakt will keine Mails"})
                continue
            if v["nur_ohne_antwort"] and postfach.replied_since(r, r["at"] or 0):
                skipped.append({"to": e, "subject": r["subject"] or "", "reason": "schon beantwortet"})
                continue
            out.append({"key": r["conversation_id"] or "in:%d" % r["id"], "to": [(r["from_name"] or "", e)], "ref": r["at"],
                        "subject": r["subject"] or "", "message_id": r["message_id"], "fields": {}})
        return out, skipped
    if v["art"] == "recruiting":
        sql = ("SELECT p.id, p.stage, p.updated, p.job_id, c.first_name, c.last_name, c.email, c.status AS cstatus, c.position AS cpos, "
               "j.title, co.name AS company, ct.name AS contact_name, ct.email AS contact_email "
               "FROM rc_pipeline p JOIN rc_candidates c ON c.id=p.candidate_id LEFT JOIN rc_jobs j ON j.id=p.job_id "
               "LEFT JOIN rc_companies co ON co.id=j.company_id LEFT JOIN rc_contacts ct ON ct.id=j.contact_id "
               "WHERE p.stage=? AND p.updated<=?")
        args = [v["phase"], int(now - v["seit_tagen"] * 86400)]
        if v.get("auftrag_id"):
            sql += " AND p.job_id=?"
            args.append(v["auftrag_id"])
        for r in db.q(sql + " ORDER BY p.updated", args):
            cname = " ".join(x for x in (r["first_name"], r["last_name"]) if x)
            if v["empfaenger"] == "kandidat":
                to, label = (cname, (r["email"] or "").lower()), cname
                if r["cstatus"] == "gesperrt":
                    skipped.append({"to": cname, "subject": r["title"] or "", "reason": "Kandidat: nicht kontaktieren"})
                    continue
            else:
                to, label = (r["contact_name"] or "", (r["contact_email"] or "").lower()), r["contact_name"] or r["company"] or "?"
            if not to[1]:
                skipped.append({"to": label, "subject": r["title"] or "", "reason": "keine Mail-Adresse hinterlegt"})
                continue
            if to[1] in blocked:
                skipped.append({"to": to[1], "subject": r["title"] or "", "reason": "Kontakt will keine Mails"})
                continue
            out.append({"key": "rc:%d:%s" % (r["id"], r["stage"]), "to": [to], "ref": r["updated"], "subject": r["title"] or "",
                        "message_id": "", "fields": {"auftrag": r["title"] or "", "kunde": r["company"] or "", "kandidat": cname}})
        return out, skipped
    # Postfach
    p = providers.get() if provider is None else provider
    mailbox = routine["mailbox"]
    own = engine.domain(mailbox)
    internal = set(engine.norm_list(db.setting("internal_domains"))) | ({own} if own not in engine.FREEMAIL else set())
    first = {}
    want = v.get("text_enthaelt") or []
    for m in p.sent(mailbox, int(now - v["max_alter_tage"] * 86400), int(now)):
        c = m["conversation_id"]
        if not c:
            continue
        if want:   # mit Stichworten: die jüngste passende eigene Mail im Verlauf ist der Bezug
            if not mailtext.contains_any(m["subject"] + "\n" + mailtext.own_part(m.get("text") or ""), want):
                continue
            if c not in first or m["at"] > first[c]["at"]:
                first[c] = m
        elif c not in first or m["at"] < first[c]["at"]:
            first[c] = m
    termin = any(st.get("bezug") == "termin" for st in plan["stufen"])
    for m in sorted(first.values(), key=lambda m: m["at"]):
        subj = m["subject"] or ""
        ext = [(n, e) for n, e in m["to"] if e and engine.domain(e) not in internal]
        own_text = mailtext.own_part(m.get("text") or "")

        def skip(reason, review=False):
            skipped.append({"to": ", ".join(e for _, e in m["to"]), "subject": subj, "reason": reason, "review": review,
                            "key": m["conversation_id"]})

        if not ext:
            skip("nur interne Empfänger")
            continue
        if v["nur_domains"] and not any(engine.domain(e) in v["nur_domains"] for _, e in ext):
            skip("Domain nicht in der Auswahl")
            continue
        ext = [(n, e) for n, e in ext if engine.domain(e) not in v["domains_aus"] and e not in v["adressen_aus"] and e not in blocked]
        if not ext:
            skip("Empfänger ausgeschlossen")
            continue
        if v["betreff_enthaelt"] and v["betreff_enthaelt"].lower() not in subj.lower():
            skip("Betreff passt nicht")
            continue
        if v["betreff_nicht"] and v["betreff_nicht"].lower() in subj.lower():
            skip("Betreff ausgeschlossen")
            continue
        if v.get("text_nicht") and mailtext.contains_any(subj + "\n" + own_text, v["text_nicht"]):
            skip("Mail enthält „%s“" % mailtext.contains_any(subj + "\n" + own_text, v["text_nicht"])[0])
            continue
        if v.get("einmal_pro_verlauf") and routine.get("id") and db.one(
                "SELECT id FROM outbox WHERE conversation_id=? AND routine_id!=? AND status IN (%s) LIMIT 1" % ",".join("?" * len(TAKEN)),
                (m["conversation_id"], routine["id"]) + TAKEN):
            skip("Verlauf wird schon von einer anderen Routine bedient")
            continue
        thread = p.thread(mailbox, m["conversation_id"])
        later = [t for t in thread if t["at"] > m["at"] and t["id"] != m["id"]]
        ours = db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=? AND conversation_id=? AND status IN ('sent','draft')",
                      (routine["id"], m["conversation_id"]))["n"] if routine.get("id") else 0
        if v["nur_ohne_antwort"] and any(t["direction"] == "in" and not t["auto"] for t in later):
            skip("hat geantwortet")
            continue
        if v.get("stopp_wenn_nachgefasst", True) and sum(1 for t in later if t["direction"] == "out") > ours:
            skip("schon von Hand nachgefasst")
            continue
        verdict = _wider_checks(p, mailbox, v, m, ext, internal)
        if verdict:
            skip(*verdict)
            continue
        if v.get("entwurf_da_ueberspringen", True) and hasattr(p, "drafts") and p.drafts(mailbox, m["conversation_id"]):
            skip("im Verlauf liegt schon ein Entwurf")
            continue
        if v.get("zaehlen"):
            z = v["zaehlen"]
            n = sum(1 for t in thread if t["direction"] == "out" and mailtext.contains_any(mailtext.own_part(t.get("text") or ""), z["stichworte"]))
            if n >= z["max"]:
                skip("schon %d solche Mails ohne Rückmeldung, bitte selbst entscheiden (Absage oder persönlicher Kontakt?)" % n, True)
                continue
        t = {"key": m["conversation_id"], "to": ext, "ref": m["at"], "sent_at": m["at"], "subject": subj, "message_id": m["id"],
             "fields": {}, "du": mailtext.du_form(m.get("text") or "")}
        if termin:
            hit, why = mailtext.appointment(m.get("text") or "", m["at"])
            if not hit:
                skip("Termin nicht eindeutig: " + why, True)
                continue
            when = hit[0]
            if when.date() < datetime.fromtimestamp(now).date():
                skip("Termin am %s ist vorbei" % when.strftime("%d.%m.%Y"))
                continue
            t["termin"] = int(when.timestamp())
            t["fields"]["termin"] = when.strftime("%d.%m.%Y") + (" um %s Uhr" % when.strftime("%H:%M") if hit[1] else "")
        out.append(t)
    return out, skipped


FREEMAIL_HINT = ("gmail.", "googlemail.", "gmx.", "web.de", "outlook.", "hotmail.", "t-online.", "icloud.", "yahoo.", "live.", "aol.")


def _wider_checks(p, mailbox, v, m, ext, internal):
    """Antworten außerhalb des Verlaufs: von Kollegen derselben Firma oder zum selben Betreff.
    Gibt (Grund, bitte_selbst_pruefen) zurück oder None."""
    from . import engine
    if not hasattr(p, "search") or not (v.get("antwort_firma") or v.get("antwort_betreff")):
        return None
    subj = compose.clean_subject(m["subject"] or "")
    names = [w for n, _ in ext for w in (n or "").split() if len(w) > 2]
    if v.get("antwort_firma"):
        for dom in {engine.domain(e) for _, e in ext}:
            if not dom or dom in internal or dom in engine.FREEMAIL or dom.startswith(FREEMAIL_HINT):
                continue
            for x in p.search(mailbox, m["at"] + 1, sender=dom):
                if x["direction"] != "in" or x["auto"] or x["conversation_id"] == m["conversation_id"]:
                    continue
                same = subj and compose.clean_subject(x["subject"]).lower() == subj.lower()
                about = any(w.lower() in mailtext.norm(x["subject"] + " " + (x.get("text") or "")) for w in names)
                if same or about:
                    return ("Antwort von %s (selbe Firma)" % x["from_email"], False)
                return ("Seit dem Versand kam eine Mail von %s (selbe Firma), Thema unklar" % x["from_email"], True)
    if v.get("antwort_betreff") and len(subj) >= 6:
        for x in p.search(mailbox, m["at"] + 1, query=subj):
            if x["conversation_id"] == m["conversation_id"] or x["auto"] or x["id"] == m["id"]:
                continue
            # Die Suche trifft auch Wörter im Text: zählen soll nur derselbe Betreff
            if subj.lower() not in compose.clean_subject(x["subject"] or "").lower():
                continue
            if x["direction"] == "in":
                return ("Antwort zum selben Betreff von %s" % x["from_email"], False)
            return ("zum selben Betreff schon wieder geschrieben", False)
    return None


def _done_count(routine, key):
    if not routine.get("id"):
        return 0, False
    r = db.one("SELECT COUNT(*) AS n, SUM(status IN ('pending','approved','claude')) AS open FROM outbox "
               "WHERE routine_id=? AND conversation_id=? AND status IN (%s)" % ",".join("?" * len(DONE)),
               (routine["id"], key) + DONE)
    return r["n"] or 0, bool(r["open"])


def stage_for(plan, n):
    """Welche Stufe kommt als n-te Mail (0-basiert)? None = Reihe zu Ende."""
    st = plan["stufen"]
    if n < len(st):
        return n, st[n]
    if plan["wiederholen"] and st:
        return len(st) - 1, st[-1]
    return None, None


def due_at(target, stage):
    """Wann ist diese Stufe für diesen Treffer fällig? Ab Versand (bzw. Bezug) oder ab dem Termin in der Mail, mit Uhrzeit."""
    from datetime import timedelta
    base = target.get("termin") if stage.get("bezug") == "termin" else target["ref"]
    if base is None:
        return None
    if stage.get("uhrzeit"):
        hh, mm = [int(x) for x in stage["uhrzeit"].split(":")]
        d = datetime.fromtimestamp(base) + timedelta(days=stage["nach_tagen"])
        return int(d.replace(hour=hh, minute=mm, second=0, microsecond=0).timestamp())
    return int(base + stage["nach_tagen"] * 86400)


def due(routine, tgts, now):
    """Treffer, bei denen jetzt eine Stufe fällig ist: [(treffer, stufen_index, stufe, nummer)]."""
    plan, out, waiting = routine["params"], [], []
    for t in tgts:
        n, is_open = _done_count(routine, t["key"])
        idx, stage = stage_for(plan, n)
        if stage is None:
            continue
        if is_open:
            waiting.append({"to": ", ".join(e for _, e in t["to"]), "subject": t["subject"], "reason": "vorige Mail wartet noch auf Freigabe oder auf Claude"})
            continue
        at = due_at(t, stage)
        if at is None or now < at:
            continue
        out.append((t, idx, stage, n + 1))
    return out, waiting


def total_sent(routine):
    return db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=? AND status IN ('sent','draft','pending','approved','claude') AND id>?",
                  (routine["id"], routine["params"].get("after_id", 0)))["n"]


# ---------------------------------------------------------------- Mails
def reply_subject(target):
    s = compose.clean_subject(target["subject"] or "")
    return ("AW: " + s) if target.get("message_id") else s


def build(routine, target, stage, number, settings, now=None, text=None):
    """Mail für einen Treffer setzen: aus der Vorlage der Stufe oder aus einem Text von Claude (text).
    Format (Schrift, Anrede, Gruß, Signatur) kommt vom Inhaber des Postfachs."""
    from . import engine
    now = now or time.time()
    if text is not None:
        tpl = {"subject": "", "salutation": "", "body": text.replace("{{", "{ {"), "closing": ""}
    else:
        tpl = db.one("SELECT * FROM templates WHERE id=?", (stage.get("vorlage_id"),))
        if not tpl:
            raise compose.TemplateError("Vorlage gibt es nicht mehr.")
    fields, contact = compose.fields_for(target["to"], target["subject"], target.get("sent_at") or target["ref"],
                                         engine.sender_name(routine["mailbox"]), now)
    fields.update(target.get("fields") or {})
    fields["stufe"] = str(number)
    if not (tpl.get("subject") or "").strip():   # leerer Betreff: Antwort im Verlauf mit „AW: …“
        tpl = dict(tpl, subject=reply_subject(target).replace("{{", "{ {"))
    du = target.get("du") if not (contact or {}).get("address") else None
    mail = compose.render(tpl, fields, contact, many=len(target["to"]) > 1, sender_name=fields["absender"], settings=settings,
                          prefs=compose.prefs_for_mailbox(routine["mailbox"], settings), du=du)
    mail["to"] = target["to"]
    return mail


def run(routine, run_id, settings, provider, now, log, counts):
    """Ein Lauf nach Bauplan. Gibt True zurück, wenn die Routine danach fertig ist (Stopp erreicht)."""
    from . import calendar_, engine
    plan = routine["params"]
    stop = plan["stopp"]
    if stop.get("bis") and now >= stop["bis"]:
        log.append({"result": "beendet", "reason": "Stopp-Datum erreicht"})
        return True
    tgts, skipped = targets(routine, provider, now)
    review = [sk for sk in skipped if sk.get("review")]
    for sk in skipped:
        log.append({"to": sk["to"], "subject": sk["subject"], "reason": sk["reason"],
                    "result": "bitte selbst prüfen" if sk.get("review") else "übersprungen"})
    counts["skipped"] += len(skipped)
    _notify_review(routine, review)
    if plan["aktion"] == "bericht":
        counts["found"] = len(tgts)
        lines = ["- %s%s" % (", ".join(e for _, e in t["to"]), " · " + t["subject"] if t["subject"] else "") for t in tgts[:50]]
        body = "\n".join(lines) or "Keine Treffer."
        calendar_.notify(routine["created_by"], "routine", "Bericht „%s“: %d Treffer" % (routine["name"], len(tgts)), body,
                         "#/mail/routinen/%d" % routine["id"])
        log.append({"result": "Bericht", "reason": "%d Treffer an %s" % (len(tgts), engine.sender_name(routine["mailbox"]) or "Ersteller")})
        return plan["wann"]["art"] == "einmalig"
    hits, waiting = due(routine, tgts, now)
    for w in waiting:
        log.append(dict(w, result="übersprungen"))
    counts["skipped"] += len(waiting)
    counts["found"] = len(hits)
    room = min(routine["daily_limit"] - engine.sent_today(routine["id"]), int(settings["global_daily_limit"] or 50) - engine.sent_today(),
               plan["pro_lauf"])
    left = (stop["nach_mails"] - total_sent(routine)) if stop.get("nach_mails") else None
    for t, idx, stage, number in hits:
        entry = {"to": ", ".join(e for _, e in t["to"]), "subject": t["subject"]}
        if left is not None and left <= 0:
            break
        if room <= 0:
            log.append(dict(entry, result="übersprungen", reason="Tageslimit oder Höchstzahl pro Lauf erreicht"))
            counts["skipped"] += 1
            continue
        if stage.get("anweisung"):   # Text schreibt Claude: Platz in der Ausgangsliste reservieren
            db.x("INSERT INTO outbox(run_id, routine_id, mailbox, conversation_id, message_id, to_json, to_label, "
                 "subject, plain, html, fixes, status, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (run_id, routine["id"], routine["mailbox"], t["key"], t["message_id"], json.dumps(t["to"]), entry["to"],
                  reply_subject(t), stage["anweisung"], "", json.dumps({"du": t.get("du"), "fields": t.get("fields") or {},
                                                                        "ref": t.get("sent_at") or t["ref"], "subject": t["subject"],
                                                                        "stufe": number}, ensure_ascii=False),
                  "claude", db.now()))
            room -= 1
            if left is not None:
                left -= 1
            counts["queued"] += 1
            log.append(dict(entry, result="wartet auf Claude", reason="Stufe %d" % (idx + 1)))
            continue
        try:
            mail = build(routine, t, stage, number, settings, now)
        except compose.TemplateError as e:
            log.append(dict(entry, result="Fehler", reason=str(e)))
            counts["skipped"] += 1
            continue
        oid = db.x("INSERT INTO outbox(run_id, routine_id, mailbox, conversation_id, message_id, to_json, to_label, "
                   "subject, plain, html, fixes, status, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (run_id, routine["id"], routine["mailbox"], t["key"], t["message_id"], json.dumps(mail["to"]),
                    entry["to"], mail["subject"], mail["plain"], mail["html"],
                    json.dumps(mail["fixes"] + mail["warnings"], ensure_ascii=False), "pending", db.now()))
        room -= 1
        if left is not None:
            left -= 1
        entry["subject"] = mail["subject"]
        stage_txt = "Stufe %d" % (idx + 1)
        if routine["mode"] == "auto" and routine["approved_by"]:
            res = engine.deliver(oid, None, action="send", provider=provider)
            ok = res["status"] == "sent"
            counts["sent"] += 1 if ok else 0
            log.append(dict(entry, result="gesendet" if ok else "Fehler", reason=res.get("error") or stage_txt))
        elif routine["mode"] == "draft":
            res = engine.deliver(oid, None, action="draft", provider=provider)
            ok = res["status"] == "draft"
            counts["queued"] += 1 if ok else 0
            log.append(dict(entry, result="Entwurf im Postfach" if ok else "Fehler", reason=res.get("error") or stage_txt))
        else:
            counts["queued"] += 1
            log.append(dict(entry, result="zur Freigabe", reason=stage_txt))
    if left is not None and left <= 0:
        log.append({"result": "beendet", "reason": "%d Mails erreicht" % stop["nach_mails"]})
        return True
    if plan["wann"]["art"] == "einmalig":
        return True
    if not plan["wiederholen"] and plan["wen"]["art"] == "adressen" and \
            all(stage_for(plan, _done_count(routine, t["key"])[0])[1] is None for t in tgts):
        log.append({"result": "beendet", "reason": "alle Stufen an alle Adressen verschickt"})
        return True
    return False


def _notify_review(routine, review):
    """Fälle, die die Regeln nicht sicher entscheiden: als Hinweis an den Ersteller (Glocke, Desktop, Claude-Nachricht)."""
    if not review or not routine.get("id"):
        return
    from . import calendar_
    lines = ["- %s%s: %s" % (r["to"], " · " + r["subject"] if r["subject"] else "", r["reason"]) for r in review[:30]]
    calendar_.notify(routine["created_by"], "routine", "„%s“: %d Fall/Fälle bitte selbst prüfen" % (routine["name"], len(review)),
                     "\n".join(lines), "#/mail/routinen/%d" % routine["id"])


def fire(event, **info):
    """Ereignis aus der Software (neue Phase, neue Mail): passende aktive Routinen mit Auslöser „ereignis“ sofort laufen lassen.
    Fehler hier dürfen die eigentliche Aktion (Phase setzen, Sortieren) nie stören."""
    from . import engine
    if db.setting("kill_switch") == "1":
        return []
    want = {"phase": "recruiting", "mail": "posteingang"}.get(event)
    done = []
    for r in db.q("SELECT id, params, mailbox FROM routines WHERE status='active' AND kind='plan'"):
        try:
            p = json.loads(r["params"] or "{}")
            if p.get("wann", {}).get("art") != "ereignis" or p.get("wen", {}).get("art") != want:
                continue
            if event == "phase" and info.get("stage") and p["wen"].get("phase") != info["stage"]:
                continue
            if event == "mail" and info.get("mailbox") and r["mailbox"] != info["mailbox"]:
                continue
            done.append(engine.run_routine(r["id"], "Ereignis"))
        except Exception as e:      # noqa: BLE001 – läuft im Hintergrund, Fehler kommen ins Protokoll
            db.audit(None, "Ereignis-Routine fehlgeschlagen", "#%s: %s" % (r["id"], e))
    from . import werkstatt
    return done + werkstatt.fire(event, **info)


def _readable(text):
    from . import sorting
    return sorting.readable(text)      # ohne lange Tracking-Links und Füllzeichen: spart Claude Nutzungslimit


# ---------------------------------------------------------------- Texte von Claude
def claude_open(user):
    """Offene Claude-Aufgaben, die der Nutzer bearbeiten darf, mit Verlauf als Kontext."""
    from . import engine
    rows = db.q("SELECT o.*, COALESCE(r.name, 'Antwort aus dem Posteingang') AS routine, r.created_by FROM outbox o "
                "LEFT JOIN routines r ON r.id=o.routine_id WHERE o.status='claude' ORDER BY o.id LIMIT 30")
    out = []
    p = providers.get()
    for o in rows:
        if not engine.may_decide(o, user):
            continue
        ctx = []
        if o["message_id"]:
            try:
                for m in p.thread(o["mailbox"], o["conversation_id"])[-4:]:      # kurz halten: schont das Nutzungslimit von Claude
                    ctx.append({"von": m["from_email"], "am": time.strftime("%d.%m.%Y %H:%M", time.localtime(m["at"])),
                                "betreff": m["subject"], "text": mailtext.own_part(_readable(m.get("text") or ""))[:1200]})
            except providers.ProviderError as e:
                ctx.append({"fehler": str(e)})
        meta = json.loads(o["fixes"] or "{}") if (o["fixes"] or "").startswith("{") else {}
        out.append({"id": o["id"], "routine": o["routine"], "an": o["to_label"], "betreff": o["subject"],
                    "anweisung": o["plain"], "du": meta.get("du"), "verlauf": ctx})
    return out


def claude_write(user, oid, text, subject=None):
    """Claude liefert den Text einer Stufe (nur der Hauptteil, ohne Anrede und Gruß). Die Software setzt die Mail nach DIN 5008,
    mit Anrede, Gruß und Signatur des Absenders. Danach wartet sie auf Freigabe oder liegt als Entwurf in Outlook."""
    from . import engine
    o = db.one("SELECT * FROM outbox WHERE id=?", (oid,))
    if not o or o["status"] != "claude":
        raise compose.TemplateError("Diese Aufgabe gibt es nicht oder sie ist schon erledigt.")
    if not engine.may_decide(o, user):
        raise compose.TemplateError("Keine Berechtigung für diese Aufgabe.")
    text = (text or "").strip()
    if len(text) < 10:
        raise compose.TemplateError("Text fehlt.")
    meta = json.loads(o["fixes"] or "{}") if (o["fixes"] or "").startswith("{") else {}
    routine = engine.get_routine(o["routine_id"]) if o["routine_id"] else {"mailbox": o["mailbox"], "mode": meta.get("mode") or "draft"}
    target = {"to": [tuple(x) for x in json.loads(o["to_json"] or "[]")], "subject": meta.get("subject") or o["subject"],
              "ref": meta.get("ref") or o["created"], "message_id": o["message_id"], "fields": meta.get("fields") or {}, "du": meta.get("du")}
    mail = build(routine, target, {}, meta.get("stufe") or 1, db.settings(), text=text)
    if meta.get("betreff_fest"):          # Werkstatt-Skript: Betreff steht schon fest (kein „AW:“)
        mail["subject"] = meta["subject"]
    if subject and subject.strip():
        mail["subject"] = subject.strip()[:200]
    db.x("UPDATE outbox SET subject=?, plain=?, html=?, fixes=?, status='pending' WHERE id=?",
         (mail["subject"], mail["plain"], mail["html"], json.dumps(mail["fixes"] + mail["warnings"], ensure_ascii=False), oid))
    db.audit(user, "Text von Claude eingesetzt", "%s – %s" % (o["to_label"], mail["subject"]))
    if routine["mode"] == "draft":
        r = engine.deliver(oid, None, action="draft")
        return {"status": r["status"], "error": r.get("error"), "subject": mail["subject"], "plain": mail["plain"]}
    return {"status": "pending", "subject": mail["subject"], "plain": mail["plain"]}


def claude_skip(user, oid, reason):
    """Claude hält eine Mail hier für falsch (z. B. Sache schon geklärt): verwerfen, Grund kommt unter „Bitte selbst prüfen“."""
    from . import engine
    o = db.one("SELECT o.*, COALESCE(r.created_by, o.owner_id) AS created_by, COALESCE(r.name, 'Antwort aus dem Posteingang') AS routine "
               "FROM outbox o LEFT JOIN routines r ON r.id=o.routine_id WHERE o.id=?", (oid,))
    if not o or o["status"] != "claude":
        raise compose.TemplateError("Diese Aufgabe gibt es nicht oder sie ist schon erledigt.")
    if not engine.may_decide(o, user):
        raise compose.TemplateError("Keine Berechtigung für diese Aufgabe.")
    reason = (reason or "").strip()[:500] or "ohne Grund"
    db.x("UPDATE outbox SET status='discarded', decided_by=?, decided_at=?, error=? WHERE id=?",
         (user["id"], db.now(), "Claude: " + reason, oid))
    _notify_review({"id": o["routine_id"] or -1, "name": o["routine"], "created_by": o["created_by"]},
                   [{"to": o["to_label"], "subject": o["subject"], "reason": "Claude hat keinen Entwurf angelegt: " + reason}])
    db.audit(user, "Claude-Aufgabe übersprungen", "%s – %s" % (o["to_label"], reason))
    return {"status": "discarded"}


# ---------------------------------------------------------------- Vorschau
def preview(routine, provider=None, now=None):
    """Was jetzt passieren würde und was danach kommt (Zeitleiste), ohne etwas anzulegen."""
    now = now or time.time()
    plan, s = routine["params"], db.settings()
    tgts, skipped = targets(routine, provider, now)
    if plan["aktion"] == "bericht":
        return {"hits": [{"to": ", ".join(e for _, e in t["to"]), "subject": t["subject"], "sent_at": t["ref"]} for t in tgts],
                "skipped": skipped, "sample": None, "timeline": [], "report": True}
    hits, waiting = due(routine, tgts, now)
    items, sample = [], None
    for t, idx, stage, number in hits:
        e = {"to": ", ".join(e for _, e in t["to"]), "subject": t["subject"], "sent_at": t.get("sent_at") or t["ref"], "stage": idx + 1}
        if stage.get("anweisung"):
            e["subject"] = reply_subject(t) + " (Text schreibt Claude)"
            items.append(e)
            continue
        try:
            mail = build(routine, t, stage, number, s, now)
            sample = sample or mail
            e["subject"] = mail["subject"]
        except compose.TemplateError as ex:
            e["error"] = str(ex)
        items.append(e)
    # Zeitleiste: die nächsten Mails je Treffer, höchstens 30 Zeilen
    timeline = []
    start = routine.get("next_run") or first_run(plan, now)
    runs = [start] if start else []
    while start and len(runs) < 60:
        nxt = next_after(plan, runs[-1])
        if not nxt or nxt > now + 400 * 86400:
            break
        runs.append(nxt)
    cap = plan["stopp"].get("nach_mails")
    already = total_sent(routine) if routine.get("id") else 0
    for t in tgts[:10]:
        n, _ = _done_count(routine, t["key"])
        for when in runs:
            idx, stage = stage_for(plan, n)
            if stage is None:
                break
            at = due_at(t, stage)
            if at is not None and when >= at:
                timeline.append({"when": when, "to": ", ".join(e for _, e in t["to"]), "stage": idx + 1, "template": stage_label(stage).strip("„“")})
                n += 1
    timeline.sort(key=lambda x: x["when"])
    if cap:
        timeline = timeline[:max(0, cap - already)]
    if plan["stopp"].get("bis"):
        timeline = [x for x in timeline if x["when"] < plan["stopp"]["bis"]]
    if not sample and tgts and plan["stufen"] and not plan["stufen"][0].get("anweisung"):
        try:
            sample = build(routine, tgts[0], plan["stufen"][0], 1, s, now)
        except compose.TemplateError:
            pass
    return {"hits": items, "skipped": skipped + waiting, "sample": sample, "timeline": timeline[:30]}
