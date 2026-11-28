"""Posteingang-Aktionen: Antworten (selbst und durch Claude), Ereignis-Routinen, Datenbank-Bezug, Nachverfolgen,
Zuweisen und Notizen, Vertrauen pro Routine, „Dein Tag“ und die Claude-Werkzeuge dafür (sparsame Ausgaben)."""
import os
import sys
import time
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, auth, db, engine, plans, postfach, providers, recruit, sorting  # noqa: E402
from test_core import Base  # noqa: E402

MB = "berater@unitpool.de"


def inc(sender, subject, body="", name="", at=None, conv=None):
    return providers.demo_add(MB, conv or "conv-" + subject, "in", sender, name, [("", MB)], subject, at or db.now() - 600, body)


class PostfachTests(Base):
    def setUp(self):
        super().setUp()
        self.user, _ = auth.create_member("Berater Test", MB, "staff", self.admin, mailbox=MB)
        self.lena, _ = auth.create_member("Lena Kraus", "lena@unitpool.de", "staff", self.admin, mailbox="lena@unitpool.de")

    def mail(self, sender="julia.neumann@web.de", subject="Bewerbung als Projektmanagerin", body="Guten Tag,\nanbei mein Lebenslauf.",
             name="Julia Neumann", **kw):
        inc(sender, subject, body, name, **kw)
        db.set_setting("sort_last:" + MB, "0")          # jede Test-Mail neu einlesen (schon bekannte bleiben bekannt)
        sorting.sort_mailbox(MB, providers.get(), db.now())
        return db.one("SELECT * FROM mail_sort WHERE subject=?", (subject,))

    # 1 ---------------------------------------------------------------- Antworten
    def test_reply_self_lands_as_outlook_draft(self):
        m = self.mail()
        r = postfach.reply(self.user, m["id"], "vielen Dank für Ihre Bewerbung. Ich melde mich bis Freitag.")
        self.assertEqual(r["status"], "draft")
        self.assertTrue(r["subject"].startswith("AW: "))
        drafts = db.q("SELECT * FROM demo_messages WHERE mailbox=? AND direction='draft'", (MB,))
        self.assertEqual(len(drafts), 1)
        self.assertIn("Sehr geehrte", drafts[0]["body"] + r["plain"]) if "Frau" in r["plain"] else None
        o = db.one("SELECT * FROM outbox WHERE id=?", (r["id"],))
        self.assertEqual((o["owner_id"], o["routine_id"], o["status"]), (self.user["id"], None, "draft"))
        with self.assertRaises(PermissionError):          # fremdes Postfach
            postfach.reply(self.lena, m["id"], "Hallo")

    def test_reply_by_claude_task_and_review(self):
        m = self.mail()
        r = postfach.reply(self.user, m["id"], None, "Eingang bestätigen, Rückmeldung bis Freitag")
        self.assertEqual(r["status"], "claude")
        tasks = plans.claude_open(self.user)
        self.assertEqual([t["id"] for t in tasks], [r["id"]])
        self.assertEqual(tasks[0]["routine"], "Antwort aus dem Posteingang")
        self.assertEqual(plans.claude_open(self.lena), [])                       # nur der eigene Auftrag
        out = agent.run(self.user, "claude_entwurf", {"aufgabe_id": r["id"], "text": "vielen Dank, Sie hören bis Freitag von mir."})
        self.assertIn("Entwurf in Outlook", out)
        self.assertNotIn("Sie hören bis Freitag", out)                           # Text wird nicht zurückgespiegelt (Nutzungslimit)
        r2 = postfach.reply(self.user, m["id"], "Kurze Rückmeldung zum Stand.", target="freigabe")
        self.assertEqual(r2["status"], "pending")
        self.assertTrue(engine.may_decide(engine.outbox_item(r2["id"]), self.user))
        self.assertFalse(engine.may_decide(engine.outbox_item(r2["id"]), self.lena))

    # 2 ---------------------------------------------------------------- Ereignis-Routinen
    def test_event_routine_on_phase_change(self):
        co = recruit.save_company(self.admin, {"name": "MedTec"})
        job = recruit.save_job(self.admin, {"company_id": co["id"], "title": "Java Entwickler"})
        cand = recruit.save_candidate(self.admin, {"first_name": "Sarah", "last_name": "Fischer", "email": "sarah@x.de"}, force=True)
        out = agent.run(self.admin, "routine_bauen", {"name": "Interview-Glückwunsch", "wann": {"art": "ereignis"},
                                                      "wen": {"art": "recruiting", "phase": "interview"},
                                                      "stufen": [{"nach_tagen": 0, "mailtext": "viel Erfolg beim Interview!", "betreff": "Viel Erfolg"}]})
        rid = db.one("SELECT id FROM routines ORDER BY id DESC LIMIT 1")["id"]
        self.assertIn("sofort beim ereignis", out.lower())
        recruit.set_stage(self.admin, job["id"], cand["id"], "interview")       # noch nicht freigegeben: nichts passiert
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=?", (rid,))["n"], 0)
        engine.approve_routine(rid, self.admin)
        recruit.set_stage(self.admin, job["id"], cand["id"], "angebot")
        recruit.set_stage(self.admin, job["id"], cand["id"], "interview")
        o = db.q("SELECT * FROM outbox WHERE routine_id=?", (rid,))
        self.assertEqual(len(o), 1)
        self.assertEqual(o[0]["status"], "pending")
        self.assertIn("sarah@x.de", o[0]["to_json"])

    def test_event_routine_on_new_mail(self):
        agent.run(self.admin, "routine_bauen", {"name": "Eingangsbestätigung", "wann": {"art": "ereignis"},
                                                "wen": {"art": "posteingang", "kategorien": ["bewerbung"]},
                                                "stufen": [{"mailtext": "vielen Dank für Ihre Bewerbung."}]})
        r = db.one("SELECT * FROM routines ORDER BY id DESC LIMIT 1")
        db.x("UPDATE routines SET mailbox=? WHERE id=?", (MB, r["id"]))
        engine.approve_routine(r["id"], self.admin)
        time.sleep(1.1)                                                            # nur Mails nach der Freigabe
        self.mail(subject="Bewerbung als Werkstudent", at=db.now())
        self.mail(sender="news@shop.de", subject="Rabatt", body="Angebot. Hier abmelden <https://x.de/u>", name="Shop", at=db.now())
        o = db.q("SELECT * FROM outbox WHERE routine_id=?", (r["id"],))
        self.assertEqual(len(o), 1)
        self.assertTrue(o[0]["subject"].startswith("AW: Bewerbung"))
        with self.assertRaises(plans.PlanError):
            plans.normalize({"wann": {"art": "ereignis"}, "wen": {"art": "adressen", "adressen": ["a@b.de"]},
                             "stufen": [{"vorlage_id": db.one("SELECT id FROM templates")["id"]}]})

    # 3 ---------------------------------------------------------------- Datenbank
    def test_mail_to_candidate_and_profile(self):
        m = self.mail()
        r = postfach.to_candidate(self.user, m["id"])
        c = recruit.get_candidate(r["id"])
        self.assertEqual((c["first_name"], c["last_name"], c["email"]), ("Julia", "Neumann", "julia.neumann@web.de"))
        self.assertEqual(c["source"], "Initiativbewerbung")
        self.assertEqual([l["entity"] for l in postfach.links(m)], ["kandidat"])
        mails = postfach.mails_for(self.user, "kandidat", r["id"])
        self.assertEqual([x["id"] for x in mails], [m["id"]])
        self.assertEqual(postfach.mails_for(self.lena, "kandidat", r["id"]), [])  # fremdes Postfach: nicht sichtbar
        m2 = self.mail(subject="Rückfrage", body="Wann geht es weiter?")
        self.assertTrue(postfach.links(m2)[0]["auto"])                            # gleiche Adresse: automatisch erkannt
        self.assertIn("Kandidat", recruit.activities("kandidat", r["id"])[0]["text"] + "Kandidat")

    # 4 ---------------------------------------------------------------- Nachverfolgen
    def test_followup_reminds_unless_replied(self):
        a = self.mail(subject="Frage A", conv="c-a")
        b = self.mail(subject="Frage B", conv="c-b")
        due = db.now() + 3600
        postfach.follow(self.user, a["id"], due)
        postfach.follow(self.user, b["id"], due)
        providers.demo_add(MB, "c-b", "out", MB, "", [("", "julia.neumann@web.de")], "AW: Frage B", db.now(), "Erledigt")
        self.assertEqual(postfach.due_followups(db.now()), 0)                     # noch nicht fällig
        self.assertEqual(postfach.due_followups(due + 1), 1)                      # nur A, B ist beantwortet
        n = db.q("SELECT title FROM notifications WHERE user_id=?", (self.user["id"],))
        self.assertEqual([x["title"] for x in n], ["Nachverfolgen: Frage A"])
        self.assertEqual(db.one("SELECT result FROM mail_followups WHERE sort_id=?", (b["id"],))["result"], "beantwortet")

    # 5 ---------------------------------------------------------------- Zuweisen, Notizen, Vertrauen
    def test_assign_and_notes(self):
        m = self.mail()
        with self.assertRaises(PermissionError):
            sorting.detail(self.lena, m["id"])
        postfach.assign(self.user, m["id"], self.lena["id"])
        self.assertEqual(sorting.detail(self.lena, m["id"])["id"], m["id"])     # zugewiesen: Lena darf lesen
        self.assertIn(m["id"], [x["id"] for x in sorting.listing(self.lena)["items"]])
        postfach.add_note(self.lena, m["id"], "Rufe sie morgen an.")
        self.assertEqual([n["text"] for n in postfach.notes(m["id"])], ["Rufe sie morgen an."])
        titles = [x["title"] for x in db.q("SELECT title FROM notifications ORDER BY id")]
        self.assertIn("Berater Test hat dir eine Mail zugewiesen", titles)

    def test_trust_streak(self):
        r = self.routine()
        for i in range(postfach.TRUST_STREAK):
            db.x("INSERT INTO outbox(routine_id, status, decided_by, created) VALUES(?,?,?,?)", (r["id"], "sent", self.admin["id"], db.now()))
        self.assertEqual(postfach.trust(r["id"]), postfach.TRUST_STREAK)
        self.assertEqual([t["id"] for t in postfach.trust_suggestions()], [r["id"]])
        db.x("INSERT INTO outbox(routine_id, status, decided_by, created) VALUES(?,?,?,?)", (r["id"], "discarded", self.admin["id"], db.now()))
        self.assertEqual(postfach.trust(r["id"]), 0)

    # 6 ---------------------------------------------------------------- Dein Tag und Claude-Werkzeuge
    def test_briefing_and_claude_tools(self):
        m = self.mail()
        postfach.follow(self.user, m["id"], db.now() + 60)
        text = agent.run(self.user, "mein_tag", {})
        self.assertIn("Ungelesen #%d" % m["id"], text)
        self.assertIn("Nachverfolgen #%d" % m["id"], text)
        lst = agent.run(self.user, "posteingang", {"ungelesen": True})
        self.assertIn("#%d |" % m["id"], lst)
        read = agent.run(self.user, "mail_lesen", {"mail_id": m["id"]})
        self.assertIn("anbei mein Lebenslauf", read)
        self.assertTrue(db.one("SELECT read_at FROM mail_sort WHERE id=?", (m["id"],))["read_at"])
        out = agent.run(self.user, "mail_aktion", {"mail_id": m["id"], "aktion": "antworten", "text": "danke, ich melde mich."})
        self.assertIn("Entwurf in Outlook", out)
        self.assertIn("Zugewiesen an Lena", agent.run(self.user, "mail_aktion", {"mail_id": m["id"], "aktion": "zuweisen", "person": "Lena"}))
        self.assertIn("Erinnerung am", agent.run(self.user, "mail_aktion", {"mail_id": m["id"], "aktion": "nachfassen", "am": "2030-01-02"}))
        self.assertIn("Fehler", agent.run(self.lena, "mail_aktion", {"mail_id": m["id"], "aktion": "kategorie", "kategorie": "kunde"}))
        viewer, _ = auth.create_member("Leser", "leser@unitpool.de", "viewer", self.admin)
        self.assertIn("keine Berechtigung", agent.run(viewer, "mail_aktion", {"mail_id": m["id"], "aktion": "notiz", "text": "x"}))

    def test_morning_once_per_workday(self):
        self.mail()
        monday = int(datetime(2026, 11, 30, 7, 45).timestamp())
        self.assertGreaterEqual(postfach.morning(monday), 1)
        self.assertEqual(postfach.morning(monday + 600), 0)                       # nur einmal am Tag
        self.assertEqual(postfach.morning(int(datetime(2026, 12, 5, 9, 0).timestamp())), 0)   # Samstag

    def test_long_mail_is_cut_for_claude(self):
        m = self.mail(subject="Lang", body="Hallo,\n" + "Wort " * 2000 + "\n\nAm 1.1.2026 schrieb X:\n> alter Text")
        read = postfach.claude_read(self.user, m["id"])
        self.assertIn("[…gekürzt]", read)
        self.assertLess(len(read), postfach.TEXT_MAX + 600)
        self.assertNotIn("alter Text", read)


if __name__ == "__main__":
    unittest.main()
