"""Routinen nach Bauplan: frei zusammengesetzt aus Bausteinen statt fester Arten.

  wann    Zeitplan (Wochentage + Uhrzeit), Intervall (alle N Sekunden/Minuten/Stunden/Tage) oder einmalig
  wen     feste Adressen, Treffer aus dem Postfach oder aus der Recruiting-Datenbank (Phase eines Auftrags)
  stufen  Stufe 1, 2, 3 … je mit Vorlage und "nach Tagen" (gerechnet ab Bezugszeit des Treffers)
  stopp   nach N Mails insgesamt, bis zu einem Datum; Postfach: wenn geantwortet wurde
  aktion  Mail (Freigabe, Entwurf oder automatisch, je nach Modus) oder Bericht an den Ersteller

Claude und Mitarbeiter bauen den Plan, ausgeführt wird er immer gleich: feste Regeln, keine KI.
Grenzen (kürzester Abstand, Tageslimits) stellt der Admin in den Einstellungen ein, nicht der Code."""
import json
import time
from datetime import datetime

from . import compose, db, providers, recruit

UNITS = {"sekunden": 1, "minuten": 60, "stunden": 3600, "tage": 86400}
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
WHEN_KINDS = ("zeitplan", "intervall", "einmalig")
WHO_KINDS = ("adressen", "postfach", "recruiting")
OPEN = ("pending", "approved")
DONE = ("sent", "draft", "pending", "approved", "discarded")   # Stufe gilt als erledigt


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
        raise PlanError("Wann: zeitplan, intervall oder einmalig.")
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
    else:
        when["am"] = _ts(w.get("am"), "Zeitpunkt")

    v = plan.get("wen") or {}
    wk = v.get("art") or "postfach"
    if wk not in WHO_KINDS:
        raise PlanError("An wen: adressen, postfach oder recruiting.")
    who = {"art": wk}
    if wk == "adressen":
        addrs = [a for a in _list(v.get("adressen")) if "@" in a]
        if not addrs:
            raise PlanError("Mindestens eine Adresse angeben.")
        if len(addrs) > 500:
            raise PlanError("Höchstens 500 Adressen.")
        who["adressen"] = addrs
    elif wk == "postfach":
        who.update(max_alter_tage=_int(v.get("max_alter_tage"), "Ältere ignorieren ab", 1, 730, 60),
                   nur_ohne_antwort=v.get("nur_ohne_antwort") is not False,
                   betreff_enthaelt=(v.get("betreff_enthaelt") or "").strip(), betreff_nicht=(v.get("betreff_nicht") or "").strip(),
                   nur_domains=_list(v.get("nur_domains")), domains_aus=_list(v.get("domains_aus")), adressen_aus=_list(v.get("adressen_aus")))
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

    stages = []
    for i, s in enumerate(plan.get("stufen") or []):
        tid = s.get("vorlage_id")
        if not tid or not db.one("SELECT id FROM templates WHERE id=?", (int(tid),)):
            raise PlanError("Stufe %d: Vorlage fehlt." % (i + 1))
        stages.append({"nach_tagen": _int(s.get("nach_tagen"), "Stufe %d: nach Tagen" % (i + 1), 0, 3650, 0), "vorlage_id": int(tid)})
    action = plan.get("aktion") or "mail"
    if action not in ("mail", "bericht"):
        raise PlanError("Aktion: mail oder bericht.")
    if action == "mail" and not stages:
        raise PlanError("Mindestens eine Stufe mit Vorlage angeben.")
    if any(b["nach_tagen"] < a["nach_tagen"] for a, b in zip(stages, stages[1:])):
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
    return _schedule_next(w, now)


def next_after(plan, after):
    w = plan["wann"]
    if w["art"] == "intervall":
        return int(after + w["alle"] * UNITS[w["einheit"]])
    if w["art"] == "einmalig":
        return None
    return _schedule_next(w, after)


def when_text(w):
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
        who = "Empfänger gesendeter Mails der letzten %d Tage%s%s" % (v["max_alter_tage"], cond[0], " (" + "; ".join(extra) + ")" if extra else "")
    else:
        job = db.one("SELECT title FROM rc_jobs WHERE id=?", (v["auftrag_id"],)) if v.get("auftrag_id") else None
        who = "%s in Phase „%s“%s%s" % ("Kandidaten" if v["empfaenger"] == "kandidat" else "Ansprechpartner beim Kunden für Kandidaten",
                                       recruit.STAGE_LABEL[v["phase"]], " im Auftrag „%s“" % job["title"] if job else "",
                                       " seit mindestens %d Tagen" % v["seit_tagen"] if v["seit_tagen"] else "")
    text = "%s: %s." % (when_text(w)[0].upper() + when_text(w)[1:], who)
    if plan["aktion"] == "bericht":
        text += " Statt Mails bekommt der Ersteller einen Bericht mit allen Treffern."
    elif len(stages) == 1:
        text += " Mail mit Vorlage „%s“%s%s." % (_tpl_name(stages[0]["vorlage_id"]),
                                                 " %d Tage nach Bezug" % stages[0]["nach_tagen"] if stages[0]["nach_tagen"] else "",
                                                 ", bei jedem Lauf erneut" if plan["wiederholen"] else "")
    else:
        text += " " + ", ".join("Stufe %d nach %d Tagen „%s“" % (i + 1, s["nach_tagen"], _tpl_name(s["vorlage_id"]))
                                for i, s in enumerate(stages)) + ("; danach die letzte Stufe bei jedem Lauf erneut" if plan["wiederholen"] else "") + "."
    stops = []
    if stop.get("nach_mails"):
        stops.append("nach %d Mails" % stop["nach_mails"])
    if stop.get("bis"):
        stops.append("am %s" % time.strftime("%d.%m.%Y", time.localtime(stop["bis"])))
    if v["art"] == "postfach" and v["nur_ohne_antwort"]:
        stops.append("für jeden, der antwortet")
    if v["art"] == "recruiting":
        stops.append("für jeden, dessen Phase sich ändert")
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
    for m in p.sent(mailbox, int(now - v["max_alter_tage"] * 86400), int(now)):
        c = m["conversation_id"]
        if c and (c not in first or m["at"] < first[c]["at"]):
            first[c] = m
    for m in sorted(first.values(), key=lambda m: m["at"]):
        subj = m["subject"] or ""
        ext = [(n, e) for n, e in m["to"] if e and engine.domain(e) not in internal]

        def skip(reason):
            skipped.append({"to": ", ".join(e for _, e in m["to"]), "subject": subj, "reason": reason})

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
        if v["nur_ohne_antwort"]:
            later = [t for t in p.thread(mailbox, m["conversation_id"]) if t["at"] > m["at"] and t["id"] != m["id"]]
            if any(t["direction"] == "in" and not t["auto"] for t in later):
                skip("hat geantwortet")
                continue
            ours = db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=? AND conversation_id=? AND status IN ('sent','draft')",
                          (routine["id"], m["conversation_id"]))["n"] if routine.get("id") else 0
            if sum(1 for t in later if t["direction"] == "out") > ours:
                skip("schon von Hand nachgefasst")
                continue
        out.append({"key": m["conversation_id"], "to": ext, "ref": m["at"], "subject": subj, "message_id": m["id"], "fields": {}})
    return out, skipped


def _done_count(routine, key):
    if not routine.get("id"):
        return 0, False
    r = db.one("SELECT COUNT(*) AS n, SUM(status IN ('pending','approved')) AS open FROM outbox "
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


def due(routine, tgts, now):
    """Treffer, bei denen jetzt eine Stufe fällig ist: [(treffer, stufen_index, stufe, nummer)]."""
    plan, out, waiting = routine["params"], [], []
    for t in tgts:
        n, is_open = _done_count(routine, t["key"])
        idx, stage = stage_for(plan, n)
        if stage is None:
            continue
        if is_open:
            waiting.append({"to": ", ".join(e for _, e in t["to"]), "subject": t["subject"], "reason": "vorige Mail wartet noch auf Freigabe"})
            continue
        if now < t["ref"] + stage["nach_tagen"] * 86400:
            continue
        out.append((t, idx, stage, n + 1))
    return out, waiting


def total_sent(routine):
    return db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=? AND status IN ('sent','draft','pending','approved') AND id>?",
                  (routine["id"], routine["params"].get("after_id", 0)))["n"]


# ---------------------------------------------------------------- Mails
def build(routine, target, stage, number, settings, now=None):
    from . import engine
    now = now or time.time()
    tpl = db.one("SELECT * FROM templates WHERE id=?", (stage["vorlage_id"],))
    if not tpl:
        raise compose.TemplateError("Vorlage gibt es nicht mehr.")
    fields, contact = compose.fields_for(target["to"], target["subject"], target["ref"], engine.sender_name(routine["mailbox"]), now)
    fields.update(target.get("fields") or {})
    fields["stufe"] = str(number)
    mail = compose.render(tpl, fields, contact, many=len(target["to"]) > 1, sender_name=fields["absender"], settings=settings)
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
    for sk in skipped:
        log.append(dict(sk, result="übersprungen"))
    counts["skipped"] += len(skipped)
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
        e = {"to": ", ".join(e for _, e in t["to"]), "subject": t["subject"], "sent_at": t["ref"], "stage": idx + 1}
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
            if when >= t["ref"] + stage["nach_tagen"] * 86400:
                timeline.append({"when": when, "to": ", ".join(e for _, e in t["to"]), "stage": idx + 1, "template": _tpl_name(stage["vorlage_id"])})
                n += 1
    timeline.sort(key=lambda x: x["when"])
    if cap:
        timeline = timeline[:max(0, cap - already)]
    if plan["stopp"].get("bis"):
        timeline = [x for x in timeline if x["when"] < plan["stopp"]["bis"]]
    if not sample and tgts and plan["stufen"]:
        try:
            sample = build(routine, tgts[0], plan["stufen"][0], 1, s, now)
        except compose.TemplateError:
            pass
    return {"hits": items, "skipped": skipped + waiting, "sample": sample, "timeline": timeline[:30]}
