"""Routinen: unbeantwortete Mails finden, Erinnerungen erzeugen, Freigaben, Versand, Zeitplan.
Alles hier ist festes Skript ohne KI: gleiche Daten ergeben immer dasselbe Ergebnis."""
import json
import threading
import time
from datetime import datetime, timedelta

from . import auth, compose, config, db, plans, providers, werkstatt

KINDS = {"plan": "Routine nach Bauplan", "skript": "Skript aus der Werkstatt", "no_reply": "Erinnerung bei fehlender Antwort", "test_mail": "Testmail in festem Abstand"}
TEST_DEFAULTS = {"every_minutes": 5, "max_mails": 12}
MODES = {"review": "Entwurf zur Freigabe", "draft": "Entwurf in Outlook ablegen", "auto": "Autonom senden"}
# Jede neue oder geänderte Routine ist erst "proposed" (nicht freigegeben) und läuft nie von selbst.
# Erst ein Mensch gibt sie in der Software frei (approve_routine). Claude kann das nicht.
STATUS_LABEL = {"proposed": "nicht freigegeben", "active": "aktiv", "paused": "pausiert"}
DEFAULT_PARAMS = {"days": 21, "max_age_days": 60, "only_domains": [], "exclude_domains": [],
                  "exclude_emails": [], "subject_contains": "", "subject_excludes": ""}
OPEN = ("pending", "approved")          # Outbox-Einträge, die noch warten
BLOCKING = ("pending", "approved", "sent", "draft", "discarded")   # danach nie wieder erinnern
WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
_running = set()
_run_lock = threading.Lock()


class RoutineError(Exception):
    pass


# ---------------------------------------------------------------- Hilfen
def norm_list(v):
    if isinstance(v, str):
        v = v.replace(";", ",").replace("\n", ",").split(",")
    return [s.strip().lower().lstrip("@") for s in (v or []) if s and s.strip()]


def clean_params(p):
    out = dict(DEFAULT_PARAMS)
    p = p or {}
    try:
        out["days"] = max(1, min(int(p.get("days", 21)), 365))
        out["max_age_days"] = max(out["days"] + 1, min(int(p.get("max_age_days", 60)), 730))
    except (TypeError, ValueError):
        raise RoutineError("Tage müssen Zahlen sein.")
    for k in ("only_domains", "exclude_domains", "exclude_emails"):
        out[k] = norm_list(p.get(k))
    for k in ("subject_contains", "subject_excludes"):
        out[k] = (p.get(k) or "").strip()
    return out


def clean_test_params(p):
    """Testmail: Abstand 5 bis 1440 Minuten, höchstens 50 Mails, dann stoppt die Routine von selbst."""
    p = p or {}
    try:
        every = int(p.get("every_minutes", TEST_DEFAULTS["every_minutes"]))
        most = int(p.get("max_mails", TEST_DEFAULTS["max_mails"]))
    except (TypeError, ValueError):
        raise RoutineError("Abstand und Anzahl müssen Zahlen sein.")
    if not 5 <= every <= 1440:
        raise RoutineError("Abstand bitte zwischen 5 und 1440 Minuten.")
    if not 1 <= most <= 50:
        raise RoutineError("Anzahl bitte zwischen 1 und 50 Mails.")
    return {"every_minutes": every, "max_mails": most}


def plan_next(routine, after=None):
    """Nächster Lauf: Testmail im festen Abstand, sonst nach Wochentagen und Uhrzeit."""
    if routine.get("kind") == "test_mail":
        return int((after or time.time()) + routine["params"]["every_minutes"] * 60)
    if routine.get("kind") == "plan":
        return plans.next_after(routine["params"], after or time.time())
    if routine.get("kind") == "skript":
        return werkstatt.next_after(routine["params"], after or time.time())
    return next_run(routine.get("schedule"), after)


def clean_schedule(s):
    if not s:
        return None
    days = sorted({int(d) for d in s.get("days", []) if str(d).isdigit() and 0 <= int(d) <= 6})
    t = (s.get("time") or "09:00").strip()
    try:
        hh, mm = [int(x) for x in t.split(":")]
        assert 0 <= hh < 24 and 0 <= mm < 60
    except (ValueError, AssertionError):
        raise RoutineError("Uhrzeit bitte als HH:MM angeben.")
    if not days:
        return None
    return {"days": days, "time": "%02d:%02d" % (hh, mm)}


def next_run(schedule, after=None):
    if not schedule:
        return None
    base = datetime.fromtimestamp(after or time.time())
    hh, mm = [int(x) for x in schedule["time"].split(":")]
    for i in range(0, 8):
        d = (base + timedelta(days=i)).replace(hour=hh, minute=mm, second=0, microsecond=0)
        if d.weekday() in schedule["days"] and d > base:
            return int(d.timestamp())
    return None


def schedule_label(s):
    if not s:
        return "nur von Hand"
    days = s["days"]
    if days == [0, 1, 2, 3, 4]:
        d = "Mo–Fr"
    elif len(days) == 7:
        d = "täglich"
    else:
        d = ", ".join(WEEKDAYS[i] for i in days)
    return "%s um %s Uhr" % (d, s["time"])


# Bei privaten Postfächern ist die eigene Domain nicht "intern": Bekannte bei outlook.de sind Fremde.
FREEMAIL = {"outlook.de", "outlook.com", "hotmail.de", "hotmail.com", "live.de", "live.com", "msn.com", "gmail.com",
            "googlemail.com", "gmx.de", "gmx.net", "web.de", "t-online.de", "yahoo.de", "yahoo.com", "icloud.com"}


def domain(email):
    return (email or "").rsplit("@", 1)[-1].lower()


def start_of_day():
    return int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def routine_row(r):
    if not r:
        return None
    r = dict(r)
    r["params"] = json.loads(r["params"] or "{}")
    r["schedule"] = json.loads(r["schedule"]) if r["schedule"] else None
    r["schedule_label"] = schedule_label(r["schedule"])
    if r["kind"] == "plan":
        r["schedule_label"] = plans.when_text(r["params"]["wann"])
    if r["kind"] == "skript":
        r["schedule_label"] = werkstatt.when_text(r["params"]["wann"])
    if r["kind"] == "test_mail":
        r["schedule_label"] = "alle %d Min., Stopp nach %d Mails" % (r["params"].get("every_minutes", 5),
                                                                    r["params"].get("max_mails", 12))
    r["mode_label"] = MODES.get(r["mode"], r["mode"])
    r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
    r["summary"] = describe(r)
    r["kind_label"] = KINDS.get(r["kind"], r["kind"])
    return r


def describe(r):
    """Die Routine in einem Absatz normalem Deutsch, für Freigabe und Claude."""
    p = r.get("params") or {}
    if r.get("kind") == "plan":
        return plans.describe(p, r)
    if r.get("kind") == "skript":
        return werkstatt.describe(r)
    if r.get("kind") == "test_mail":
        return "Schickt alle %d Minuten eine Testmail an die Testadresse, höchstens %d." % (
            p.get("every_minutes", 5), p.get("max_mails", 12))
    extra = []
    if p.get("only_domains"):
        extra.append("nur an " + ", ".join(p["only_domains"]))
    if p.get("subject_contains"):
        extra.append("nur wenn der Betreff „%s“ enthält" % p["subject_contains"])
    if p.get("subject_excludes"):
        extra.append("nicht bei Betreff mit „%s“" % p["subject_excludes"])
    if p.get("exclude_domains") or p.get("exclude_emails"):
        extra.append("ohne " + ", ".join((p.get("exclude_domains") or []) + (p.get("exclude_emails") or [])))
    t = db.one("SELECT name FROM templates WHERE id=?", (r.get("template_id"),))
    text = "Erinnert alle, die seit %d Tagen nicht auf eine gesendete Mail geantwortet haben%s." % (
        p.get("days", 21), " (" + "; ".join(extra) + ")" if extra else "")
    text += " Text: Vorlage „%s“." % (t["name"] if t else "?")
    text += " Läuft %s." % (schedule_label(r["schedule"]) if r.get("schedule") else "nur, wenn jemand sie startet")
    text += {"review": " Jede Mail wartet auf Freigabe, bevor sie rausgeht.",
             "draft": " Mails landen als Entwurf im Postfach, abgeschickt wird von Hand.",
             "auto": " Mails gehen ohne Freigabe raus, höchstens %s am Tag." % r.get("daily_limit", 20)}.get(r.get("mode"), "")
    return text


def get_routine(rid):
    return routine_row(db.one("SELECT * FROM routines WHERE id=?", (rid,)))


# ---------------------------------------------------------------- Routinen anlegen/ändern
def save_routine(data, user, rid=None):
    name = (data.get("name") or "").strip()
    if not name:
        raise RoutineError("Die Routine braucht einen Namen.")
    kind = data.get("kind") or "no_reply"
    if kind not in KINDS:
        raise RoutineError("Unbekannte Art.")
    if kind == "plan":
        try:
            plan = plans.normalize(data.get("plan") or data.get("params"))
        except plans.PlanError as e:
            raise RoutineError(str(e))
        first = (plan["stufen"] or [{}])[0].get("vorlage_id") or data.get("template_id")
        tpl = db.one("SELECT id FROM templates WHERE id=?", (first,)) or db.one("SELECT id FROM templates ORDER BY id LIMIT 1")
    elif kind == "skript":      # schon von werkstatt.normalize geprüft; Vorlage nur als Platzhalter der Tabelle
        tpl = db.one("SELECT id FROM templates ORDER BY id LIMIT 1") or {"id": None}
    else:
        tpl = db.one("SELECT id FROM templates WHERE id=?", (data.get("template_id"),))
    if not tpl or (not tpl["id"] and kind != "skript"):
        raise RoutineError("Bitte eine Vorlage wählen.")
    mode = data.get("mode") or "review"
    if mode not in MODES:
        raise RoutineError("Unbekannter Modus.")
    if kind == "test_mail":           # schickt ohne Freigabe, aber nur an die eigene Testadresse
        if not auth.is_admin(user):
            raise RoutineError("Testmail-Routinen legt nur ein Admin oder Entwickler an.")
        if not (db.setting("test_address") or "").strip():
            raise RoutineError("Erst unter Einstellungen eine Testadresse eintragen. Nur dorthin gehen Testmails.")
        mode = "auto"
    if mode == "auto" and not auth.is_admin(user):
        raise RoutineError("Autonom senden darf nur ein Admin einschalten.")
    if kind == "plan":
        params, sched = plan, None
    elif kind == "skript":
        params, sched = data.get("params"), None
    else:
        params = clean_test_params(data.get("params")) if kind == "test_mail" else clean_params(data.get("params"))
        sched = None if kind == "test_mail" else clean_schedule(data.get("schedule"))
    if kind == "test_mail":
        params["after_id"] = last_outbox_id()     # Zähler beginnt beim Speichern neu
    try:
        limit = max(1, min(int(data.get("daily_limit") or 20), 500))
    except (TypeError, ValueError):
        raise RoutineError("Tageslimit muss eine Zahl sein.")
    mailbox = (data.get("mailbox") or user.get("mailbox") or user["email"]).strip().lower()
    account = getattr(providers.get(), "account", None)
    if account and account():     # persönliches Outlook: es gibt nur das angemeldete Postfach
        mailbox = account().lower()
    elif not auth.is_admin(user) and mailbox != (user.get("mailbox") or user["email"]).lower():
        raise RoutineError("Mitarbeiter können nur ihr eigenes Postfach verwenden.")
    approved = None     # Freigabe kommt immer extra (approve_routine)
    if rid:
        old = get_routine(rid)
        if not old:
            raise RoutineError("Routine nicht gefunden.")
        if not auth.is_admin(user) and old["created_by"] != user["id"]:
            raise RoutineError("Nur eigene Routinen können geändert werden.")
        db.x("UPDATE routines SET name=?, kind=?, params=?, template_id=?, mode=?, schedule=?, daily_limit=?, "
             "mailbox=?, approved_by=?, updated=?, next_run=NULL, status='proposed' WHERE id=?",
             (name, kind, json.dumps(params), tpl["id"], mode, json.dumps(sched) if sched else None, limit,
              mailbox, approved, db.now(), rid))
        db.audit(user, "Routine geändert, wartet auf Freigabe", "%s (%s)" % (name, MODES[mode]))
    else:
        rid = db.x("INSERT INTO routines(name, kind, params, template_id, mode, schedule, daily_limit, status, "
                   "mailbox, created_by, approved_by, created, updated, next_run) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (name, kind, json.dumps(params), tpl["id"], mode, json.dumps(sched) if sched else None, limit,
                    "proposed", mailbox, user["id"], approved, db.now(), db.now(), None))
        db.audit(user, "Routine angelegt, wartet auf Freigabe", "%s (%s, %s)" % (name, MODES[mode], schedule_label(sched)))
    return get_routine(rid)


def approve_routine(rid, user):
    """Ein Mensch gibt die Routine frei; erst dann läuft sie nach Zeitplan."""
    r = get_routine(rid)
    if not r or r["status"] == "deleted":
        raise RoutineError("Routine nicht gefunden.")
    if r["status"] != "proposed":
        raise RoutineError("Diese Routine ist schon freigegeben.")
    if not auth.has(user, "mail.bearbeiten"):
        raise RoutineError("Freigeben darf nur, wer Mail-Routinen bearbeiten darf.")
    if not auth.is_admin(user) and r["created_by"] != user["id"]:
        raise RoutineError("Nur eigene Routinen freigeben (oder ein Admin).")
    if r["mode"] == "auto" and not auth.is_admin(user):
        raise RoutineError("Autonom sendende Routinen gibt nur ein Admin frei.")
    if r["kind"] == "plan":
        prm = dict(r["params"], approved_at=db.now(), after_id=last_outbox_id())   # Zähler "Stopp nach N" ab Freigabe
        first = plans.first_run(prm)
        if not first:
            raise RoutineError("Der Zeitplan hat keinen nächsten Termin (Tage oder Datum prüfen).")
        db.x("UPDATE routines SET params=? WHERE id=?", (json.dumps(prm), rid))
    elif r["kind"] == "skript":
        first = werkstatt.first_run(r["params"])
        if not first and r["params"]["wann"]["art"] != "ereignis":
            raise RoutineError("Der Zeitplan hat keinen nächsten Termin (Tage oder Datum prüfen).")
    else:
        first = db.now() if r["kind"] == "test_mail" else plan_next(r)     # Testmail: erste Mail beim nächsten Takt
    db.x("UPDATE routines SET status='active', approved_by=?, next_run=? WHERE id=?", (user["id"], first, rid))
    db.audit(user, "Routine freigegeben", "%s (%s, %s)" % (r["name"], r["mode_label"], r["schedule_label"]))
    return get_routine(rid)


def set_status(rid, status, user):
    r = get_routine(rid)
    if not r:
        raise RoutineError("Routine nicht gefunden.")
    if r["status"] == "proposed":
        raise RoutineError("Diese Routine ist noch nicht freigegeben.")
    if not auth.is_admin(user) and r["created_by"] != user["id"]:
        raise RoutineError("Nur eigene Routinen.")
    if status == "active" and r["kind"] == "test_mail":   # Fortsetzen startet den Test neu (Zähler ab jetzt)
        prm = dict(r["params"], after_id=last_outbox_id())
        db.x("UPDATE routines SET status=?, next_run=?, params=? WHERE id=?", (status, db.now(), json.dumps(prm), rid))
    else:
        db.x("UPDATE routines SET status=?, next_run=? WHERE id=?",
             (status, plan_next(r) if status == "active" else None, rid))
    db.audit(user, "Routine " + ("fortgesetzt" if status == "active" else "pausiert"), r["name"])


def delete_routine(rid, user):
    r = get_routine(rid)
    if not r:
        raise RoutineError("Routine nicht gefunden.")
    if not auth.is_admin(user) and r["created_by"] != user["id"]:
        raise RoutineError("Nur eigene Routinen.")
    db.x("UPDATE outbox SET status='discarded', error='Routine gelöscht' WHERE routine_id=? AND status='pending'", (rid,))
    db.x("UPDATE routines SET status='deleted', next_run=NULL WHERE id=?", (rid,))
    db.audit(user, "Routine gelöscht", r["name"])


# ---------------------------------------------------------------- Erkennung
def find_no_reply(routine, now=None, provider=None):
    """Feste Regeln: gesendet vor >= days Tagen (höchstens max_age_days), keine echte Antwort,
    keine spätere eigene Mail im Verlauf, nicht intern, nicht ausgeschlossen, noch nie erinnert."""
    p = providers.get() if provider is None else provider
    now = now or time.time()
    prm = routine["params"]
    mailbox = routine["mailbox"]
    own = domain(mailbox)
    internal = set(norm_list(db.setting("internal_domains"))) | ({own} if own not in FREEMAIL else set())
    blocked_contacts = {r["email"].lower() for r in db.q("SELECT email FROM contacts WHERE no_reminders=1")}
    sent = p.sent(mailbox, int(now - prm["max_age_days"] * 86400), int(now - prm["days"] * 86400))
    latest = {}
    for m in sent:
        if m["conversation_id"] and (m["conversation_id"] not in latest or m["at"] > latest[m["conversation_id"]]["at"]):
            latest[m["conversation_id"]] = m
    hits, skipped = [], []
    for m in sorted(latest.values(), key=lambda m: m["at"]):
        subj = m["subject"] or ""
        ext = [(n, e) for n, e in m["to"] if e and domain(e) not in internal]

        def skip(reason):
            skipped.append({"to": ", ".join(e for _, e in m["to"]), "subject": subj, "reason": reason})

        if not ext:
            skip("nur interne Empfänger")
            continue
        if prm["only_domains"] and not any(domain(e) in prm["only_domains"] for _, e in ext):
            skip("Domain nicht in der Auswahl")
            continue
        ext = [(n, e) for n, e in ext if domain(e) not in prm["exclude_domains"]
               and e not in prm["exclude_emails"] and e not in blocked_contacts]
        if not ext:
            skip("Empfänger ausgeschlossen")
            continue
        if prm["subject_contains"] and prm["subject_contains"].lower() not in subj.lower():
            skip("Betreff passt nicht zum Filter")
            continue
        if prm["subject_excludes"] and prm["subject_excludes"].lower() in subj.lower():
            skip("Betreff ausgeschlossen")
            continue
        if db.one("SELECT id FROM outbox WHERE conversation_id=? AND status IN (%s)"
                  % ",".join("?" * len(BLOCKING)), (m["conversation_id"],) + BLOCKING):
            skip("schon erinnert oder verworfen")
            continue
        later = [t for t in p.thread(mailbox, m["conversation_id"]) if t["at"] > m["at"] and t["id"] != m["id"]]
        if any(t["direction"] == "in" and not t["auto"] for t in later):
            skip("hat geantwortet")
            continue
        if any(t["direction"] == "out" for t in later):
            skip("später schon nachgefasst")
            continue
        hits.append({"message": m, "to": ext})
    return hits, skipped


# ---------------------------------------------------------------- Läufe
def sent_today(routine_id=None):
    sql = "SELECT COUNT(*) AS n FROM outbox WHERE status IN ('sent','draft','pending','approved') AND created>=?"
    args = [start_of_day()]
    if routine_id:
        sql += " AND routine_id=?"
        args.append(routine_id)
    return db.one(sql, args)["n"]


def sender_name(mailbox):
    u = db.one("SELECT name FROM users WHERE mailbox=? OR email=?", (mailbox, mailbox))
    return u["name"] if u else ""


def build_mail(routine, hit, template, settings, now=None):
    m = hit["message"]
    fields, contact = compose.fields_for(hit["to"], m["subject"], m["at"], sender_name(routine["mailbox"]), now)
    r = compose.render(template, fields, contact, many=len(hit["to"]) > 1,
                       sender_name=fields["absender"], settings=settings)
    r["to"] = hit["to"]
    return r


def preview(routine, provider=None):
    """Trockenlauf: zeigt Treffer und erste Mail, ohne etwas anzulegen."""
    if routine.get("kind") == "skript":
        owner = db.one("SELECT * FROM users WHERE id=?", (routine.get("created_by"),))
        res = werkstatt.preview(routine, owner, provider)
        return {"hits": [{"to": m["an"], "subject": m["betreff"], "sent_at": db.now()} for m in res["mails"]],
                "skipped": res["uebersprungen"] + ([{"to": "", "subject": "", "reason": res["fehler"]}] if res["fehler"] else []),
                "sample": None, "werkstatt": res}
    tpl = db.one("SELECT * FROM templates WHERE id=?", (routine.get("template_id"),))
    s = db.settings()
    if routine.get("kind") == "plan":
        return plans.preview(routine, provider)
    if routine.get("kind") == "test_mail":
        mail = build_test_mail(routine, tpl, s, 1)
        return {"hits": [{"to": mail["to"][0][1], "subject": mail["subject"], "sent_at": db.now()}],
                "skipped": [], "sample": mail}
    hits, skipped = find_no_reply(routine, provider=provider)
    sample = None
    items = []
    for h in hits:
        entry = {"to": ", ".join(e for _, e in h["to"]), "subject": h["message"]["subject"],
                 "sent_at": h["message"]["at"]}
        try:
            mail = build_mail(routine, h, tpl, s)
            sample = sample or mail
        except compose.TemplateError as e:
            entry["error"] = str(e)
        items.append(entry)
    return {"hits": items, "skipped": skipped, "sample": sample}


def run_routine(rid, started_by="Zeitplan", user=None, provider=None, now=None):
    r = db.one("SELECT status FROM routines WHERE id=?", (rid,))
    if r and r["status"] == "proposed":
        raise RoutineError("Diese Routine ist noch nicht freigegeben.")
    with _run_lock:
        if rid in _running:
            raise RoutineError("Die Routine läuft gerade schon.")
        _running.add(rid)
    try:
        return _run(rid, started_by, user, provider, now)
    finally:
        with _run_lock:
            _running.discard(rid)


def _run(rid, started_by, user, provider, now):
    routine = get_routine(rid)
    if not routine or routine["status"] == "deleted":
        raise RoutineError("Routine nicht gefunden.")
    s = db.settings()
    run_id = db.x("INSERT INTO runs(routine_id, started_by, started, status) VALUES(?,?,?,?)",
                  (rid, started_by, db.now(), "running"))
    log = []
    counts = {"found": 0, "skipped": 0, "queued": 0, "sent": 0}

    def finish(status, error=None):
        db.x("UPDATE runs SET finished=?, status=?, found=?, skipped=?, queued=?, sent=?, log=?, error=? WHERE id=?",
             (db.now(), status, counts["found"], counts["skipped"], counts["queued"], counts["sent"],
              json.dumps(log, ensure_ascii=False), error, run_id))
        db.x("UPDATE routines SET last_run=?, next_run=? WHERE id=?",
             (db.now(), plan_next(routine) if routine["status"] == "active" else None, rid))
        return db.one("SELECT * FROM runs WHERE id=?", (run_id,))

    if s["kill_switch"] == "1":
        log.append({"result": "gestoppt", "reason": "Not-Aus ist aktiv"})
        return finish("stopped", "Not-Aus ist aktiv")
    try:
        if routine["kind"] == "skript":
            if werkstatt.run(routine, run_id, s, provider, now or time.time(), log, counts):
                db.x("UPDATE routines SET status='paused', next_run=NULL WHERE id=?", (rid,))
                routine["status"] = "paused"
            return finish("done")
        tpl = db.one("SELECT * FROM templates WHERE id=?", (routine["template_id"],))
        if not tpl:
            raise RoutineError("Die Vorlage dieser Routine gibt es nicht mehr.")
        if routine["kind"] == "test_mail":
            _run_test(routine, run_id, tpl, s, provider, now, log, counts)
            return finish("done")
        if routine["kind"] == "plan":
            if plans.run(routine, run_id, s, provider, now or time.time(), log, counts):
                db.x("UPDATE routines SET status='paused', next_run=NULL WHERE id=?", (rid,))
                routine["status"] = "paused"
                db.audit(None, "Routine fertig", "%s: %s" % (routine["name"], (log[-1] if log else {}).get("reason", "")))
            return finish("done")
        hits, skipped = find_no_reply(routine, now=now, provider=provider)
        counts["found"] = len(hits)
        for sk in skipped:
            log.append(dict(sk, result="übersprungen"))
        counts["skipped"] = len(skipped)
        room = min(routine["daily_limit"] - sent_today(rid), int(s["global_daily_limit"] or 50) - sent_today())
        for h in hits:
            m = h["message"]
            entry = {"to": ", ".join(e for _, e in h["to"]), "subject": m["subject"]}
            if room <= 0:
                log.append(dict(entry, result="übersprungen", reason="Tageslimit erreicht"))
                counts["skipped"] += 1
                continue
            try:
                mail = build_mail(routine, h, tpl, s, now)
            except compose.TemplateError as e:
                log.append(dict(entry, result="Fehler", reason=str(e)))
                counts["skipped"] += 1
                continue
            oid = db.x("INSERT INTO outbox(run_id, routine_id, mailbox, conversation_id, message_id, to_json, to_label, "
                       "subject, plain, html, fixes, status, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (run_id, rid, routine["mailbox"], m["conversation_id"], m["id"], json.dumps(mail["to"]),
                        entry["to"], mail["subject"], mail["plain"], mail["html"],
                        json.dumps(mail["fixes"] + mail["warnings"], ensure_ascii=False), "pending", db.now()))
            room -= 1
            if routine["mode"] == "auto" and routine["approved_by"]:
                res = deliver(oid, None, action="send", provider=provider)
                ok = res["status"] == "sent"
                counts["sent"] += 1 if ok else 0
                log.append(dict(entry, result="gesendet" if ok else "Fehler", reason=res.get("error") or ""))
            elif routine["mode"] == "draft":
                res = deliver(oid, None, action="draft", provider=provider)
                ok = res["status"] == "draft"
                counts["queued"] += 1 if ok else 0
                log.append(dict(entry, result="Entwurf im Postfach" if ok else "Fehler", reason=res.get("error") or ""))
            else:
                counts["queued"] += 1
                log.append(dict(entry, result="zur Freigabe"))
        return finish("done")
    except (RoutineError, providers.ProviderError) as e:
        log.append({"result": "Fehler", "reason": str(e)})
        return finish("error", str(e))
    except Exception as e:   # Lauf darf nie hängen bleiben
        log.append({"result": "Fehler", "reason": "Interner Fehler: %s" % e})
        return finish("error", "Interner Fehler: %s" % e)


# ---------------------------------------------------------------- Testmail
def last_outbox_id():
    return db.one("SELECT COALESCE(MAX(id), 0) AS n FROM outbox")["n"]


def test_sent(routine):
    """Testmails seit dem letzten Speichern oder Fortsetzen."""
    return db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=? AND status='sent' AND id>?",
                  (routine["id"], routine["params"].get("after_id", 0)))["n"]


def build_test_mail(routine, tpl, settings, n, now=None):
    now = now or time.time()
    to = (settings.get("test_address") or "").strip()
    if not to:
        raise RoutineError("Keine Testadresse eingetragen (Einstellungen).")
    fields, contact = compose.fields_for([("Test", to)], "Testlauf", now, sender_name(routine["mailbox"]), now)
    mail = compose.render(tpl, fields, contact, sender_name=fields["absender"], settings=settings)
    mail["subject"] = "[TEST %d/%d] %s" % (n, routine["params"]["max_mails"], mail["subject"])
    mail["to"] = [("Test", to)]
    return mail


def _run_test(routine, run_id, tpl, s, provider, now, log, counts):
    """Eine Testmail an die Testadresse. Nach max_mails pausiert die Routine von selbst."""
    p = providers.get() if provider is None else provider
    most = routine["params"]["max_mails"]
    done = test_sent(routine)

    def stop(reason):
        db.x("UPDATE routines SET status='paused', next_run=NULL WHERE id=?", (routine["id"],))
        routine["status"] = "paused"
        log.append({"result": "beendet", "reason": reason})
        db.audit(None, "Test-Routine beendet", "%s: %s" % (routine["name"], reason))

    if done >= most:
        return stop("%d von %d Testmails sind raus" % (done, most))
    if min(routine["daily_limit"] - sent_today(routine["id"]), int(s["global_daily_limit"] or 50) - sent_today()) <= 0:
        counts["skipped"] += 1
        log.append({"result": "übersprungen", "reason": "Tageslimit erreicht"})
        return None
    mail = build_test_mail(routine, tpl, s, done + 1, now)
    to = mail["to"][0][1]
    counts["found"] = 1
    oid = db.x("INSERT INTO outbox(run_id, routine_id, mailbox, conversation_id, message_id, to_json, to_label, "
               "subject, plain, html, fixes, status, created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (run_id, routine["id"], routine["mailbox"], "test-%d-%d" % (routine["id"], run_id), "",
                json.dumps(mail["to"]), to, mail["subject"], mail["plain"], mail["html"],
                json.dumps(mail["fixes"] + mail["warnings"], ensure_ascii=False), "approved", db.now()))
    try:
        p.send_new(routine["mailbox"], mail, sender_name(routine["mailbox"]))
    except providers.ProviderError as e:
        db.x("UPDATE outbox SET status='error', error=? WHERE id=?", (str(e), oid))
        log.append({"to": to, "subject": mail["subject"], "result": "Fehler", "reason": str(e)})
        return None
    db.x("UPDATE outbox SET status='sent', sent_at=?, decided_at=?, error=? WHERE id=?",
         (db.now(), db.now(), "Testmail %d von %d" % (done + 1, most), oid))
    db.audit(None, "Testmail verschickt", "%s – %s" % (to, mail["subject"]))
    counts["sent"] = 1
    log.append({"to": to, "subject": mail["subject"], "result": "gesendet", "reason": "Testmail %d von %d" % (done + 1, most)})
    if done + 1 >= most:
        stop("alle %d Testmails sind raus" % most)
    return oid


# ---------------------------------------------------------------- Freigabe und Versand
def outbox_item(oid):
    o = db.one("SELECT * FROM outbox WHERE id=?", (oid,))
    if o:
        o["to"] = json.loads(o.pop("to_json") or "[]")
        o["fixes"] = json.loads(o["fixes"] or "[]")
    return o


def may_decide(o, user):
    if user is None or auth.is_admin(user):
        return True
    if o.get("routine_id") is None:            # Antwort aus dem Posteingang: gehört dem, der sie angelegt hat
        return bool(o.get("owner_id")) and o.get("owner_id") == user["id"] and user["role"] in ("staff", "admin", "dev")
    if user["role"] != "staff":
        return False
    r = db.one("SELECT created_by FROM routines WHERE id=?", (o["routine_id"],))
    return bool(r and r["created_by"] == user["id"])


def deliver(oid, user, action="send", provider=None):
    """action: send | draft. user None = Routine im autonomen Modus."""
    p = providers.get() if provider is None else provider
    o = outbox_item(oid)
    if not o:
        raise RoutineError("Eintrag nicht gefunden.")
    if o["status"] not in OPEN:
        raise RoutineError("Dieser Eintrag ist schon erledigt (%s)." % o["status"])
    if not may_decide(o, user):
        raise RoutineError("Keine Berechtigung für diesen Eintrag.")
    s = db.settings()
    if s["kill_switch"] == "1":
        raise RoutineError("Not-Aus ist aktiv. Es wird nichts verschickt.")
    if action == "send" and s["test_mode"] == "1" and not (s["test_address"] or "").strip():
        raise RoutineError("Testmodus ist an, aber keine Testadresse eingetragen (Einstellungen).")
    mail = {"to": o["to"], "subject": o["subject"], "html": o["html"], "plain": o["plain"]}
    who = user or {"name": "Routine (autonom)"}
    name = sender_name(o["mailbox"])
    try:
        if action == "draft":
            if o["message_id"]:
                p.draft_reply(o["mailbox"], o["message_id"], mail, name)
            else:
                p.draft_new(o["mailbox"], mail, name)
            status, note = "draft", "Entwurf im Postfach abgelegt"
        elif s["test_mode"] == "1":
            test = (s["test_address"] or "").strip()
            if not test:
                raise RoutineError("Testmodus ist an, aber keine Testadresse eingetragen (Einstellungen).")
            tmail = dict(mail, to=[("Test", test)], subject="[TEST an %s] %s" % (o["to_label"], mail["subject"]))
            p.send_new(o["mailbox"], tmail, name)
            status, note = "sent", "Testmodus: an %s statt an %s" % (test, o["to_label"])
        elif o["message_id"]:
            p.send_reply(o["mailbox"], o["message_id"], mail, name)
            status, note = "sent", "gesendet an %s" % o["to_label"]
        else:
            p.send_new(o["mailbox"], mail, name)
            status, note = "sent", "gesendet an %s" % o["to_label"]
        db.x("UPDATE outbox SET status=?, decided_by=?, decided_at=?, sent_at=?, error=? WHERE id=?",
             (status, (user or {}).get("id"), db.now(), db.now() if status == "sent" else None, note, oid))
        db.audit(who, "Mail " + ("als Entwurf abgelegt" if status == "draft" else "verschickt"),
                 "%s – %s (%s)" % (o["to_label"], o["subject"], note))
    except (providers.ProviderError, RoutineError) as e:
        db.x("UPDATE outbox SET status='error', error=? WHERE id=?", (str(e), oid))
        db.audit(who, "Versand fehlgeschlagen", "%s – %s" % (o["to_label"], e))
    return outbox_item(oid)


def discard(oid, user):
    o = outbox_item(oid)
    if not o or o["status"] not in OPEN + ("claude",):   # auch Mails, deren Text Claude noch schreiben soll
        raise RoutineError("Eintrag nicht gefunden oder schon erledigt.")
    if not may_decide(o, user):
        raise RoutineError("Keine Berechtigung für diesen Eintrag.")
    db.x("UPDATE outbox SET status='discarded', decided_by=?, decided_at=? WHERE id=?", (user["id"], db.now(), oid))
    db.audit(user, "Erinnerung verworfen", "%s – %s" % (o["to_label"], o["subject"]))
    return outbox_item(oid)


def retry(oid, user):
    o = outbox_item(oid)
    if not o or o["status"] != "error":
        raise RoutineError("Nur fehlgeschlagene Einträge lassen sich erneut versuchen.")
    db.x("UPDATE outbox SET status='pending', error=NULL WHERE id=?", (oid,))
    return deliver(oid, user)


# ---------------------------------------------------------------- Backup und Tageszusammenfassung
def today(now):
    return datetime.fromtimestamp(now).strftime("%Y-%m-%d")


def daily_backup(now):
    """Einmal pro Tag ab 02:00 Uhr (bzw. beim ersten Start des Tages danach)."""
    if datetime.fromtimestamp(now).hour < 2 or db.setting("last_backup") == today(now):
        return None
    path = db.backup()
    db.set_setting("last_backup", today(now))
    return path


def digest_due(now):
    s = db.settings()
    if not s["digest_to"].strip() or s["last_digest"] == today(now):
        return False
    try:
        hh, mm = [int(x) for x in (s["digest_time"] or "07:30").split(":")]
    except ValueError:
        hh, mm = 7, 30
    t = datetime.fromtimestamp(now)
    return (t.hour, t.minute) >= (hh, mm)


def digest_mail(now):
    s = db.settings()
    since = now - 86400
    pending = db.q("SELECT o.to_label, o.subject, r.name AS routine FROM outbox o LEFT JOIN routines r ON r.id=o.routine_id "
                   "WHERE o.status='pending' ORDER BY o.id LIMIT 30")
    n_pending = db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='pending'")["n"]
    sent = db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='sent' AND sent_at>=?", (since,))["n"]
    errors = db.q("SELECT to_label, error FROM outbox WHERE status='error' AND created>=?", (since,))
    run_err = db.q("SELECT runs.error, routines.name FROM runs LEFT JOIN routines ON routines.id=runs.routine_id "
                   "WHERE runs.status='error' AND runs.started>=?", (since,))
    upcoming = db.q("SELECT name, next_run FROM routines WHERE status='active' AND next_run IS NOT NULL AND next_run<? "
                    "ORDER BY next_run", (now + 86400,))
    body = ["hier ist der Stand des Mailassistenten vom %s." % compose.ddmmyyyy(now), "",
            "Gesendet in den letzten 24 Stunden: %d" % sent,
            "Warten auf Freigabe: %d" % n_pending]
    if s["kill_switch"] == "1":
        body.append("ACHTUNG: Der Not-Aus ist aktiv. Es wird nichts verschickt.")
    if pending:
        body += ["", "Offene Freigaben:"] + ["- %s: %s (%s)" % (p["to_label"], p["subject"], p["routine"] or "") for p in pending]
        if n_pending > len(pending):
            body.append("- … und %d weitere" % (n_pending - len(pending)))
    if errors or run_err:
        body += ["", "Fehler:"] + ["- %s: %s" % (e["to_label"], e["error"]) for e in errors] \
                + ["- Routine %s: %s" % (e["name"], e["error"]) for e in run_err]
    if upcoming:
        body += ["", "Geplant für die nächsten 24 Stunden:"] + [
            "- %s um %s Uhr" % (u["name"], datetime.fromtimestamp(u["next_run"]).strftime("%H:%M")) for u in upcoming]
    tpl = {"subject": "Mailassistant: %d offen, %d gesendet" % (n_pending, sent),
           "salutation": "Guten Tag,", "body": "\n".join(body).replace("{{", "{ {"), "closing": "Viele Grüße"}
    r = compose.render(tpl, {}, sender_name="%s Mailassistant" % (s["company"] or "Unitpool"),
                       settings=dict(s, signature=""))
    r["to"] = [("", a.strip()) for a in s["digest_to"].replace(";", ",").split(",") if a.strip()]
    return r


def daily_digest(now, provider=None):
    if not digest_due(now) or db.setting("kill_switch") == "1":
        return None
    p = providers.get() if provider is None else provider
    mailbox = db.setting("digest_mailbox").strip()
    if not mailbox:
        admin = db.one("SELECT mailbox, email FROM users WHERE role IN ('admin','dev') AND active=1 ORDER BY id LIMIT 1")
        mailbox = (admin or {}).get("mailbox") or (admin or {}).get("email") or ""
    if not mailbox:
        return None
    mail = digest_mail(now)
    db.set_setting("last_digest", today(now))     # vorher setzen: bei Fehler nicht jede Minute neu versuchen
    p.send_new(mailbox, mail, "")
    db.audit(None, "Tageszusammenfassung verschickt", ", ".join(e for _, e in mail["to"]))
    return mail


# ---------------------------------------------------------------- Zeitplan
class Scheduler(threading.Thread):
    daemon = True

    def __init__(self):
        super().__init__(name="unitpool-scheduler")
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.wait(config.SCHEDULER_SECONDS):
            self.tick()

    def tick(self, now=None):
        now = now or db.now()
        from . import calendar_, sorting   # Erinnerungen und Sortierung laufen auch bei Not-Aus (der stoppt nur Mails)
        from . import postfach
        for job in (daily_backup, daily_digest, calendar_.due_reminders, sorting.tick, postfach.due_followups, postfach.morning):
            try:
                job(now)
            except Exception as e:   # Nebenaufgaben dürfen den Zeitplan nie anhalten
                db.audit(None, "Hintergrundaufgabe fehlgeschlagen", "%s: %s" % (job.__name__, e))
        if db.setting("kill_switch") == "1":
            return []
        due = db.q("SELECT id FROM routines WHERE status='active' AND next_run IS NOT NULL AND next_run<=?", (now,))
        done = []
        for r in due:
            try:
                done.append(run_routine(r["id"], "Zeitplan"))
            except RoutineError:
                pass
        return done
