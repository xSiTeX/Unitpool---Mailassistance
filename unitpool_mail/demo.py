"""Vorführ-Version: eigene Datenbank mit Beispieldaten aus dem Recruiting (Mails, Kandidaten, Kunden, Aufträge, Termine,
Chat). Postfach und Versand sind simuliert, es geht nie eine Mail raus und kein echtes Postfach wird angefasst.

Start:  python -m unitpool_mail demo          (oder Doppelklick auf Demo-starten.bat)
Neu:    python -m unitpool_mail demo --neu    (Beispieldaten frisch anlegen, z. B. damit Termine zum heutigen Tag passen)"""
import os
import secrets
import shutil
import string
from datetime import datetime, timedelta

from . import auth, calendar_, chat, compose, config, db, postfach, providers, recruit, sorting

ADMIN_EMAIL = "chef@unitpool.de"
DEV_EMAIL = "amir.dev@unitpool.de"
# Feste Dev-ID nur für die Vorführ-Version: gilt bei jedem Start, nach jedem Zurücksetzen und ohne Sperre nach
# Fehlversuchen. Sie öffnet nur die Demo-Datenbank (Beispieldaten, simuliertes Postfach), nie die echte Software:
# config.DEMO_LOGIN_HASH wird ausschließlich in open_db gesetzt.
DEV_ID = "UP-DEMO-AMIR-UNIT-POOL"
D = 86400


def folder():
    """Eigener Ordner neben dem Repo-Inhalt: demo-daten (steht in .gitignore)."""
    return os.environ.get("UNITPOOL_DEMO_DATA") or os.path.join(os.path.dirname(config.PKG_DIR), "demo-daten")


def open_db(fresh=False):
    """Demo-Datenbank öffnen (bei Bedarf frisch). Erzwingt das simulierte Postfach, egal was in einer .env steht."""
    path = folder()
    if fresh and os.path.isdir(path):
        shutil.rmtree(path)
    config.PROVIDER = "demo"
    config.DATA_DIR = path
    providers.set_provider(providers.DemoProvider())
    db.init(os.path.join(path, "unitpool.db"))
    compose.seed_templates()
    if auth.needs_setup():
        seed()
    config.DEMO_LOGIN_HASH = auth.access_hash(DEV_ID)
    ensure_dev()
    return path


def ensure_dev():
    """Dev-Konto der Vorführung anlegen oder reparieren (aktiv, Rolle Entwickler, feste ID), egal was in der Demo geändert wurde."""
    u = db.one("SELECT * FROM users WHERE email=?", (DEV_EMAIL,))
    if not u:
        uid = db.x("INSERT INTO users(name, email, role, pw, mailbox, created) VALUES(?,?,?,?,?,?)",
                   ("Amir (Entwickler)", DEV_EMAIL, "dev", "", ADMIN_EMAIL, db.now()))
    else:
        uid = u["id"]
    db.x("UPDATE users SET role='dev', active=1, access_hash=? WHERE id=?", (auth.access_hash(DEV_ID), uid))
    return db.one("SELECT * FROM users WHERE id=?", (uid,))


def login_id():
    """Neue Zugangs-ID für das Demo-Admin-Konto Mehdi (die alte gilt dann nicht mehr), dazu die feste Dev-ID, beides
    als Datei im Demo-Ordner."""
    u = db.one("SELECT id FROM users WHERE email=?", (ADMIN_EMAIL,))
    aid = auth.issue_access_id(u["id"], None)
    with open(os.path.join(folder(), "ANMELDUNG.txt"), "w", encoding="utf-8") as f:
        f.write("Unitpool – Vorführ-Version\nAdresse: http://localhost:%d\n\n"
                "Dev-ID (gilt immer, auch nach Zurücksetzen): %s\n"
                "Admin-ID für Mehdi (neu bei jedem Start):     %s\n\n"
                "Nur Beispieldaten, es wird nichts verschickt.\n" % (config.PORT, DEV_ID, aid))
    return aid


def _at(days, hour, minute=0):
    d = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(days=days)
    return int(d.timestamp())


def seed():
    now = db.now()
    pw = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20)) + "!7a"   # wird nie gebraucht
    admin = auth.create_user("Mehdi Demo", ADMIN_EMAIL, pw, "admin", ADMIN_EMAIL)
    auth.create_member("Lena Kraus", "lena.kraus@unitpool.de", "staff", admin, mailbox="lena.kraus@unitpool.de")
    auth.create_member("Tim Sommer", "tim.sommer@unitpool.de", "staff", admin, mailbox="tim.sommer@unitpool.de")
    lena = db.one("SELECT * FROM users WHERE email='lena.kraus@unitpool.de'")
    tim = db.one("SELECT * FROM users WHERE email='tim.sommer@unitpool.de'")
    db.set_setting("company", "Unitpool")
    db.set_setting("internal_domains", "unitpool.de")
    db.set_setting("test_address", "test@unitpool.de")
    MB = ADMIN_EMAIL

    # ---- Recruiting-Datenbank
    def company(n, ind, city, status="kunde", site=""):
        return recruit.save_company(admin, {"name": n, "industry": ind, "city": city, "status": status, "website": site})["id"]
    medtec = company("MedTec Solutions GmbH", "Medizintechnik", "Frankfurt am Main", site="medtec-solutions.de")
    brandt = company("Brandt Logistik AG", "Logistik", "Offenbach", site="brandt-logistik.de")
    koch = company("Koch Engineering", "Maschinenbau", "Darmstadt", "interessent", site="koch-engineering.de")
    kv = recruit.save_contact(admin, {"company_id": medtec, "name": "Dr. Katrin Vogel", "position": "Head of HR", "email": "k.vogel@medtec-solutions.de"})["id"]
    sb = recruit.save_contact(admin, {"company_id": brandt, "name": "Stefan Brandt", "position": "Geschäftsführer", "email": "s.brandt@brandt-logistik.de"})["id"]
    recruit.save_contact(admin, {"company_id": koch, "name": "Miriam Koch", "position": "Inhaberin", "email": "m.koch@koch-engineering.de"})
    j1 = recruit.save_job(admin, {"company_id": medtec, "contact_id": kv, "title": "Senior Java Entwickler (m/w/d)", "city": "Frankfurt am Main",
                                  "skills": "Java, Spring, Kubernetes, SQL", "salary_min": 70000, "salary_max": 85000, "fee_percent": "25"})["id"]
    j2 = recruit.save_job(admin, {"company_id": brandt, "contact_id": sb, "title": "Teamleitung Lager (m/w/d)", "city": "Offenbach",
                                  "skills": "Lagerlogistik, Personalführung, SAP", "salary_min": 52000, "salary_max": 60000, "fee_percent": "22"})["id"]
    j3 = recruit.save_job(admin, {"company_id": medtec, "title": "Projektmanager Medizintechnik (m/w/d)", "city": "Frankfurt am Main",
                                  "skills": "Projektmanagement, Medizintechnik, Scrum", "salary_min": 65000, "salary_max": 75000})["id"]
    consent = (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d")
    ids = {}
    for f, l, e, c, pos, emp, sk, st, src in [
        ("Julia", "Neumann", "julia.neumann@web.de", "Frankfurt am Main", "Projektmanagerin", "Siemens Healthineers", "Projektmanagement, Medizintechnik, Scrum, Englisch", "aktiv", "Initiativbewerbung"),
        ("Oliver", "Hahn", "oliver.hahn@gmx.de", "Offenbach", "Schichtleiter Lager", "DHL", "Lagerlogistik, Personalführung, SAP, Staplerschein", "aktiv", "XING"),
        ("Deniz", "Yilmaz", "deniz.yilmaz@outlook.de", "Mainz", "Java Entwickler", "Commerzbank", "Java, Spring, SQL, Kubernetes", "passiv", "LinkedIn"),
        ("Sarah", "Fischer", "sarah.fischer@gmail.com", "Wiesbaden", "Backend Entwicklerin", "SAP", "Java, Kotlin, Spring, AWS", "aktiv", "Empfehlung"),
        ("Marco", "Bauer", "marco.bauer@t-online.de", "Darmstadt", "Logistikleiter", "Rhenus", "Lagerlogistik, SAP, Prozessoptimierung", "passiv", "Netzwerk"),
        ("Aylin", "Demir", "aylin.demir@web.de", "Frankfurt am Main", "Scrum Master", "Deutsche Bahn", "Scrum, Projektmanagement, Jira", "aktiv", "Jobbörse")]:
        ids[f] = recruit.save_candidate(lena if src in ("XING", "Netzwerk") else admin,
                                        {"first_name": f, "last_name": l, "email": e, "city": c, "position": pos, "employer": emp,
                                         "skills": sk, "status": st, "source": src, "consent_until": consent}, force=True)["id"]
    recruit.set_stage(admin, j1, ids["Deniz"], "vorgestellt", "Profil an Dr. Vogel geschickt")
    recruit.set_stage(admin, j1, ids["Sarah"], "interview", "Erstgespräch Do 10 Uhr")
    recruit.set_stage(admin, j2, ids["Oliver"], "interview", "Zweites Gespräch angefragt")
    recruit.set_stage(admin, j2, ids["Marco"], "angesprochen")
    recruit.set_stage(admin, j3, ids["Julia"], "interessiert", "Bewerbung eingegangen")
    recruit.set_stage(admin, j3, ids["Aylin"], "angebot", "Angebot über 70.000 €")
    db.x("UPDATE rc_pipeline SET updated=? WHERE candidate_id=?", (now - 9 * D, ids["Deniz"]))     # wartet seit 9 Tagen: „Update fällig“
    recruit.add_note(admin, "kandidat", ids["Julia"], "anruf", "Telefonat: sehr motiviert, Verfügbarkeit ab Februar.")

    # ---- Mails: gesendete Verläufe (für Routinen)
    for i, (name, email, subj, days, replied) in enumerate([
            ("Dr. Katrin Vogel", "k.vogel@medtec-solutions.de", "Vorstellung Kandidat: Senior Java Entwickler", 22, False),
            ("Stefan Brandt", "s.brandt@brandt-logistik.de", "Ihr Suchauftrag Teamleitung Lager", 9, True),
            ("Oliver Hahn", "oliver.hahn@gmx.de", "Zwischenstand zu Ihrer Bewerbung", 25, False),
            ("Miriam Koch", "m.koch@koch-engineering.de", "Angebot Personalvermittlung 2027", 31, False)]):
        at = now - days * D - 3600 * (i + 2)
        conv = "demo-out-%d" % i
        providers.demo_add(MB, conv, "out", MB, "Mehdi Demo", [(name, email)], subj, at, body="Guten Tag,\n\nanbei wie besprochen die Unterlagen.\n\nViele Grüße")
        if replied:
            providers.demo_add(MB, conv, "in", email, name, [("", MB)], "AW: " + subj, at + D, body="Vielen Dank, ich melde mich in den nächsten Tagen.")

    # ---- Posteingang (wird gleich sortiert)
    inbox = [
        ("Julia Neumann", "julia.neumann@web.de", "Bewerbung als Projektmanagerin – Lebenslauf anbei", 0.05,
         "Sehr geehrte Damen und Herren,\n\nanbei sende ich Ihnen meine Bewerbungsunterlagen für die Position als Projektmanagerin. "
         "Ich bin ab dem 01.02.2027 verfügbar.\n\nMit freundlichen Grüßen\nJulia Neumann"),
        ("Stefan Brandt", "s.brandt@brandt-logistik.de", "Rückfrage zum Kandidaten für die Teamleitung", 0.2,
         "Hallo,\n\nder Kandidat hat uns im Gespräch gut gefallen. Können wir einen zweiten Termin vereinbaren? Gerne nächste Woche Dienstag.\n\nBeste Grüße\nStefan Brandt"),
        ("Leon Wagner", "leon.wagner@gmail.com", "Initiativbewerbung Fachinformatiker Anwendungsentwicklung", 0.4,
         "Hallo,\n\nich interessiere mich für Stellen in der Softwareentwicklung im Raum Frankfurt. Mein Lebenslauf hängt an.\n\nViele Grüße\nLeon Wagner"),
        ("Buchhaltung Koch Engineering", "buchhaltung@koch-engineering.de", "Rechnung RE-2026-0412 – Zahlungseingang", 0.6,
         "Guten Tag,\n\nwir bestätigen den Eingang Ihrer Rechnung RE-2026-0412 über 14.500 €. Die Zahlung erfolgt zum 15.12.\n\nFreundliche Grüße"),
        ("StepStone", "newsletter@stepstone.de", "Ihre Arbeitsmarkt-News", 1,
         "Die wichtigsten Trends im Recruiting. Sie erhalten diesen Newsletter, weil Sie sich angemeldet haben. Hier abmelden <https://stepstone.de/u>"),
        ("LinkedIn", "notifications-noreply@linkedin.com", "Sie haben 4 neue Profilaufrufe", 1.2, "Sehen Sie, wer Ihr Profil besucht hat."),
        ("Oliver Hahn", "oliver.hahn@gmx.de", "Termin am Donnerstag 14:00 Uhr", 1.5,
         "Hallo,\n\nder Termin am Donnerstag um 14:00 Uhr passt mir gut. Ich komme ins Büro.\n\nGruß Oliver Hahn"),
        ("Lena Kraus", "lena.kraus@unitpool.de", "Kandidatenliste für MedTec", 2,
         "Hi, ich habe dir die drei besten Profile für MedTec in die Datenbank gelegt. Lena"),
        ("Dr. Katrin Vogel", "k.vogel@medtec-solutions.de", "Feedback zu Herrn Yilmaz", 3,
         "Guten Tag,\n\ndanke für das Profil von Herrn Yilmaz. Wir melden uns nach unserer internen Abstimmung.\n\nViele Grüße\nKatrin Vogel"),
    ]
    for i, (name, email, subj, days, body) in enumerate(inbox):
        providers.demo_add(MB, "demo-in-%d" % i, "in", email, name, [("", MB)], subj, int(now - days * D), body=body)
    providers.demo_add("lena.kraus@unitpool.de", "demo-lena-1", "in", "sarah.fischer@gmail.com", "Sarah Fischer", [("", "lena.kraus@unitpool.de")],
                       "Frage zur Gehaltsvorstellung", int(now - 0.3 * D),
                       body="Hallo Frau Kraus,\n\nmuss ich im Interview schon eine konkrete Gehaltszahl nennen?\n\nViele Grüße\nSarah Fischer")
    for mb in (MB, "lena.kraus@unitpool.de"):
        db.set_setting("sort_last:" + mb, "0")
        sorting.sort_mailbox(mb, providers.get(), now)
    # ältere Mails gelten als gelesen, die neuen bleiben fett
    db.x("UPDATE mail_sort SET read_at=? WHERE at<?", (now, now - int(1.3 * D)))
    sid = {r["subject"]: r["id"] for r in db.q("SELECT id, subject FROM mail_sort")}
    postfach.follow(admin, sid["Rückfrage zum Kandidaten für die Teamleitung"], _at(0, 17) if datetime.now().hour < 16 else now + 3600)
    postfach.link(admin, sid["Rückfrage zum Kandidaten für die Teamleitung"], "auftrag", j2)
    sarah = sid["Frage zur Gehaltsvorstellung"]
    postfach.assign(lena, sarah, admin["id"])
    postfach.add_note(lena, sarah, "Kannst du das übernehmen? Du kennst den Kunden besser.")
    postfach.reply(admin, sid["Rückfrage zum Kandidaten für die Teamleitung"], None,
                   "Zweiten Termin für nächste Woche Dienstag zusagen, Uhrzeit offen lassen.")
    compose.save_format(admin["id"], "Calibri 11", {"font": "Calibri", "font_size": "11pt", "closing": "Viele Grüße"})
    compose.save_format(admin["id"], "Arial 10 (Kunden)", {"font": "Arial", "font_size": "10pt", "closing": "Mit freundlichen Grüßen"})
    compose.use_format(admin["id"], "Calibri 11")

    # ---- Kalender (diese und nächste Woche)
    for title, d, hh, dur, kind, who, loc in [
            ("Wochenstart Team", -2, 9, 30, "intern", [admin, lena, tim], "Besprechungsraum"),
            ("Erstgespräch Deniz Yilmaz", -1, 14, 45, "termin", [admin], "Teams"),
            ("Kundengespräch MedTec – Dr. Vogel", 0, 15, 60, "kunde", [admin, lena], "Teams"),
            ("Interview Sarah Fischer", 1, 10, 45, "termin", [admin], "Büro"),
            ("Pipeline-Review", 2, 9, 30, "intern", [admin, lena, tim], "Besprechungsraum"),
            ("Zweitgespräch Oliver Hahn bei Brandt", 3, 14, 90, "kunde", [tim], "Offenbach"),
            ("Akquise Koch Engineering", 5, 11, 60, "kunde", [admin, tim], "Darmstadt"),
            ("Urlaub Lena", 7, 8, 60 * 9, "abwesend", [lena], "")]:
        calendar_.save(admin, {"title": title, "start": _at(d, hh), "end": _at(d, hh) + dur * 60, "kind": kind,
                               "location": loc, "people": [u["id"] for u in who]})

    # ---- Chat
    gen = db.one("SELECT id FROM channels WHERE name='allgemein'")["id"]
    chat.post(lena, gen, "Guten Morgen! MedTec hat zwei neue Stellen reingegeben, ich lege sie heute an.", run_claude=False)
    chat.post(tim, gen, "Top. Brandt will Oliver Hahn nochmal sehen – Termin steht im Kalender.", run_claude=False)
    chat.post(admin, gen, "Sehr gut, danke euch beiden.", run_claude=False)
    cid = chat.create_channel(admin, "vertrieb", "Kunden und Aufträge", members=[lena["id"], tim["id"]])
    chat.post(admin, cid, "Koch Engineering ist interessiert – Termin nächste Woche.", run_claude=False)
    db.audit(admin, "Vorführ-Daten angelegt", "Beispieldaten, nichts wird verschickt")
    return admin
