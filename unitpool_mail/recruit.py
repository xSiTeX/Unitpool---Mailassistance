"""Recruiting-Datenbank der Unitpool-Umgebung (ähnlich Starhunter): Kandidaten, Kunden, Ansprechpartner, Aufträge,
Pipeline, Aktivitäten, Dokumente, Datenschutz.

Rechte: Leser sehen alles, Mitarbeiter legen an und ändern, löschen dürfen nur Admins und Entwickler.
Alle Inhalte (Lebensläufe, Notizen) sind fremder Inhalt und werden in der Oberfläche nur als Text gezeigt."""
import json
import mimetypes
import os
import re
import secrets
import time

from . import auth, db

SCHEMA = """
CREATE TABLE IF NOT EXISTS rc_companies(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, industry TEXT, city TEXT, website TEXT, phone TEXT, status TEXT NOT NULL DEFAULT 'kunde',
  notes TEXT, owner_id INTEGER, created INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS rc_contacts(
  id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL, name TEXT NOT NULL, position TEXT, email TEXT, phone TEXT, notes TEXT,
  created INTEGER);
CREATE TABLE IF NOT EXISTS rc_candidates(
  id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT NOT NULL, email TEXT, phone TEXT, city TEXT, position TEXT,
  employer TEXT, skills TEXT, salary INTEGER, notice TEXT, available TEXT, source TEXT, status TEXT NOT NULL DEFAULT 'aktiv',
  consent_until TEXT, linkedin TEXT, notes TEXT, owner_id INTEGER, created INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS rc_jobs(
  id INTEGER PRIMARY KEY, company_id INTEGER, contact_id INTEGER, title TEXT NOT NULL, city TEXT, skills TEXT,
  salary_min INTEGER, salary_max INTEGER, fee_percent REAL, status TEXT NOT NULL DEFAULT 'offen', description TEXT,
  start_date TEXT, owner_id INTEGER, created INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS rc_pipeline(
  id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL, candidate_id INTEGER NOT NULL, stage TEXT NOT NULL, rating INTEGER,
  note TEXT, updated INTEGER, created INTEGER, UNIQUE(job_id, candidate_id));
CREATE TABLE IF NOT EXISTS rc_activities(
  id INTEGER PRIMARY KEY, entity TEXT NOT NULL, entity_id INTEGER NOT NULL, kind TEXT NOT NULL, text TEXT, user_id INTEGER,
  user_name TEXT, created INTEGER);
CREATE INDEX IF NOT EXISTS rc_act_entity ON rc_activities(entity, entity_id, id);
CREATE TABLE IF NOT EXISTS rc_files(
  id INTEGER PRIMARY KEY, entity TEXT NOT NULL, entity_id INTEGER NOT NULL, name TEXT NOT NULL, size INTEGER, ctype TEXT,
  stored TEXT UNIQUE NOT NULL, user_id INTEGER, created INTEGER);
"""

STAGES = [("identifiziert", "Identifiziert"), ("angesprochen", "Angesprochen"), ("interessiert", "Interessiert"),
          ("vorgestellt", "Beim Kunden vorgestellt"), ("interview", "Interview"), ("angebot", "Angebot"),
          ("platziert", "Platziert"), ("abgesagt", "Abgesagt")]
STAGE_LABEL = dict(STAGES)
CANDIDATE_STATUS = {"aktiv": "Aktiv", "passiv": "Passiv (offen für Angebote)", "platziert": "Platziert", "gesperrt": "Nicht kontaktieren", "archiv": "Archiviert"}
JOB_STATUS = {"offen": "Offen", "pausiert": "Pausiert", "besetzt": "Besetzt", "abgesagt": "Abgesagt"}
COMPANY_STATUS = {"interessent": "Interessent", "kunde": "Kunde", "inaktiv": "Inaktiv"}
ACTIVITY_KINDS = {"notiz": "Notiz", "anruf": "Anruf", "mail": "Mail", "treffen": "Treffen", "status": "Status"}
SOURCES = ["LinkedIn", "XING", "Empfehlung", "Jobbörse", "Initiativbewerbung", "Netzwerk", "Datenbank", "Sonstiges"]
ENTITIES = {"kandidat": "rc_candidates", "kunde": "rc_companies", "auftrag": "rc_jobs", "kontakt": "rc_contacts"}
MAX_FILE = 25 * 1024 * 1024


class RecruitError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def init():
    c = db.connect()
    try:
        c.executescript(SCHEMA)
    finally:
        c.close()


# ---------------------------------------------------------------- Hilfen
def _can_write(user):
    if not auth.has(user, "datenbank.bearbeiten"):
        raise RecruitError("Dein Zugang darf in der Datenbank nichts ändern.", 403)


def _can_delete(user):
    if not auth.has(user, "datenbank.loeschen"):
        raise RecruitError("Dein Zugang darf in der Datenbank nichts löschen.", 403)


def _s(data, key, maxlen=500):
    v = data.get(key)
    return ("" if v is None else str(v)).strip()[:maxlen]


def _int(data, key):
    v = data.get(key)
    if v in (None, ""):
        return None
    try:
        return int(float(str(v).replace(".", "").replace(",", ".").replace("€", "").strip()))
    except ValueError:
        raise RecruitError("%s muss eine Zahl sein." % key)


def _date(data, key):
    v = _s(data, key, 10)
    if v and not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
        raise RecruitError("Datum im Format JJJJ-MM-TT angeben.")
    return v or None


def skills_list(text):
    return [s.strip() for s in re.split(r"[,;\n]", text or "") if s.strip()]


def _norm_skills(text):
    seen, out = set(), []
    for s in skills_list(text):
        if s.lower() not in seen:
            seen.add(s.lower())
            out.append(s[:40])
    return ", ".join(out[:40])


def log(entity, eid, kind, text, user):
    db.x("INSERT INTO rc_activities(entity, entity_id, kind, text, user_id, user_name, created) VALUES(?,?,?,?,?,?,?)",
         (entity, eid, kind, (text or "")[:4000], user["id"] if user else None, user["name"] if user else "System", db.now()))


def activities(entity, eid, limit=100):
    return db.q("SELECT * FROM rc_activities WHERE entity=? AND entity_id=? ORDER BY id DESC LIMIT ?", (entity, eid, limit))


def add_note(user, entity, eid, kind, text):
    _can_write(user)
    if entity not in ENTITIES:
        raise RecruitError("Unbekannter Bereich.")
    if not db.one("SELECT id FROM %s WHERE id=?" % ENTITIES[entity], (eid,)):
        raise RecruitError("Eintrag nicht gefunden.", 404)
    if kind not in ACTIVITY_KINDS or kind == "status":
        kind = "notiz"
    if not (text or "").strip():
        raise RecruitError("Die Notiz ist leer.")
    log(entity, eid, kind, text.strip(), user)
    if entity == "kandidat":
        db.x("UPDATE rc_candidates SET updated=? WHERE id=?", (db.now(), eid))


def name(c):
    return ("%s %s" % (c.get("first_name") or "", c.get("last_name") or "")).strip()


# ---------------------------------------------------------------- Kandidaten
CAND_FIELDS = ("first_name", "last_name", "email", "phone", "city", "position", "employer", "skills", "salary", "notice",
               "available", "source", "status", "consent_until", "linkedin", "notes", "owner_id")


def _cand_data(d):
    out = {"first_name": _s(d, "first_name", 80), "last_name": _s(d, "last_name", 80), "email": _s(d, "email", 160).lower(),
           "phone": _s(d, "phone", 60), "city": _s(d, "city", 80), "position": _s(d, "position", 120), "employer": _s(d, "employer", 120),
           "skills": _norm_skills(_s(d, "skills", 2000)), "salary": _int(d, "salary"), "notice": _s(d, "notice", 60),
           "available": _date(d, "available"), "source": _s(d, "source", 60), "status": _s(d, "status", 20) or "aktiv",
           "consent_until": _date(d, "consent_until"), "linkedin": _s(d, "linkedin", 300), "notes": _s(d, "notes", 8000),
           "owner_id": _int(d, "owner_id")}
    if not out["last_name"]:
        raise RecruitError("Bitte mindestens den Nachnamen angeben.")
    if out["status"] not in CANDIDATE_STATUS:
        raise RecruitError("Unbekannter Status.")
    if out["email"] and "@" not in out["email"]:
        raise RecruitError("Die E-Mail-Adresse ist ungültig.")
    if out["linkedin"] and not re.match(r"^https?://", out["linkedin"]):
        out["linkedin"] = "https://" + out["linkedin"]
    return out


def duplicates(data, exclude=None):
    """Mögliche Dubletten: gleiche Mail, gleiche Telefonnummer oder gleicher Vor- und Nachname."""
    conds, args = [], []
    if data.get("email"):
        conds.append("lower(email)=?")
        args.append(data["email"].lower())
    digits = re.sub(r"\D", "", data.get("phone") or "")
    if len(digits) >= 6:
        conds.append("replace(replace(replace(replace(phone,' ',''),'-',''),'/',''),'+','') LIKE ?")
        args.append("%" + digits[-8:])
    if data.get("last_name") and data.get("first_name"):
        conds.append("(lower(first_name)=? AND lower(last_name)=?)")
        args += [data["first_name"].lower(), data["last_name"].lower()]
    if not conds:
        return []
    rows = db.q("SELECT id, first_name, last_name, email, city FROM rc_candidates WHERE (%s) AND id<>?" % " OR ".join(conds), args + [exclude or 0])
    return rows


def save_candidate(user, data, cid=None, force=False):
    _can_write(user)
    d = _cand_data(data)
    if d["owner_id"] is None:
        d["owner_id"] = user["id"]
    dups = duplicates(d, cid)
    if dups and not force:
        raise RecruitError("Möglicherweise schon vorhanden: " + ", ".join("%s (#%d)" % (name(x), x["id"]) for x in dups[:3]) + ".", 409)
    now = db.now()
    if cid:
        old = get_candidate(cid)
        db.x("UPDATE rc_candidates SET %s, updated=? WHERE id=?" % ", ".join("%s=?" % k for k in CAND_FIELDS),
             [d[k] for k in CAND_FIELDS] + [now, cid])
        if old["status"] != d["status"]:
            log("kandidat", cid, "status", "Status: %s → %s" % (CANDIDATE_STATUS[old["status"]], CANDIDATE_STATUS[d["status"]]), user)
    else:
        cid = db.x("INSERT INTO rc_candidates(%s, created, updated) VALUES(%s)" % (", ".join(CAND_FIELDS), ",".join("?" * (len(CAND_FIELDS) + 2))),
                   [d[k] for k in CAND_FIELDS] + [now, now])
        log("kandidat", cid, "status", "Angelegt von %s%s" % (user["name"], " (Quelle: %s)" % d["source"] if d["source"] else ""), user)
        db.audit(user, "Kandidat angelegt", name(d))
    return get_candidate(cid)


def get_candidate(cid):
    c = db.one("SELECT c.*, u.name AS owner FROM rc_candidates c LEFT JOIN users u ON u.id=c.owner_id WHERE c.id=?", (cid,))
    if not c:
        raise RecruitError("Kandidat nicht gefunden.", 404)
    c["name"] = name(c)
    return c


def candidate_detail(cid):
    c = get_candidate(cid)
    c["pipeline"] = db.q("""SELECT p.*, j.title AS job_title, j.status AS job_status, co.name AS company FROM rc_pipeline p
                            JOIN rc_jobs j ON j.id=p.job_id LEFT JOIN rc_companies co ON co.id=j.company_id
                            WHERE p.candidate_id=? ORDER BY p.updated DESC""", (cid,))
    c["activities"] = activities("kandidat", cid)
    c["files"] = files("kandidat", cid)
    return c


def search_candidates(q="", status="", skill="", city="", owner=None, limit=200, sort="updated"):
    sql, args = "SELECT c.*, u.name AS owner FROM rc_candidates c LEFT JOIN users u ON u.id=c.owner_id WHERE 1=1", []
    for word in (q or "").split()[:6]:
        w = "%" + word.lower() + "%"
        sql += (" AND (lower(c.first_name||' '||c.last_name) LIKE ? OR lower(c.position) LIKE ? OR lower(c.skills) LIKE ? "
                "OR lower(c.city) LIKE ? OR lower(c.employer) LIKE ? OR lower(c.email) LIKE ? OR lower(c.notes) LIKE ?)")
        args += [w] * 7
    if status:
        sql += " AND c.status=?"
        args.append(status)
    elif not q:
        sql += " AND c.status<>'archiv'"
    if skill:
        sql += " AND lower(c.skills) LIKE ?"
        args.append("%" + skill.lower() + "%")
    if city:
        sql += " AND lower(c.city) LIKE ?"
        args.append("%" + city.lower() + "%")
    if owner:
        sql += " AND c.owner_id=?"
        args.append(int(owner))
    order = {"updated": "c.updated DESC", "name": "c.last_name, c.first_name", "created": "c.created DESC"}.get(sort, "c.updated DESC")
    rows = db.q(sql + " ORDER BY " + order + " LIMIT ?", args + [limit])
    for r in rows:
        r["name"] = name(r)
    return rows


def delete_candidate(user, cid):
    """Datenschutz: entfernt den Kandidaten mit Pipeline, Notizen und Dateien endgültig."""
    _can_delete(user)
    c = get_candidate(cid)
    for f in db.q("SELECT stored FROM rc_files WHERE entity='kandidat' AND entity_id=?", (cid,)):
        try:
            os.remove(os.path.join(files_dir(), f["stored"]))
        except OSError:
            pass
    db.x("DELETE FROM rc_files WHERE entity='kandidat' AND entity_id=?", (cid,))
    db.x("DELETE FROM rc_activities WHERE entity='kandidat' AND entity_id=?", (cid,))
    db.x("DELETE FROM rc_pipeline WHERE candidate_id=?", (cid,))
    db.x("DELETE FROM rc_candidates WHERE id=?", (cid,))
    db.audit(user, "Kandidat gelöscht (Datenschutz)", "#%d" % cid)   # bewusst ohne Namen im Protokoll
    return c["name"]


def export_candidate(cid):
    """Auskunft nach DSGVO: alle gespeicherten Daten eines Kandidaten als JSON."""
    c = candidate_detail(cid)
    c.pop("owner_id", None)
    return json.dumps(c, ensure_ascii=False, indent=2, default=str)


# ---------------------------------------------------------------- Kunden und Ansprechpartner
def save_company(user, data, cid=None):
    _can_write(user)
    d = {"name": _s(data, "name", 160), "industry": _s(data, "industry", 80), "city": _s(data, "city", 80),
         "website": _s(data, "website", 200), "phone": _s(data, "phone", 60), "status": _s(data, "status", 20) or "kunde",
         "notes": _s(data, "notes", 8000), "owner_id": _int(data, "owner_id") or user["id"]}
    if not d["name"]:
        raise RecruitError("Bitte den Firmennamen angeben.")
    if d["status"] not in COMPANY_STATUS:
        raise RecruitError("Unbekannter Status.")
    if d["website"] and not re.match(r"^https?://", d["website"]):
        d["website"] = "https://" + d["website"]
    same = db.one("SELECT id FROM rc_companies WHERE lower(name)=? AND id<>?", (d["name"].lower(), cid or 0))
    if same:
        raise RecruitError("Den Kunden „%s“ gibt es schon (#%d)." % (d["name"], same["id"]), 409)
    keys = list(d)
    if cid:
        get_company(cid)
        db.x("UPDATE rc_companies SET %s, updated=? WHERE id=?" % ", ".join("%s=?" % k for k in keys), [d[k] for k in keys] + [db.now(), cid])
    else:
        cid = db.x("INSERT INTO rc_companies(%s, created, updated) VALUES(%s)" % (", ".join(keys), ",".join("?" * (len(keys) + 2))),
                   [d[k] for k in keys] + [db.now(), db.now()])
        log("kunde", cid, "status", "Angelegt von %s" % user["name"], user)
    return get_company(cid)


def get_company(cid):
    c = db.one("SELECT c.*, u.name AS owner FROM rc_companies c LEFT JOIN users u ON u.id=c.owner_id WHERE c.id=?", (cid,))
    if not c:
        raise RecruitError("Kunde nicht gefunden.", 404)
    return c


def company_detail(cid):
    c = get_company(cid)
    c["contacts"] = db.q("SELECT * FROM rc_contacts WHERE company_id=? ORDER BY name", (cid,))
    c["jobs"] = jobs(company=cid, status="alle")
    c["activities"] = activities("kunde", cid)
    return c


def companies(q="", status=""):
    sql, args = """SELECT c.*, u.name AS owner,
                   (SELECT COUNT(*) FROM rc_jobs j WHERE j.company_id=c.id AND j.status='offen') AS open_jobs,
                   (SELECT COUNT(*) FROM rc_contacts k WHERE k.company_id=c.id) AS contacts
                   FROM rc_companies c LEFT JOIN users u ON u.id=c.owner_id WHERE 1=1""", []
    if q:
        sql += " AND (lower(c.name) LIKE ? OR lower(c.city) LIKE ? OR lower(c.industry) LIKE ?)"
        args += ["%" + q.lower() + "%"] * 3
    if status:
        sql += " AND c.status=?"
        args.append(status)
    return db.q(sql + " ORDER BY c.name LIMIT 500", args)


def save_contact(user, data, kid=None):
    _can_write(user)
    company = _int(data, "company_id")
    if not company or not db.one("SELECT id FROM rc_companies WHERE id=?", (company,)):
        raise RecruitError("Kunde fehlt.")
    d = {"company_id": company, "name": _s(data, "name", 120), "position": _s(data, "position", 120),
         "email": _s(data, "email", 160).lower(), "phone": _s(data, "phone", 60), "notes": _s(data, "notes", 4000)}
    if not d["name"]:
        raise RecruitError("Bitte den Namen angeben.")
    keys = list(d)
    if kid:
        db.x("UPDATE rc_contacts SET %s WHERE id=?" % ", ".join("%s=?" % k for k in keys), [d[k] for k in keys] + [kid])
    else:
        kid = db.x("INSERT INTO rc_contacts(%s, created) VALUES(%s)" % (", ".join(keys), ",".join("?" * (len(keys) + 1))),
                   [d[k] for k in keys] + [db.now()])
        log("kunde", company, "notiz", "Ansprechpartner angelegt: %s%s" % (d["name"], ", " + d["position"] if d["position"] else ""), user)
    return db.one("SELECT * FROM rc_contacts WHERE id=?", (kid,))


def delete_contact(user, kid):
    _can_write(user)
    db.x("UPDATE rc_jobs SET contact_id=NULL WHERE contact_id=?", (kid,))
    db.x("DELETE FROM rc_contacts WHERE id=?", (kid,))


# ---------------------------------------------------------------- Aufträge und Pipeline
def save_job(user, data, jid=None):
    _can_write(user)
    d = {"company_id": _int(data, "company_id"), "contact_id": _int(data, "contact_id"), "title": _s(data, "title", 160),
         "city": _s(data, "city", 80), "skills": _norm_skills(_s(data, "skills", 2000)), "salary_min": _int(data, "salary_min"),
         "salary_max": _int(data, "salary_max"), "fee_percent": None, "status": _s(data, "status", 20) or "offen",
         "description": _s(data, "description", 12000), "start_date": _date(data, "start_date"), "owner_id": _int(data, "owner_id") or user["id"]}
    fee = _s(data, "fee_percent", 10).replace(",", ".").replace("%", "")
    if fee:
        try:
            d["fee_percent"] = float(fee)
        except ValueError:
            raise RecruitError("Honorar in Prozent als Zahl angeben, z. B. 25.")
    if not d["title"]:
        raise RecruitError("Bitte die Position angeben.")
    if not d["company_id"] or not db.one("SELECT id FROM rc_companies WHERE id=?", (d["company_id"],)):
        raise RecruitError("Bitte einen Kunden wählen.")
    if d["contact_id"] and not db.one("SELECT id FROM rc_contacts WHERE id=? AND company_id=?", (d["contact_id"], d["company_id"])):
        d["contact_id"] = None
    if d["status"] not in JOB_STATUS:
        raise RecruitError("Unbekannter Status.")
    keys = list(d)
    if jid:
        old = get_job(jid)
        db.x("UPDATE rc_jobs SET %s, updated=? WHERE id=?" % ", ".join("%s=?" % k for k in keys), [d[k] for k in keys] + [db.now(), jid])
        if old["status"] != d["status"]:
            log("auftrag", jid, "status", "Status: %s → %s" % (JOB_STATUS[old["status"]], JOB_STATUS[d["status"]]), user)
    else:
        jid = db.x("INSERT INTO rc_jobs(%s, created, updated) VALUES(%s)" % (", ".join(keys), ",".join("?" * (len(keys) + 2))),
                   [d[k] for k in keys] + [db.now(), db.now()])
        log("auftrag", jid, "status", "Auftrag angelegt von %s" % user["name"], user)
        log("kunde", d["company_id"], "notiz", "Neuer Auftrag: %s" % d["title"], user)
    return get_job(jid)


def get_job(jid):
    j = db.one("""SELECT j.*, c.name AS company, k.name AS contact, k.email AS contact_email, k.phone AS contact_phone, u.name AS owner
                  FROM rc_jobs j LEFT JOIN rc_companies c ON c.id=j.company_id LEFT JOIN rc_contacts k ON k.id=j.contact_id
                  LEFT JOIN users u ON u.id=j.owner_id WHERE j.id=?""", (jid,))
    if not j:
        raise RecruitError("Auftrag nicht gefunden.", 404)
    return j


def job_detail(jid):
    j = get_job(jid)
    j["pipeline"] = pipeline(jid)
    j["activities"] = activities("auftrag", jid)
    j["matches"] = matches(jid)
    j["contacts"] = db.q("SELECT id, name FROM rc_contacts WHERE company_id=? ORDER BY name", (j["company_id"],))
    return j


def jobs(q="", status="offen", company=None):
    sql = """SELECT j.*, c.name AS company, u.name AS owner,
             (SELECT COUNT(*) FROM rc_pipeline p WHERE p.job_id=j.id AND p.stage NOT IN ('abgesagt')) AS in_pipeline,
             (SELECT COUNT(*) FROM rc_pipeline p WHERE p.job_id=j.id AND p.stage IN ('vorgestellt','interview','angebot')) AS hot
             FROM rc_jobs j LEFT JOIN rc_companies c ON c.id=j.company_id LEFT JOIN users u ON u.id=j.owner_id WHERE 1=1"""
    args = []
    if status and status != "alle":
        sql += " AND j.status=?"
        args.append(status)
    if company:
        sql += " AND j.company_id=?"
        args.append(int(company))
    if q:
        sql += " AND (lower(j.title) LIKE ? OR lower(c.name) LIKE ? OR lower(j.skills) LIKE ? OR lower(j.city) LIKE ?)"
        args += ["%" + q.lower() + "%"] * 4
    return db.q(sql + " ORDER BY j.status='offen' DESC, j.updated DESC LIMIT 500", args)


def pipeline(jid):
    rows = db.q("""SELECT p.*, c.first_name, c.last_name, c.position, c.city, c.employer, c.status AS cand_status
                   FROM rc_pipeline p JOIN rc_candidates c ON c.id=p.candidate_id WHERE p.job_id=? ORDER BY p.updated DESC""", (jid,))
    for r in rows:
        r["name"] = name(r)
    return rows


def set_stage(user, jid, cand_id, stage, note=""):
    _can_write(user)
    if stage not in STAGE_LABEL:
        raise RecruitError("Unbekannte Phase.")
    j = get_job(jid)
    c = get_candidate(cand_id)
    row = db.one("SELECT * FROM rc_pipeline WHERE job_id=? AND candidate_id=?", (jid, cand_id))
    now = db.now()
    if row:
        if row["stage"] == stage and not note:
            return row
        db.x("UPDATE rc_pipeline SET stage=?, updated=?, note=COALESCE(NULLIF(?,''), note) WHERE id=?", (stage, now, note, row["id"]))
        text = "%s: %s → %s" % (j["title"], STAGE_LABEL[row["stage"]], STAGE_LABEL[stage])
    else:
        db.x("INSERT INTO rc_pipeline(job_id, candidate_id, stage, note, updated, created) VALUES(?,?,?,?,?,?)",
             (jid, cand_id, stage, note, now, now))
        text = "%s (%s): aufgenommen als %s" % (j["title"], j["company"] or "", STAGE_LABEL[stage])
    if note:
        text += " – " + note
    log("kandidat", cand_id, "status", text, user)
    log("auftrag", jid, "status", "%s: %s" % (c["name"], STAGE_LABEL[stage]), user)
    if stage == "platziert":
        db.x("UPDATE rc_candidates SET status='platziert', updated=? WHERE id=?", (now, cand_id))
        db.audit(user, "Kandidat platziert", "%s bei %s" % (j["title"], j["company"] or ""))
    from . import plans
    plans.fire("phase", stage=stage, candidate_id=cand_id, job_id=jid)
    return db.one("SELECT * FROM rc_pipeline WHERE job_id=? AND candidate_id=?", (jid, cand_id))


def remove_from_pipeline(user, jid, cand_id):
    _can_write(user)
    db.x("DELETE FROM rc_pipeline WHERE job_id=? AND candidate_id=?", (jid, cand_id))


def delete_job(user, jid):
    _can_delete(user)
    j = get_job(jid)
    db.x("DELETE FROM rc_pipeline WHERE job_id=?", (jid,))
    db.x("DELETE FROM rc_activities WHERE entity='auftrag' AND entity_id=?", (jid,))
    db.x("DELETE FROM rc_jobs WHERE id=?", (jid,))
    db.audit(user, "Auftrag gelöscht", j["title"])


def delete_company(user, cid):
    _can_delete(user)
    c = get_company(cid)
    if db.one("SELECT id FROM rc_jobs WHERE company_id=?", (cid,)):
        raise RecruitError("Der Kunde hat noch Aufträge. Erst die Aufträge löschen oder auf „Abgesagt“ setzen.")
    db.x("DELETE FROM rc_contacts WHERE company_id=?", (cid,))
    db.x("DELETE FROM rc_activities WHERE entity='kunde' AND entity_id=?", (cid,))
    db.x("DELETE FROM rc_companies WHERE id=?", (cid,))
    db.audit(user, "Kunde gelöscht", c["name"])


# ---------------------------------------------------------------- Matching
def matches(jid, limit=8):
    """Passende Kandidaten für einen Auftrag: Skills und Ort, ohne gesperrte, archivierte und schon in der Pipeline."""
    j = get_job(jid)
    want = [s.lower() for s in skills_list(j["skills"])]
    title_words = [w for w in re.findall(r"\w{4,}", (j["title"] or "").lower())]
    taken = {r["candidate_id"] for r in db.q("SELECT candidate_id FROM rc_pipeline WHERE job_id=?", (jid,))}
    out = []
    for c in db.q("SELECT * FROM rc_candidates WHERE status IN ('aktiv','passiv')"):
        if c["id"] in taken:
            continue
        have = [s.lower() for s in skills_list(c["skills"])]
        hit = [s for s in want if any(s in h or h in s for h in have)]
        score = len(hit) * 10
        if j["city"] and c["city"] and j["city"].lower() in c["city"].lower():
            score += 6
        pos = (c["position"] or "").lower()
        score += 4 * sum(1 for w in title_words if w in pos)
        if j["salary_max"] and c["salary"] and c["salary"] > j["salary_max"] * 1.1:
            score -= 5
        if score > 0:
            out.append({"id": c["id"], "name": name(c), "position": c["position"], "city": c["city"], "score": score,
                        "skills_hit": hit, "salary": c["salary"]})
    out.sort(key=lambda x: -x["score"])
    return out[:limit]


# ---------------------------------------------------------------- Dateien (Lebensläufe, Zeugnisse)
def files_dir():
    d = os.path.join(os.path.dirname(db.PATH), "rc_files")
    os.makedirs(d, exist_ok=True)
    return d


def files(entity, eid):
    return db.q("SELECT f.id, f.name, f.size, f.ctype, f.created, u.name AS author FROM rc_files f LEFT JOIN users u ON u.id=f.user_id "
                "WHERE f.entity=? AND f.entity_id=? ORDER BY f.id DESC", (entity, eid))


def upload(user, entity, eid, filename, data):
    _can_write(user)
    if entity not in ENTITIES or not db.one("SELECT id FROM %s WHERE id=?" % ENTITIES[entity], (eid,)):
        raise RecruitError("Eintrag nicht gefunden.", 404)
    if not data:
        raise RecruitError("Die Datei ist leer.")
    if len(data) > MAX_FILE:
        raise RecruitError("Die Datei ist zu groß (höchstens 25 MB).")
    from .chat import clean_name
    fname = clean_name(filename)
    stored = secrets.token_hex(16)
    with open(os.path.join(files_dir(), stored), "wb") as f:
        f.write(data)
    fid = db.x("INSERT INTO rc_files(entity, entity_id, name, size, ctype, stored, user_id, created) VALUES(?,?,?,?,?,?,?,?)",
               (entity, eid, fname, len(data), mimetypes.guess_type(fname)[0] or "application/octet-stream", stored, user["id"], db.now()))
    log(entity, eid, "notiz", "Dokument abgelegt: %s" % fname, user)
    return db.one("SELECT id, name, size, ctype, created FROM rc_files WHERE id=?", (fid,))


def get_file(fid):
    f = db.one("SELECT * FROM rc_files WHERE id=?", (fid,))
    if not f:
        raise RecruitError("Datei nicht gefunden.", 404)
    with open(os.path.join(files_dir(), f["stored"]), "rb") as fh:
        return f, fh.read()


def delete_file(user, fid):
    _can_write(user)
    f = db.one("SELECT * FROM rc_files WHERE id=?", (fid,))
    if not f:
        raise RecruitError("Datei nicht gefunden.", 404)
    try:
        os.remove(os.path.join(files_dir(), f["stored"]))
    except OSError:
        pass
    db.x("DELETE FROM rc_files WHERE id=?", (fid,))
    log(f["entity"], f["entity_id"], "notiz", "Dokument entfernt: %s" % f["name"], user)


# ---------------------------------------------------------------- Übersicht
def overview():
    now = db.now()
    month = time.mktime(time.localtime(now)[:2] + (1, 0, 0, 0, 0, 0, -1))
    soon = time.strftime("%Y-%m-%d", time.localtime(now + 30 * 86400))
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    return {
        "stats": {
            "open_jobs": db.one("SELECT COUNT(*) AS n FROM rc_jobs WHERE status='offen'")["n"],
            "active": db.one("SELECT COUNT(*) AS n FROM rc_candidates WHERE status IN ('aktiv','passiv')")["n"],
            "in_process": db.one("SELECT COUNT(*) AS n FROM rc_pipeline WHERE stage IN ('vorgestellt','interview','angebot')")["n"],
            "placed_month": db.one("SELECT COUNT(*) AS n FROM rc_activities WHERE entity='auftrag' AND kind='status' "
                                   "AND text LIKE '%: Platziert' AND created>=?", (int(month),))["n"],
        },
        "hot": db.q("""SELECT p.stage, p.updated, p.job_id, p.candidate_id, c.first_name, c.last_name, j.title, co.name AS company
                       FROM rc_pipeline p JOIN rc_candidates c ON c.id=p.candidate_id JOIN rc_jobs j ON j.id=p.job_id
                       LEFT JOIN rc_companies co ON co.id=j.company_id
                       WHERE p.stage IN ('vorgestellt','interview','angebot') ORDER BY p.updated DESC LIMIT 8"""),
        "jobs": jobs(status="offen")[:8],
        "consent": db.q("SELECT id, first_name, last_name, consent_until FROM rc_candidates WHERE consent_until IS NOT NULL "
                        "AND consent_until<=? AND status<>'archiv' ORDER BY consent_until LIMIT 10", (soon,)),
        "today": today,
        "recent": db.q("""SELECT a.*, CASE a.entity WHEN 'kandidat' THEN (SELECT trim(coalesce(first_name,'')||' '||last_name) FROM rc_candidates WHERE id=a.entity_id)
                          WHEN 'auftrag' THEN (SELECT title FROM rc_jobs WHERE id=a.entity_id)
                          WHEN 'kunde' THEN (SELECT name FROM rc_companies WHERE id=a.entity_id) END AS label
                          FROM rc_activities a ORDER BY a.id DESC LIMIT 10"""),
    }


def meta():
    return {"stages": STAGES, "candidate_status": CANDIDATE_STATUS, "job_status": JOB_STATUS, "company_status": COMPANY_STATUS,
            "activity_kinds": ACTIVITY_KINDS, "sources": SOURCES,
            "users": db.q("SELECT id, name FROM users WHERE active=1 ORDER BY name"),
            "companies": db.q("SELECT id, name FROM rc_companies ORDER BY name")}
