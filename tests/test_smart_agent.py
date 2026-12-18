import io
import os
import sys
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import __main__ as cli  # noqa: E402
from unitpool_mail import agent, auth, calendar_, chat, db, smart  # noqa: E402
from test_core import PW, Base, WebTests  # noqa: E402

THU = datetime(2026, 11, 26, 8, 0)   # Donnerstag


def at(y, mo, d, h=0, mi=0):
    return int(time.mktime(datetime(y, mo, d, h, mi).timetuple()))


class SmartTests(Base):
    def setUp(self):
        super().setUp()
        self.lisa, _ = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)

    def p(self, text):
        return smart.parse(text, self.admin, THU)

    def test_sentences(self):
        r = self.p("Morgen 14 Uhr Call mit Lisa wegen Angebot Müller")
        self.assertEqual((r["start"], r["end"]), (at(2026, 11, 27, 14), at(2026, 11, 27, 14, 30)))
        self.assertEqual((r["location"], r["title"]), ("Telefon", "Call mit Lisa wegen Angebot Müller"))
        self.assertEqual(sorted(r["people"]), sorted([self.admin["id"], self.lisa["id"]]))
        r = self.p("am 3.12. von 9 bis 10:30 Uhr Teamrunde")
        self.assertEqual((r["start"], r["end"], r["kind"]), (at(2026, 12, 3, 9), at(2026, 12, 3, 10, 30), "intern"))
        r = self.p("Freitag 10:30 Vorstellungsgespräch 45 Minuten")
        self.assertEqual((r["start"], r["end"], r["kind"]), (at(2026, 11, 27, 10, 30), at(2026, 11, 27, 11, 15), "kunde"))
        r = self.p("in 2 Tagen nachmittags Meeting online")
        self.assertEqual((r["start"], r["location"]), (at(2026, 11, 28, 15), "Online"))
        r = self.p("Lisa Urlaub nächsten Montag")
        self.assertTrue(r["all_day"])
        self.assertEqual((r["start"], r["people"]), (at(2026, 11, 30), [self.lisa["id"]]))   # nur Lisa
        r = self.p("Donnerstag 9 Uhr Teamrunde")
        self.assertEqual(r["start"], at(2026, 12, 3, 9))           # gleicher Wochentag = nächste Woche
        r = self.p("Rückruf Schneider um 3")
        self.assertEqual(r["start"], at(2026, 11, 26, 15))          # "um 3" im Büro = 15 Uhr
        self.assertTrue(any("Kein Datum" in n for n in r["notes"]))

    def test_conflicts_and_free_slots(self):
        calendar_.save(self.admin, {"title": "Privat", "start": at(2026, 11, 30, 9), "end": at(2026, 11, 30, 11),
                                    "visibility": "privat", "people": [self.admin["id"]]})
        c = smart.conflicts(self.lisa, [self.admin["id"]], at(2026, 11, 30, 10), at(2026, 11, 30, 10, 30))
        self.assertEqual(c[0]["title"], "belegt")                  # privater Termin: nur "belegt"
        slots = smart.free_slots([self.admin["id"], self.lisa["id"]], 60, at(2026, 11, 28, 12))   # Samstag
        self.assertEqual(slots[0]["start"], at(2026, 11, 30, 8))   # Montag 8-9 ist frei
        slots = smart.free_slots([self.admin["id"]], 120, at(2026, 11, 28, 12))
        self.assertEqual(slots[0]["start"], at(2026, 11, 30, 11))  # 2 Stunden passen erst nach dem belegten Block


class RemindAgentTests(Base):
    def setUp(self):
        super().setUp()
        self.lisa, _ = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.ben, _ = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)

    def test_reminder_once_with_bell_and_claude(self):
        now = db.now()
        e = calendar_.save(self.admin, {"title": "Kundengespräch Müller", "start": now + 600, "end": now + 2400,
                                        "location": "Telefon", "people": [self.lisa["id"]], "remind": 15})
        self.assertEqual(calendar_.notifications(self.lisa)["unread"], 1)          # "Neuer Termin" für Lisa
        self.assertEqual(calendar_.due_reminders(now), 1)
        self.assertEqual(calendar_.due_reminders(now + 30), 0)                    # nur einmal
        items = calendar_.notifications(self.lisa)["items"]
        self.assertTrue(items[0]["title"].startswith("Call in 10 Minuten"))
        msgs = chat.messages(self.lisa, chat.claude_channel(self.lisa))["messages"]
        self.assertIn("Erinnerung", msgs[-1]["body"])
        calendar_.save(self.admin, {"title": e["title"], "start": now + 1200, "end": now + 2400, "remind": 0,
                                    "people": [self.lisa["id"]]}, e["id"])
        self.assertEqual(calendar_.due_reminders(now + 900), 0)                   # Erinnerung aus

    def test_agent_tools(self):
        out = agent.run(self.admin, "termin_anlegen", {"titel": "Call Müller", "beginn": "2026-12-01 14:00", "ort": "Telefon",
                                                       "teilnehmer": ["Lisa"]})
        self.assertIn("angelegt", out)
        self.assertIn("14:30", out)                                               # Call = 30 Minuten
        out = agent.run(self.admin, "termin_anlegen", {"titel": "Zweiter", "beginn": "2026-12-01 14:15", "teilnehmer": ["Lisa Lager"]})
        self.assertIn("Überschneidungen", out)
        self.assertIn("Call Müller", agent.run(self.lisa, "kalender_anzeigen", {"von": "2026-12-01", "bis": "2026-12-01"}))
        self.assertIn("Fehler", agent.run(self.ben, "termin_anlegen", {"titel": "x", "beginn": "2026-12-01 10:00"}))   # Leser
        self.assertIn("Fehler", agent.run(self.admin, "termin_anlegen", {"titel": "x", "beginn": "morgen"}))
        self.assertIn("Freie Zeiten", agent.run(self.admin, "freie_zeit_finden", {"teilnehmer": ["Lisa"], "dauer_minuten": 30}))
        # Wächter: jedes schreibende Werkzeug ist hier bewusst freigegeben, keins davon löscht oder verschickt Mails
        writers = {"termin_anlegen", "termin_aendern", "abgleich_mit_kollege", "chat_nachricht", "kandidat_anlegen", "kandidat_phase_setzen", "recruiting_notiz", "routine_bauen",
                   "claude_entwurf", "claude_aufgabe_ueberspringen",   # Text einsetzen (Freigabe/Entwurf) bzw. Platzhalter verwerfen
                   "mail_aktion", "skript_speichern"}   # Antwort nur als Entwurf/Freigabe, dazu Notiz, Zuweisung, Nachverfolgen, Kategorie, Datenbank-Bezug
        self.assertEqual({t["name"] for t in agent.TOOLS} - set(agent.READ_ONLY) - writers, set())

    def test_background_agreement(self):
        chat_before = len(chat.messages(self.lisa, chat.claude_channel(self.lisa))["messages"])
        self.assertIn("Niemand", agent.run(self.admin, "abgleich_mit_kollege", {"an": "Paul", "anliegen": "verfuegbarkeit"}))
        # Lisa hat einen privaten Termin: der Claude des Chefs erfährt nur "belegt"
        calendar_.save(self.lisa, {"title": "Arzt", "start": at(2030, 1, 8, 10), "end": at(2030, 1, 8, 11), "visibility": "privat", "people": [self.lisa["id"]]})
        out = agent.run(self.admin, "abgleich_mit_kollege", {"an": "Lisa", "anliegen": "verfuegbarkeit", "beginn": "2030-01-08 10:00", "dauer_minuten": 30})
        self.assertIn("nicht frei (belegt)", out)
        self.assertNotIn("Arzt", out)
        # frei und Zusagen erlaubt: Termin für beide, Lisa merkt es nur an der Glocke
        out = agent.run(self.admin, "abgleich_mit_kollege", {"an": "Lisa", "anliegen": "termin_vereinbaren", "titel": "Abstimmung Angebot",
                                                            "beginn": "2030-01-08 14:00", "dauer_minuten": 30})
        self.assertIn("Vereinbart", out)
        ev = calendar_.events(self.lisa, at(2030, 1, 8), at(2030, 1, 9))
        self.assertEqual(sorted(p["name"] for p in [e for e in ev if e["title"] == "Abstimmung Angebot"][0]["people"]), ["Chef Admin", "Lisa Lager"])
        self.assertTrue(calendar_.notifications(self.lisa)["items"][0]["title"].startswith("Dein Claude hat zugesagt"))
        self.assertEqual(len(chat.messages(self.lisa, chat.claude_channel(self.lisa))["messages"]), chat_before)   # keine Chat-Nachricht
        # Zusagen aus: nur Anfrage, kein Termin
        db.x("UPDATE users SET claude_accept=0 WHERE id=?", (self.lisa["id"],))
        out = agent.run(self.admin, "abgleich_mit_kollege", {"an": "Lisa", "anliegen": "termin_vereinbaren", "titel": "Zweiter",
                                                            "beginn": "2030-01-08 16:00"})
        self.assertIn("entscheidet aber selbst", out)
        self.assertFalse([e for e in calendar_.events(self.lisa, at(2030, 1, 8), at(2030, 1, 9)) if e["title"] == "Zweiter"])
        self.assertEqual(calendar_.notifications(self.lisa)["items"][0]["kind"], "anfrage")
        # belegt: nichts vereinbart, Alternativen
        out = agent.run(self.admin, "abgleich_mit_kollege", {"an": "Lisa", "anliegen": "termin_vereinbaren", "titel": "Dritter", "beginn": "2030-01-08 10:15"})
        self.assertIn("Nicht vereinbart", out)
        self.assertIn("Gemeinsam frei", out)
        self.assertEqual(len(agent.log_for(self.lisa)), 4)                  # beide sehen das Protokoll


class RoleTests(WebTests):
    def test_flow(self):
        # Dev-Zugang nur über die Server-Kommandozeile
        f = os.path.join(self.tmp, "dev.txt")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.dev_id(["Rayem Dev", "dev@unitpool.de", "--datei", f]), 0)
        with open(f, encoding="utf-8") as fh:
            aid = [l.split(": ")[1] for l in fh.read().splitlines() if l.startswith("Zugangs-ID")][0]
        dev = db.one("SELECT * FROM users WHERE email='dev@unitpool.de'")
        self.assertEqual(dev["role"], "dev")
        # Admin darf keine Devs anlegen oder ändern
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        self.assertEqual(self.call("POST", "/api/members", {"members": [{"name": "X", "email": "x@u.de", "role": "dev"}]})[0], 403)
        self.assertEqual(self.call("PUT", "/api/users/%d" % dev["id"], {"role": "staff"})[0], 403)
        self.assertNotIn("dev", self.call("GET", "/api/team")[1]["roles"])
        # Not-Aus nur Admin und Dev
        _, sid = auth.create_member("Sara Service", "sara@unitpool.de", "staff", self.admin)
        self.cookie = ""
        self.call("POST", "/api/login/id", {"access_id": sid})
        self.assertEqual(self.call("POST", "/api/killswitch", {"on": True})[0], 403)
        # Dev darf alles, auch Not-Aus und Team
        self.cookie = ""
        self.assertEqual(self.call("POST", "/api/login/id", {"access_id": aid})[0], 200)
        self.assertEqual(self.call("POST", "/api/killswitch", {"on": True})[0], 200)
        self.assertEqual(self.call("POST", "/api/killswitch", {"on": False})[0], 200)
        self.assertIn("dev", self.call("GET", "/api/team")[1]["roles"])
        # Smart-Termin, Werkzeug-API, Glocke
        code, p = self.call("POST", "/api/calendar/smart", {"text": "morgen 10 Uhr Call mit Sara"})
        self.assertEqual(code, 200, p)
        self.assertIn("conflicts", p)
        code, r = self.call("POST", "/api/agent/tool", {"name": "termin_anlegen", "input": {"titel": "Test", "beginn": "2030-01-07 10:00", "teilnehmer": ["Sara"]}})
        self.assertIn("angelegt", r["result"])
        self.assertEqual(self.call("POST", "/api/agent/tool", {"name": "rm_rf", "input": {}})[0], 404)
        self.cookie = ""
        self.call("POST", "/api/login/id", {"access_id": sid})
        self.assertGreaterEqual(self.call("GET", "/api/me")[1]["notifications"], 1)
        self.assertEqual(self.call("POST", "/api/notifications/read", {})[1]["unread"], 0)


del WebTests

if __name__ == "__main__":
    unittest.main()
