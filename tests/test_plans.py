"""Routinen nach Bauplan: die Beispiele aus den Gesprächen mit Unitpool als Tests."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import db, engine, plans, providers, recruit  # noqa: E402
from test_core import Base  # noqa: E402

DAY = 86400


class Recorder(providers.DemoProvider):
    def __init__(self):
        self.sent_new_mails, self.replies = [], []

    def send_new(self, mailbox, mail, sender_name=""):
        self.sent_new_mails.append(mail)
        return ""

    def send_reply(self, mailbox, message_id, mail, sender_name=""):
        self.replies.append((message_id, mail))
        return ""


class PlanTests(Base):
    def setUp(self):
        super().setUp()
        self.tpl = db.one("SELECT id FROM templates WHERE name='Erinnerung keine Antwort'")["id"]
        self.t2 = db.x("INSERT INTO templates(name, subject, salutation, body, closing, updated) VALUES(?,?,?,?,?,?)",
                       ("Zwischenstand 1", "Kurzer Zwischenstand: {{auftrag}}", "",
                        "damit du Bescheid weißt: Dein Profil liegt gerade bei {{kunde}}. Ich melde mich, sobald ich etwas höre.", "", db.now()))
        self.t3 = db.x("INSERT INTO templates(name, subject, salutation, body, closing, updated) VALUES(?,?,?,?,?,?)",
                       ("Zwischenstand 2", "Zwischenstand: {{auftrag}}", "",
                        "leider dauert es bei {{kunde}} länger als gedacht. Ich bleibe dran.", "", db.now()))

    def make(self, plan, mode="review", **kw):
        r = engine.save_routine(dict({"name": kw.pop("name", "Plan"), "kind": "plan", "mode": mode, "plan": plan}, **kw), self.admin)
        self.assertEqual(r["status"], "proposed")
        return engine.approve_routine(r["id"], self.admin)

    def test_every_10_seconds_five_times(self):
        """Mitarbeiter-Wunsch: an eine Adresse alle 10 Sekunden, nach 5 Mails Schluss."""
        plan = {"wann": {"art": "intervall", "alle": 10, "einheit": "sekunden"},
                "wen": {"art": "adressen", "adressen": ["kunde@example.org"]},
                "stufen": [{"vorlage_id": self.tpl}], "wiederholen": True, "stopp": {"nach_mails": 5}}
        with self.assertRaises(engine.RoutineError) as cm:              # Grenze des Admins: 60 Sekunden
            self.make(plan)
        self.assertIn("60 Sekunden", str(cm.exception))
        db.set_setting("min_interval_seconds", "10")                     # Admin erlaubt 10 Sekunden
        r = self.make(plan, mode="auto")
        self.assertIn("Alle 10 Sekunden: kunde@example.org", r["summary"])
        self.assertIn("Stopp nach 5 Mails", r["summary"])
        rec = Recorder()
        providers.set_provider(rec)
        t = db.now()
        for i in range(8):
            engine.Scheduler().tick(now=t + i * 10)
            r = engine.get_routine(r["id"])
            if r["next_run"]:
                t = r["next_run"] - i * 10                               # Zeit läuft mit
        self.assertEqual(len(rec.sent_new_mails), 5)
        self.assertEqual([list(x) for x in rec.sent_new_mails[0]["to"]], [["", "kunde@example.org"]])
        self.assertEqual(engine.get_routine(r["id"])["status"], "paused")   # nach 5 fertig

    def test_candidate_status_stages_thomas(self):
        """Kandidat wartet auf den Kunden: Zwischenstand 1, nach 7 Tagen Zwischenstand 2, nie 'Rückmeldung von dir?'."""
        co = recruit.save_company(self.admin, {"name": "Kunde A"})
        job = recruit.save_job(self.admin, {"company_id": co["id"], "title": "Buchhalter"})
        c = recruit.save_candidate(self.admin, {"first_name": "Thomas", "last_name": "Krüger", "email": "thomas@example.org"})
        recruit.set_stage(self.admin, job["id"], c["id"], "vorgestellt")
        plan = {"wann": {"art": "zeitplan", "tage": ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"], "uhrzeit": "09:00"},
                "wen": {"art": "recruiting", "phase": "vorgestellt", "empfaenger": "kandidat"},
                "stufen": [{"nach_tagen": 0, "vorlage_id": self.t2}, {"nach_tagen": 7, "vorlage_id": self.t3}]}
        r = self.make(plan)
        self.assertIn("Kandidaten in Phase „Beim Kunden vorgestellt“", r["summary"])
        p = engine.preview(r)
        self.assertEqual(len(p["hits"]), 1)
        self.assertIn("Kunde A", p["sample"]["plain"])
        self.assertEqual([x["stage"] for x in p["timeline"]], [1, 2])         # Zeitleiste: Stufe 1, dann 2
        now = db.now()
        engine.run_routine(r["id"], now=now)
        engine.run_routine(r["id"], now=now + 1)                              # nichts doppelt
        mails = db.q("SELECT subject, plain, status FROM outbox WHERE routine_id=?", (r["id"],))
        self.assertEqual(len(mails), 1)
        self.assertIn("liegt gerade bei Kunde A", mails[0]["plain"])
        db.x("UPDATE outbox SET status='sent' WHERE routine_id=?", (r["id"],))
        engine.run_routine(r["id"], now=now + 3 * DAY)                        # Stufe 2 noch nicht fällig
        self.assertEqual(len(db.q("SELECT id FROM outbox WHERE routine_id=?", (r["id"],))), 1)
        engine.run_routine(r["id"], now=now + 8 * DAY)
        second = db.q("SELECT plain FROM outbox WHERE routine_id=? ORDER BY id", (r["id"],))[1]
        self.assertIn("länger als gedacht", second["plain"])
        # Phase wechselt (Kunde hat geantwortet): keine weiteren Mails
        recruit.set_stage(self.admin, job["id"], c["id"], "interview")
        self.assertEqual(engine.preview(r)["hits"], [])

    def test_mailbox_stages_stop_on_reply(self):
        plan = {"wann": {"art": "zeitplan", "tage": ["Mo"], "uhrzeit": "09:00"},
                "wen": {"art": "postfach", "max_alter_tage": 60, "nur_ohne_antwort": True},
                "stufen": [{"nach_tagen": 21, "vorlage_id": self.tpl}, {"nach_tagen": 35, "vorlage_id": self.tpl}]}
        r = self.make(plan)
        p = engine.preview(r)
        self.assertEqual(len(p["hits"]), 4)                                   # wie bisher: 4 ohne Antwort nach 21 Tagen
        self.assertIn("hat geantwortet", {s["reason"] for s in p["skipped"]})
        run = engine.run_routine(r["id"])
        self.assertEqual(run["queued"], 4)
        self.assertEqual(engine.run_routine(r["id"])["queued"], 0)           # wartet auf Freigabe, nichts doppelt

    def test_report_instead_of_mails(self):
        plan = {"wann": {"art": "einmalig", "am": "2030-01-07 09:00"}, "wen": {"art": "postfach"}, "aktion": "bericht"}
        r = self.make(plan)
        self.assertIn("Bericht", r["summary"])
        engine.run_routine(r["id"])
        n = db.one("SELECT title, body FROM notifications WHERE user_id=? ORDER BY id DESC", (self.admin["id"],))
        self.assertIn("Treffer", n["title"])
        self.assertFalse(db.q("SELECT id FROM outbox"))                       # keine Mails
        self.assertEqual(engine.get_routine(r["id"])["status"], "paused")    # einmalig: danach fertig

    def test_rejected_routine_leaves_no_template(self):
        from unitpool_mail import agent
        before = db.one("SELECT COUNT(*) AS n FROM templates")["n"]
        out = agent.run(self.admin, "routine_bauen", {
            "name": "Zu schnell", "wann": {"art": "intervall", "alle": 10, "einheit": "sekunden"},
            "wen": {"art": "adressen", "adressen": ["a@example.org"]}, "stufen": [{"mailtext": "Hallo", "betreff": "Hallo"}],
            "wiederholen": True, "stopp": {"nach_mails": 5}})
        self.assertIn("60 Sekunden", out)
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM templates")["n"], before)

    def test_validation(self):
        bad = [({"wann": {"art": "intervall", "alle": 1, "einheit": "sekunden"}, "wen": {"art": "adressen", "adressen": ["a@b.de"]},
                 "stufen": [{"vorlage_id": self.tpl}]}, "Abstand"),
               ({"wen": {"art": "adressen", "adressen": []}, "stufen": [{"vorlage_id": self.tpl}]}, "Adresse"),
               ({"wen": {"art": "postfach"}, "stufen": []}, "Stufe"),
               ({"wen": {"art": "postfach"}, "stufen": [{"vorlage_id": 999}]}, "Vorlage"),
               ({"wen": {"art": "adressen", "adressen": ["a@b.de"]}, "stufen": [{"vorlage_id": self.tpl}], "wiederholen": True}, "Stopp"),
               ({"wen": {"art": "recruiting", "phase": "gibtsnicht"}, "stufen": [{"vorlage_id": self.tpl}]}, "Phase")]
        for plan, word in bad:
            with self.assertRaises(plans.PlanError) as cm:
                plans.normalize(plan)
            self.assertIn(word, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
