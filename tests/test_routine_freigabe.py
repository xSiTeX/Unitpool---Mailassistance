"""Routinen aus einer Beschreibung (Claude) und Freigabe nur durch einen Menschen."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, assistant, auth, db, engine  # noqa: E402
from test_core import Base  # noqa: E402


class ClaudeRoutineTests(Base):
    def test_claude_proposes_with_own_text(self):
        text = agent.run(self.admin, "routine_vorschlagen", {
            "name": "Nachfassen Angebote", "tage": 14, "wochentage": ["Mo", "Do"], "uhrzeit": "08:30",
            "mailtext": "kurze Nachfrage zu unserem Angebot vom {{gesendet_am}}: Passt das so für Sie?",
            "betreff_enthaelt": "Angebot"})
        self.assertIn("NICHT freigegeben", text)
        r = engine.routine_row(db.one("SELECT * FROM routines ORDER BY id DESC LIMIT 1"))
        self.assertEqual((r["status"], r["next_run"], r["mode"]), ("proposed", None, "review"))
        self.assertEqual(r["schedule"], {"days": [0, 3], "time": "08:30"})
        tpl = db.one("SELECT * FROM templates WHERE id=?", (r["template_id"],))
        self.assertIn("kurze Nachfrage zu unserem Angebot", tpl["body"])        # Text des Nutzers wörtlich
        self.assertIn("seit 14 Tagen", r["summary"])
        self.assertIn("Mo, Do um 08:30 Uhr", r["summary"])
        self.assertIn("Jede Mail wartet auf Freigabe", r["summary"])
        # Läuft nicht, bis ein Mensch freigibt
        self.assertEqual(engine.Scheduler().tick(now=db.now() + 8 * 86400), [])
        with self.assertRaises(engine.RoutineError):
            engine.run_routine(r["id"])
        engine.approve_routine(r["id"], self.admin)
        self.assertEqual(engine.get_routine(r["id"])["status"], "active")

    def test_errors_and_rights(self):
        self.assertIn("gibt es nicht", agent.run(self.admin, "routine_vorschlagen", {"name": "x", "vorlage": "Gibt es nicht"}))
        self.assertIn("Unbekannter Platzhalter", agent.run(self.admin, "routine_vorschlagen", {"name": "x", "mailtext": "Hallo {{kundennummer}}"}))
        viewer, _ = auth.create_member("Lea Leser", "lea@unitpool.de", "viewer", self.admin)
        self.assertIn("keine Berechtigung", agent.run(viewer, "routine_vorschlagen", {"name": "x"}))
        self.assertFalse(db.q("SELECT id FROM routines"))
        self.assertIn("Noch keine Routinen", agent.run(viewer, "routinen_anzeigen", {}))

    def test_approval_rules(self):
        staff, _ = auth.create_member("Sara Service", "sara@unitpool.de", "staff", self.admin)
        r = engine.save_routine({"name": "Saras", "template_id": 1, "mode": "review"}, staff)
        other, _ = auth.create_member("Tom Team", "tom@unitpool.de", "staff", self.admin)
        with self.assertRaises(engine.RoutineError):
            engine.approve_routine(r["id"], other)                 # fremde Routine
        engine.approve_routine(r["id"], staff)
        engine.save_routine({"name": "Saras neu", "template_id": 1, "mode": "review"}, staff, r["id"])
        self.assertEqual(engine.get_routine(r["id"])["status"], "proposed")   # jede Änderung braucht neue Freigabe
        auto = engine.save_routine({"name": "Auto", "template_id": 1, "mode": "auto"}, self.admin)
        with self.assertRaises(engine.RoutineError):
            engine.approve_routine(auto["id"], staff)              # autonom gibt nur ein Admin frei
        self.assertTrue(db.q("SELECT * FROM audit WHERE action='Routine freigegeben'"))

    def test_claude_field_saves_as_draft(self):
        form = assistant.to_routine_form({
            "understood": True, "explanation": "x", "name": "Aus dem Feld", "days": 21, "max_age_days": 60,
            "only_domains": [], "exclude_domains": [], "subject_contains": "", "template_name": "",
            "new_template_subject": "", "new_template_body": "ich wollte kurz nachhaken.", "mode": "review",
            "schedule_days": [], "schedule_time": "09:00", "daily_limit": 20})
        r = assistant.save_proposal(form, self.admin)
        self.assertEqual((r["status"], r["schedule"]), ("proposed", None))
        r2 = assistant.save_proposal(form, self.admin)              # gleicher Vorlagenname wird nummeriert
        self.assertNotEqual(r["template_id"], r2["template_id"])


if __name__ == "__main__":
    unittest.main()
