"""Testmail-Routine (alle N Minuten an die Testadresse, Stopp nach X Mails) und persönliches Outlook."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, db, engine, providers  # noqa: E402
from test_core import Base  # noqa: E402


class Recorder(providers.DemoProvider):
    def __init__(self, fail=False):
        self.sent_mails, self.fail = [], fail

    def send_new(self, mailbox, mail, sender_name=""):
        if self.fail:
            raise providers.ProviderError("Postfach nicht erreichbar")
        self.sent_mails.append((mailbox, mail))
        return ""


class TestMailRoutine(Base):
    def setUp(self):
        super().setUp()
        db.set_setting("test_address", "zweite@example.org")
        self.tpl = db.one("SELECT id FROM templates ORDER BY id LIMIT 1")["id"]

    def make(self, **params):
        p = {"every_minutes": 5, "max_mails": 3}
        p.update(params)
        r = engine.save_routine({"name": "Testlauf", "kind": "test_mail", "template_id": self.tpl,
                                 "mode": "review", "params": p}, self.admin)
        return engine.approve_routine(r["id"], self.admin)

    def test_rules_on_save(self):
        r = self.make()
        self.assertEqual((r["mode"], r["schedule"]), ("auto", None))          # ohne Freigabe, kein Wochenplan
        self.assertIn("alle 5 Min.", r["schedule_label"])
        self.assertLessEqual(r["next_run"], db.now())                         # erste Mail beim nächsten Takt
        with self.assertRaises(engine.RoutineError):
            self.make(every_minutes=1)                                        # nie schneller als 5 Minuten
        with self.assertRaises(engine.RoutineError):
            self.make(max_mails=500)
        staff, _ = auth.create_member("Sara", "sara@unitpool.de", "staff", self.admin)
        with self.assertRaises(engine.RoutineError):
            engine.save_routine({"name": "x", "kind": "test_mail", "template_id": self.tpl, "params": {}}, staff)
        db.set_setting("test_address", "")
        with self.assertRaises(engine.RoutineError):
            self.make()

    def test_sends_only_to_test_address_and_stops(self):
        rec = Recorder()
        r = self.make(max_mails=3)
        t0 = db.now()
        for i in range(5):
            engine.run_routine(r["id"], provider=rec, now=t0 + i * 300)
        self.assertEqual(len(rec.sent_mails), 3)                              # Stopp nach 3
        for n, (mb, mail) in enumerate(rec.sent_mails, 1):
            self.assertEqual(mail["to"], [("Test", "zweite@example.org")])
            self.assertTrue(mail["subject"].startswith("[TEST %d/3]" % n), mail["subject"])
        r = engine.get_routine(r["id"])
        self.assertEqual((r["status"], r["next_run"]), ("paused", None))
        self.assertTrue(db.q("SELECT * FROM audit WHERE action='Test-Routine beendet'"))
        # Fortsetzen startet neu: wieder 3
        engine.set_status(r["id"], "active", self.admin)
        engine.run_routine(r["id"], provider=rec)
        self.assertEqual(len(rec.sent_mails), 4)

    def test_interval_and_scheduler(self):
        rec = Recorder()
        providers.set_provider(rec)
        r = self.make(every_minutes=5, max_mails=12)
        engine.Scheduler().tick(now=db.now())
        self.assertEqual(len(rec.sent_mails), 1)
        nr = engine.get_routine(r["id"])["next_run"]
        self.assertGreaterEqual(nr - db.now(), 290)                           # nächste in 5 Minuten
        engine.Scheduler().tick(now=db.now() + 60)                            # zu früh: nichts
        self.assertEqual(len(rec.sent_mails), 1)

    def test_kill_switch_and_errors(self):
        rec = Recorder()
        r = self.make()
        db.set_setting("kill_switch", "1")
        run = engine.run_routine(r["id"], provider=rec)
        self.assertEqual((run["status"], len(rec.sent_mails)), ("stopped", 0))
        db.set_setting("kill_switch", "0")
        engine.run_routine(r["id"], provider=Recorder(fail=True))
        self.assertEqual(db.one("SELECT status FROM outbox WHERE routine_id=?", (r["id"],))["status"], "error")
        self.assertEqual(engine.get_routine(r["id"])["status"], "active")     # Fehler zählt nicht als gesendet

    def test_preview_and_reply_routines_unchanged(self):
        r = self.make()
        p = engine.preview(r)
        self.assertEqual(p["hits"][0]["to"], "zweite@example.org")
        self.assertIn("[TEST 1/3]", p["sample"]["subject"])
        normal = self.routine()                                               # Erinnerung wie bisher
        self.assertEqual(normal["kind"], "no_reply")
        self.assertEqual(len(engine.preview(normal)["hits"]), 4)


class FakeOutlook(providers.OutlookProvider):
    """Ersetzt nur die Netzwerkaufrufe."""
    def __init__(self, path, answers):
        super().__init__(client_id="test-client", path=path)
        self.answers, self.calls = list(answers), []

    def _form(self, url, fields):
        self.calls.append((url, fields))
        return self.answers.pop(0)

    def _raw(self, method, url, data=None, headers=None):
        self.calls.append((method, url))
        return {"mail": "Amir@Outlook.de"} if url.endswith("displayName") else {}


class OutlookTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "outlook-anmeldung.json")

    def write(self, data):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_device_login_stores_refresh_token_only(self):
        p = FakeOutlook(self.path, [
            (200, {"device_code": "dc", "user_code": "ABC", "verification_uri": "https://microsoft.com/link",
                   "message": "Code ABC", "interval": 1, "expires_in": 60}),
            (400, {"error": "authorization_pending"}),
            (200, {"access_token": "AT", "refresh_token": "RT1", "expires_in": 3600})])
        shown = []
        self.assertEqual(p.device_login(show=shown.append, wait=lambda s: None), "amir@outlook.de")
        self.assertEqual(shown, ["Code ABC"])
        with open(self.path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual((saved["refresh_token"], saved["account"]), ("RT1", "amir@outlook.de"))
        self.assertNotIn("AT", json.dumps(saved))                             # Zugriffs-Token nie auf die Platte
        self.assertIn("consumers", p.calls[0][0])

    def test_refresh_and_me_paths(self):
        self.write({"refresh_token": "RT1"})
        p = FakeOutlook(self.path, [(200, {"access_token": "AT2", "refresh_token": "RT2", "expires_in": 3600})])
        p.send_new("amir@outlook.de", {"to": [("Test", "z@example.org")], "subject": "s", "html": "<p>x</p>"})
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["refresh_token"], "RT2")  # Microsoft dreht das Token
        self.assertTrue(p.calls[-1][1].endswith("/me/sendMail"), p.calls[-1])
        self.assertEqual(p._base("egal@x.de"), "/me")

    def test_graph_urls_have_no_raw_spaces(self):
        """urllib lehnt Leerzeichen in URLs ab; das traf früher die Sortierung der gesendeten Mails."""
        self.write({"refresh_token": "RT1", "account": "amir@outlook.de"})
        p = FakeOutlook(self.path, [(200, {"access_token": "AT", "expires_in": 3600})])
        p.sent("amir@outlook.de", 1_790_000_000, 1_795_000_000)
        p.thread("amir@outlook.de", "conv 'x'")
        urls = [c[1] for c in p.calls if c[0] == "GET"]
        self.assertEqual(len(urls), 2)
        for u in urls:
            self.assertNotIn(" ", u)

    def test_own_account_and_freemail(self):
        self.write({"refresh_token": "RT1", "account": "amir@outlook.de"})
        p = FakeOutlook(self.path, [])
        m = p._msg({"id": "1", "conversationId": "c", "from": {"emailAddress": {"address": "Amir@outlook.de"}},
                    "toRecipients": [], "subject": "x", "sentDateTime": "2026-11-01T10:00:00Z"}, "egal@unitpool.test")
        self.assertEqual(m["direction"], "out")                               # gesendet vom angemeldeten Konto
        from unitpool_mail import engine
        self.assertIn("outlook.de", engine.FREEMAIL)                          # Bekannte bei outlook.de sind nicht intern

    def test_errors_are_clear(self):
        p = FakeOutlook(self.path, [])
        self.assertIn("outlook-anmelden", p.check()[1])                       # noch nie angemeldet
        p.client_id = ""
        self.assertIn("OUTLOOK_CLIENT_ID", p.check()[1])
        self.write({"refresh_token": "alt"})
        p = FakeOutlook(self.path, [(400, {"error": "invalid_grant"})])
        ok, info = p.check()
        self.assertFalse(ok)
        self.assertIn("invalid_grant", info)


if __name__ == "__main__":
    unittest.main()
