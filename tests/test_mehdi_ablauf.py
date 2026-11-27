"""Mehdis täglicher Follow-up-Ablauf (Teil A, B-I, B-II, C) als vier Routinen aus Bausteinen.
Prüft Erkennung, Grenzen, „Bitte selbst prüfen“, Du/Sie, Termin aus der Mail und das Mail-Format (Calibri 11, DIN 5008, Signatur)."""
import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, auth, compose, db, engine, mailtext, plans, providers  # noqa: E402
from test_core import Base  # noqa: E402

NOW = int(datetime(2026, 12, 3, 8, 0).timestamp())    # Donnerstag, 8 Uhr
DAY = 86400
MB = "mehdi@unitpool.de"
SIG = ('<p>--</p><p>Mit freundlichen Grüßen<br>kind regards<br><br><b>Mehdi Test</b><br>Senior Consultant</p>'
       '<p><a href="tel:+492110000000">+49 211 000000</a><br><a href="mailto:mehdi@unitpool.de">mehdi@unitpool.de</a></p>'
       '<script>alert(1)</script><p onclick="x()"><i>„Der Mensch ist mehr als eine Position“</i></p>')
ZW = ["kurzer Zwischenstand", "Unterlagen liegen beim", "noch keine Rückmeldung vom Fachbereich", "halte ich dich auf dem Laufenden"]


def add(conv, direction, to, subject, at, body, sender=None, name=""):
    who = sender or (MB if direction == "out" else to[0][1])
    return providers.demo_add(MB, conv, direction, who, name, to, subject, at, body)


class MehdiTests(Base):
    def setUp(self):
        super().setUp()
        self.mehdi, _ = auth.create_member("Mehdi Test", MB, "staff", self.admin, mailbox=MB)
        compose.save_prefs(self.mehdi["id"], {"salutation_style": "guten_tag", "closing": "", "show_name": False,
                                               "signature_html": SIG, "font": "Calibri", "font_size": "11pt"})
        T = lambda name, body, du="": db.x("INSERT INTO templates(name, subject, salutation, body, body_du, closing, updated) VALUES(?,?,?,?,?,?,?)",
                                          (name, "", "", body, du, "", db.now()))
        self.t_a = T("Erfolgswunsch", "ich hoffe, dass es Ihnen weiterhin gut geht.\n\nGerne melde ich mich, um Ihnen für heute ein "
                     "angenehmes und erfolgreiches Gespräch zu wünschen.",
                     "ich hoffe, dass es dir weiterhin gut geht.\n\nIch wünsche dir heute ein angenehmes und erfolgreiches Gespräch.")
        self.t_b1 = T("Zwischenstand 1", "ich hoffe, dass es Ihnen gut geht.\n\nGerne melde ich mich, wie besprochen, mit einem kurzen "
                      "Zwischenstand. Ihre Unterlagen liegen beim zuständigen Fachbereich.",
                      "ich hoffe, dass es dir gut geht.\n\nGerne melde ich mich, wie besprochen, mit einem kurzen Zwischenstand. "
                      "Deine Unterlagen liegen beim zuständigen Fachbereich.")
        self.t_b2 = T("Zwischenstand 2", "leider liegt noch kein abschließendes Feedback des Fachbereichs vor, ich halte Sie "
                      "selbstverständlich auf dem Laufenden.")
        self.p = providers.DemoProvider()
        providers.set_provider(self.p)
        db.set_setting("internal_domains", "unitpool.de")

    def routine(self, name, wen, stufen, mode="draft", by=None):
        r = engine.save_routine({"name": name, "kind": "plan", "mode": mode, "mailbox": MB, "plan": {
            "wann": {"art": "intervall", "alle": 15, "einheit": "minuten"}, "wen": dict(wen, art="postfach"), "stufen": stufen}}, by or self.mehdi)
        engine.approve_routine(r["id"], self.admin)
        return r["id"]

    def go(self, rid, now=NOW):
        run = engine.run_routine(rid, "Test", None, self.p, now)
        return db.q("SELECT * FROM outbox WHERE routine_id=? ORDER BY id", (rid,)), run

    def drafts(self, conv):
        return db.q("SELECT * FROM demo_messages WHERE conversation_id=? AND direction='draft'", (conv,))

    # ---------------------------------------------------------------- Bausteine einzeln
    def test_text_helpers(self):
        ref = NOW - DAY
        self.assertEqual(len(mailtext.find_dates("Ihr Interview ist am 03.12.2026 um 10:00 Uhr bei Becker.", ref)), 1)
        dt, has_time = mailtext.find_dates("am Donnerstag, 3. Dezember um 14.30 Uhr", ref)[0]
        self.assertEqual((dt.day, dt.month, dt.hour, dt.minute, has_time), (3, 12, 14, 30, True))
        self.assertIsNone(mailtext.appointment("Termin am 03.12. oder am 05.12.", ref)[0])
        self.assertTrue(mailtext.du_form("Hallo Max,\n\ndanke dir für deine Unterlagen."))
        self.assertFalse(mailtext.du_form("Guten Tag Herr Weber,\n\nvielen Dank für Ihre Unterlagen."))
        self.assertEqual(len(mailtext.find_dates("Danke.\n\nVon: Kunde\nGesendet: 01.12.2026\nTermin am 09.12.2026", ref)), 0)

    def test_format_calibri_din_signature(self):
        prefs = compose.user_prefs(self.mehdi["id"])
        self.assertNotIn("<script", prefs["signature_html"])
        self.assertNotIn("onclick", prefs["signature_html"])
        m = compose.render({"subject": "AW: Test", "body": "ich hoffe, es geht Ihnen gut."}, {"name": "Anna Becker", "vorname": "Anna",
                           "nachname": "Becker"}, {"first_name": "Anna", "last_name": "Becker", "gender": "f"}, prefs=prefs)
        self.assertTrue(m["plain"].startswith("Guten Tag Frau Becker,\n\nich hoffe"))
        self.assertIn("Calibri", m["html"])
        self.assertIn("11pt", m["html"])
        self.assertIn('href="tel:+492110000000"', m["html"])
        self.assertNotIn("Freundliche Grüße", m["plain"])      # Gruß steht in seiner Signatur
        self.assertNotIn("-- \n--", m["plain"])                # Trennlinie nur einmal

    # ---------------------------------------------------------------- Teil A
    def test_a_interview_wish_on_interview_day(self):
        conv = "c-a1"
        add(conv, "out", [("Max Weber", "max.weber@gmail.com")], "Ihr Vorstellungsgespräch bei Becker Bau", NOW - DAY,
            "Guten Tag Herr Weber,\n\nhiermit bestätige ich Ihr Vorstellungsgespräch am 03.12.2026 um 10:00 Uhr bei Becker Bau.")
        add("c-a2", "out", [("Lea Lang", "lea@web.de")], "Interview", NOW - DAY, "Hallo Lea, dein Interview ist am 04.12. oder 05.12.")
        rid = self.routine("A Erfolgswunsch", {"text_enthaelt": ["Vorstellungsgespräch", "Interview", "Kennenlernen"],
                                               "nur_ohne_antwort": False, "stopp_wenn_nachgefasst": False},
                           [{"bezug": "termin", "nach_tagen": 0, "uhrzeit": "07:45", "vorlage_id": self.t_a}])
        out, _ = self.go(rid, NOW - 3 * 3600)            # 05:00 Uhr: noch nicht fällig
        self.assertEqual(out, [])
        out, run = self.go(rid, NOW)
        self.assertEqual([o["status"] for o in out], ["draft"])
        self.assertEqual(out[0]["subject"], "AW: Ihr Vorstellungsgespräch bei Becker Bau")
        self.assertIn("max.weber@gmail.com", out[0]["to_json"])
        self.assertTrue(out[0]["plain"].startswith("Guten Tag Max Weber,"))   # Geschlecht unbekannt
        self.assertEqual(len(self.drafts(conv)), 1)
        note = db.one("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 1", (self.mehdi["id"],))
        self.assertIn("selbst prüfen", note["title"])
        self.assertIn("mehrere Daten", note["body"])
        out, _ = self.go(rid, NOW + 3600)                 # kein zweiter Entwurf
        self.assertEqual(len(out), 1)

    # ---------------------------------------------------------------- Teil B-I
    def test_b1_status_after_cv_receipt(self):
        add("c-b1", "out", [("Max Weber", "max.weber@gmail.com")], "Ihre Bewerbung", NOW - 8 * DAY,
            "Guten Tag Herr Weber,\n\nvielen Dank für die Zusendung Ihrer Unterlagen. Ihr Profil werden wir weiterleiten.")
        add("c-b1", "in", [("", MB)], "AW: Ihre Bewerbung", NOW - 7 * DAY, "Danke!")      # Danke verhindert nichts
        add("c-b2", "out", [("Tom", "tom@gmx.de")], "Unterlagen", NOW - 9 * DAY, "Hallo Tom,\n\ndanke dir für die Zusendung deiner Unterlagen. Ich stoße den Prozess an.")
        add("c-b3", "out", [("Ina", "ina@gmx.de")], "Unterlagen", NOW - 9 * DAY, "Hallo Ina, vielen Dank für die Zusendung Ihrer Unterlagen.")
        add("c-b3", "out", [("Ina", "ina@gmx.de")], "AW: Unterlagen", NOW - 2 * DAY, "Hallo Ina, Interviewtermin am Montag.")   # schon weitergeführt
        rid = self.routine("B-I Zwischenstand", {"text_enthaelt": ["Vielen Dank für die Zusendung", "danke dir für die Zusendung",
                                                                   "Ihr Profil werden wir weiterleiten", "Ich stoße den Prozess an"],
                                                 "nur_ohne_antwort": False},
                           [{"nach_tagen": 7, "vorlage_id": self.t_b1}])
        out, run = self.go(rid)
        by = {o["conversation_id"]: o for o in out}
        self.assertEqual(set(by), {"c-b1", "c-b2"})
        self.assertTrue(by["c-b1"]["plain"].startswith("Guten Tag Max Weber,\n\nich hoffe, dass es Ihnen gut geht."))
        self.assertTrue(by["c-b2"]["plain"].startswith("Hallo Tom,\n\nich hoffe, dass es dir gut geht."))   # Du wie im Verlauf
        self.assertIn("Deine Unterlagen", by["c-b2"]["plain"])
        self.assertNotIn("Rückmeldung von Ihnen", by["c-b1"]["plain"])

    # ---------------------------------------------------------------- Teil B-II
    def test_b2_follow_up_status_and_limit(self):
        add("c-z1", "out", [("Max Weber", "max.weber@gmail.com")], "Bewerbung", NOW - 8 * DAY, "Guten Tag Herr Weber, kurzer Zwischenstand: Ihre Unterlagen liegen beim Fachbereich.")
        add("c-z2", "out", [("Eva Roth", "eva@gmail.com")], "Bewerbung", NOW - 20 * DAY, "Guten Tag Frau Roth, kurzer Zwischenstand von mir.")
        add("c-z2", "out", [("Eva Roth", "eva@gmail.com")], "AW: Bewerbung", NOW - 8 * DAY, "Guten Tag Frau Roth, noch keine Rückmeldung vom Fachbereich.")
        add("c-z3", "out", [("Kai", "kai@gmail.com")], "Bewerbung", NOW - 8 * DAY, "Hallo Kai, kurzer Zwischenstand, ich melde mich.")
        add("c-z3", "in", [("", MB)], "AW: Bewerbung", NOW - 5 * DAY, "Danke, habe inzwischen woanders zugesagt.")
        rid = self.routine("B-II Folge-Zwischenstand", {"text_enthaelt": ZW, "zaehlen": {"stichworte": ZW, "max": 2}},
                           [{"nach_tagen": 7, "vorlage_id": self.t_b2}])
        out, run = self.go(rid)
        self.assertEqual([o["conversation_id"] for o in out], ["c-z1"])
        self.assertIn("halte Sie", out[0]["plain"])
        log = engine.json.loads(run["log"])
        self.assertTrue(any(l["result"] == "bitte selbst prüfen" and "2 solche Mails" in l["reason"] for l in log))
        self.assertTrue(any(l["reason"] == "hat geantwortet" for l in log))

    # ---------------------------------------------------------------- Teil C mit Claude
    def test_c_reminder_written_by_claude(self):
        add("c-c1", "out", [("Petra Lang", "p.lang@becker-bau.de")], "Profil Max Weber", NOW - 8 * DAY,
            "Guten Tag Frau Lang,\n\nanbei das Profil von Max Weber für die Projektleitung.")
        add("c-c2", "out", [("Jan Ost", "j.ost@ost-gmbh.de")], "Profil Anna Kurz", NOW - 8 * DAY, "Guten Tag Herr Ost, anbei das Profil von Anna Kurz.")
        add("c-c2x", "in", [("", MB)], "Kandidatin Kurz", NOW - 3 * DAY, "Hallo, wir möchten Frau Kurz kennenlernen.", sender="sekretariat@ost-gmbh.de")
        add("c-c3", "out", [("Ute", "ute@kunde.de")], "Danke", NOW - 8 * DAY, "Vielen Dank und ein schönes Wochenende!")
        add("c-c4", "out", [("Kollege", "kollege@unitpool.de")], "Intern", NOW - 8 * DAY, "Intern.")
        rid = self.routine("C Erinnerung", {"text_nicht": ZW + ["schönes Wochenende", "Vielen Dank für die Zusendung"],
                                            "antwort_firma": True, "einmal_pro_verlauf": True},
                           [{"nach_tagen": 7, "anweisung": "Freundlich erinnern, konkret am Thema, 3 bis 5 Sätze, mit offener Frage."}])
        out, run = self.go(rid)
        self.assertEqual([(o["conversation_id"], o["status"]) for o in out], [("c-c1", "claude")])
        tasks = agent.run(self.mehdi, "claude_aufgaben", {})
        self.assertIn("anbei das Profil von Max Weber", tasks)
        self.assertIn("Freundlich erinnern", tasks)
        res = agent.run(self.mehdi, "claude_entwurf", {"aufgabe_id": out[0]["id"], "text": "ich wollte kurz nachfragen, ob Sie "
                        "Gelegenheit hatten, das Profil von Max Weber zu sichten. Kommt ein erstes Gespräch in Frage?"})
        self.assertIn("Entwurf in Outlook", res)
        o = db.one("SELECT * FROM outbox WHERE id=?", (out[0]["id"],))
        self.assertEqual(o["status"], "draft")
        self.assertTrue(o["plain"].startswith("Guten Tag Petra Lang,\n\nich wollte"))
        self.assertIn("Calibri", o["html"])
        self.assertEqual(len(self.drafts("c-c1")), 1)
        self.assertIn("Fehler", agent.run(self.mehdi, "claude_entwurf", {"aufgabe_id": out[0]["id"], "text": "nochmal schreiben geht nicht"}))
        out2, _ = self.go(rid, NOW + DAY)                # schon bedient: keine zweite Aufgabe
        self.assertEqual(len(out2), 1)

    def test_c_claude_can_skip(self):
        add("c-s1", "out", [("Petra Lang", "p.lang@becker-bau.de")], "Unterlagen", NOW - 8 * DAY, "Guten Tag Frau Lang, bitte senden Sie mir die Unterlagen.")
        rid = self.routine("C Erinnerung", {}, [{"nach_tagen": 7, "anweisung": "Erinnern."}])
        out, _ = self.go(rid)
        agent.run(self.mehdi, "claude_aufgabe_ueberspringen", {"aufgabe_id": out[0]["id"], "grund": "Telefonisch schon geklärt"})
        self.assertEqual(db.one("SELECT status FROM outbox WHERE id=?", (out[0]["id"],))["status"], "discarded")
        note = db.one("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 1", (self.mehdi["id"],))
        self.assertIn("Telefonisch schon geklärt", note["body"])

    def test_claude_text_never_sent_automatically(self):
        add("c-x1", "out", [("Petra Lang", "p.lang@becker-bau.de")], "Unterlagen", NOW - 8 * DAY, "Guten Tag Frau Lang.")
        rid = self.routine("C auto", {}, [{"nach_tagen": 7, "anweisung": "Erinnern."}], mode="auto", by=self.admin)
        out, _ = self.go(rid)
        agent.run(self.admin, "claude_entwurf", {"aufgabe_id": out[0]["id"], "text": "ich wollte kurz an die Unterlagen erinnern."})
        self.assertEqual(db.one("SELECT status FROM outbox WHERE id=?", (out[0]["id"],))["status"], "pending")

    def test_reply_by_subject_only_counts_same_subject(self):
        to = [("Petra Lang", "p.lang@becker-bau.de")]
        add("c-s1", "out", to, "Projekt Bitte antworten", NOW - 8 * DAY, "Guten Tag Frau Lang.")
        add("c-s2", "out", to, "Andere Sache", NOW - 7 * DAY, "Projekt: bitte nicht antworten, nur ein Hinweis.")
        add("c-s3", "out", to, "Profil Weber", NOW - 8 * DAY, "Guten Tag Frau Lang.")
        add("c-s4", "in", [("", MB)], "Profil Weber", NOW - 6 * DAY, "Passt, danke.", sender="p.lang@becker-bau.de")
        rid = self.routine("Betreff", {"antwort_betreff": True}, [{"nach_tagen": 7, "vorlage_id": self.t_b2}])
        tgts, skipped = plans.targets(engine.get_routine(rid), self.p, NOW)
        self.assertIn("Projekt Bitte antworten", [t["subject"] for t in tgts])     # Treffer nur im Text der anderen Mail zählt nicht
        self.assertIn("Antwort zum selben Betreff", next(s["reason"] for s in skipped if s["subject"] == "Profil Weber"))


if __name__ == "__main__":
    unittest.main()
