"""Vorführ-Version: Beispieldaten entstehen vollständig, Anmeldung mit Zugangs-ID klappt, nichts hängt an einem echten Postfach."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, config, db, demo, postfach, providers  # noqa: E402


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.old = (config.PROVIDER, config.DATA_DIR, os.environ.get("UNITPOOL_DEMO_DATA"), config.DEMO_LOGIN_HASH)
        os.environ["UNITPOOL_DEMO_DATA"] = os.path.join(tempfile.mkdtemp(), "demo-daten")
        config.PROVIDER = "outlook"                 # auch wenn eine .env ein echtes Postfach einstellt: die Demo nimmt es nie

    def tearDown(self):
        config.PROVIDER, config.DATA_DIR, config.DEMO_LOGIN_HASH = self.old[0], self.old[1], self.old[3]
        auth._fails.clear()
        if self.old[2] is None:
            os.environ.pop("UNITPOOL_DEMO_DATA", None)
        else:
            os.environ["UNITPOOL_DEMO_DATA"] = self.old[2]

    def test_seed_and_login(self):
        path = demo.open_db(fresh=True)
        self.assertEqual(config.PROVIDER, "demo")
        self.assertIsInstance(providers.get(), providers.DemoProvider)
        self.assertTrue(db.PATH.startswith(path))
        n = lambda sql: db.one(sql)["n"]
        self.assertEqual(n("SELECT COUNT(*) AS n FROM users"), 4)        # Mehdi, Lena, Tim + Dev
        self.assertEqual(n("SELECT COUNT(*) AS n FROM rc_candidates"), 6)
        self.assertGreaterEqual(n("SELECT COUNT(*) AS n FROM mail_sort"), 10)
        self.assertGreaterEqual(n("SELECT COUNT(*) AS n FROM events"), 8)
        admin = db.one("SELECT * FROM users WHERE email=?", (demo.ADMIN_EMAIL,))
        b = postfach.briefing(admin)
        self.assertEqual(b["claude"], 1)                      # Antwort wartet auf Claude
        self.assertEqual(len(b["assigned"]), 1)               # von Lena zugewiesen
        self.assertTrue(b["unread"])
        self.assertTrue(b["stale"])                           # Kandidat ohne Bewegung
        self.assertEqual(n("SELECT COUNT(*) AS n FROM outbox WHERE status IN ('sent','draft')"), 0)   # nichts verschickt
        aid = demo.login_id()
        _, user = auth.login_access_id(aid, "127.0.0.1")
        self.assertEqual(user["email"], demo.ADMIN_EMAIL)
        self.assertTrue(os.path.isfile(os.path.join(path, "ANMELDUNG.txt")))
        demo.open_db()                                        # zweiter Start: Daten bleiben, kein zweites Anlegen
        self.assertEqual(n("SELECT COUNT(*) AS n FROM users"), 4)

    def test_fixed_dev_id_always_works(self):
        demo.open_db(fresh=True)
        _, u = auth.login_access_id(demo.DEV_ID, "127.0.0.1")
        self.assertEqual(u["role"], "dev")
        _, u = auth.login_access_id("up demo amir unit pool", "127.0.0.1")       # Schreibweise egal
        self.assertEqual(u["email"], demo.DEV_EMAIL)
        for _ in range(12):                                   # nach vielen Fehlversuchen gesperrt ...
            with self.assertRaises(auth.AuthError):
                auth.login_access_id("UP-AAAA-BBBB-CCCC-DDDD", "127.0.0.1")
        with self.assertRaises(auth.AuthError):
            auth.login_access_id(demo.login_id(), "127.0.0.1")
        auth.login_access_id(demo.DEV_ID, "127.0.0.1")         # ... die Dev-ID gilt trotzdem
        dev = db.one("SELECT * FROM users WHERE email=?", (demo.DEV_EMAIL,))
        auth.issue_access_id(dev["id"], None)                 # in der Demo erneuert und gesperrt
        db.x("UPDATE users SET active=0, role='gast' WHERE id=?", (dev["id"],))
        _, u = auth.login_access_id(demo.DEV_ID, "127.0.0.1")
        self.assertEqual((u["role"], u["active"]), ("dev", 1))
        demo.open_db(fresh=True)                              # nach dem Zurücksetzen
        auth.login_access_id(demo.DEV_ID, "10.0.0.5")

    def test_dev_id_only_in_demo(self):
        config.DEMO_LOGIN_HASH = ""                           # echte Software: die Vorführ-ID gilt dort nicht
        db.init(os.path.join(tempfile.mkdtemp(), "x.db"))
        with self.assertRaises(auth.AuthError):
            auth.login_access_id(demo.DEV_ID, "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
