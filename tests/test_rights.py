import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, auth, db  # noqa: E402
from test_core import PW, Base, WebTests  # noqa: E402

T0 = 1_900_000_000


class RightsTests(Base):
    def setUp(self):
        super().setUp()
        self.dev, _ = auth.create_member("Amir", "amir@unitpool.de", "dev", None)
        self.gast, _ = auth.create_member("Gast Person", "gast@extern.de", "gast", self.admin)

    def test_defaults_and_rules(self):
        self.assertTrue(auth.has({"role": "staff"}, "datenbank.bearbeiten"))
        self.assertFalse(auth.has({"role": "staff"}, "datenbank.loeschen"))
        self.assertFalse(auth.has({"role": "viewer"}, "kalender.bearbeiten"))
        self.assertEqual(auth.perms_of(self.gast), ["chat", "kalender"])
        self.assertTrue(auth.has(self.dev, "rechte"))
        # Admin ändert Gast, aber nicht die Admin-Rolle
        auth.set_rights(self.admin, {"gast": ["chat", "kalender", "datenbank"]})
        self.assertTrue(auth.has(self.gast, "datenbank"))
        with self.assertRaises(auth.AuthError):
            auth.set_rights(self.admin, {"admin": ["chat"]})
        with self.assertRaises(auth.AuthError):
            auth.set_rights({"id": 0, "role": "staff", "name": "x"}, {"gast": []})
        # Dev darf die Admin-Rolle ändern, "team" und "rechte" bleiben immer
        auth.set_rights(self.dev, {"admin": ["chat"]})
        self.assertEqual(set(auth.perms_of(self.admin)), {"chat", "team", "rechte"})
        self.assertTrue(db.q("SELECT * FROM audit WHERE action='Rechte geändert'"))

    def test_claude_respects_rights(self):
        self.assertIn("keine Berechtigung", agent.run(self.gast, "kandidaten_suchen", {"suche": "x"}))
        self.assertIn("keine Berechtigung", agent.run(self.gast, "termin_anlegen", {"titel": "x", "beginn": "2030-01-07 10:00"}))
        auth.set_rights(self.admin, {"gast": ["chat", "kalender", "kalender.bearbeiten"]})
        self.assertIn("keine Berechtigung", agent.run(self.gast, "termin_anlegen", {"titel": "x", "beginn": "2030-01-07 10:00"}))  # ohne "claude"
        auth.set_rights(self.admin, {"gast": ["chat", "kalender", "kalender.bearbeiten", "claude"]})
        self.assertIn("angelegt", agent.run(self.gast, "termin_anlegen", {"titel": "x", "beginn": "2030-01-07 10:00"}))


class RightsWebTests(WebTests):
    def login_id(self, aid):
        self.cookie = ""
        self.assertEqual(self.call("POST", "/api/login/id", {"access_id": aid})[0], 200)

    def test_flow(self):
        _, gid = auth.create_member("Gast Person", "gast@extern.de", "gast", self.admin)
        _, sid = auth.create_member("Sara Service", "sara@unitpool.de", "staff", self.admin)
        # Gast: Chat und Kalender ansehen, sonst nichts
        self.login_id(gid)
        me = self.call("GET", "/api/me")[1]
        self.assertEqual(me["perms"], ["chat", "kalender"])
        self.assertEqual(self.call("GET", "/api/calendar?start=%d&end=%d" % (T0, T0 + 86400))[0], 200)
        self.assertEqual(self.call("GET", "/api/rc/candidates")[0], 403)
        self.assertEqual(self.call("GET", "/api/overview")[0], 403)
        self.assertEqual(self.call("POST", "/api/calendar", {"title": "x", "start": T0, "end": T0 + 60})[0], 403)
        self.assertEqual(self.call("GET", "/api/team")[0], 403)
        # Admin gibt dem Gast "Termine anlegen"
        self.cookie = ""
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        code, r = self.call("PUT", "/api/rights", {"rights": {"gast": ["chat", "kalender", "kalender.bearbeiten"]}})
        self.assertEqual(code, 200, r)
        self.assertEqual(self.call("PUT", "/api/rights", {"rights": {"admin": ["chat"]}})[0], 400)    # nur Dev
        self.login_id(gid)
        self.assertEqual(self.call("POST", "/api/calendar", {"title": "x", "start": T0, "end": T0 + 60})[0], 200)
        # Mitarbeiter: kein Löschen in der Datenbank, kein Kanal-Archivieren, kein Rechte-Ändern
        self.login_id(sid)
        code, c = self.call("POST", "/api/rc/candidates", {"last_name": "Meier"})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("DELETE", "/api/rc/candidates/%d" % c["id"])[0], 403)
        cid = self.call("GET", "/api/chat")[1]["channels"][0]["id"]
        self.assertEqual(self.call("DELETE", "/api/chat/%d" % cid)[0], 403)
        self.assertEqual(self.call("PUT", "/api/rights", {"rights": {"gast": []}})[0], 403)
        # Admin erlaubt Mitarbeitern das Löschen
        self.cookie = ""
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        rights = self.call("GET", "/api/rights")[1]["rights"]
        self.call("PUT", "/api/rights", {"rights": {"staff": rights["staff"] + ["datenbank.loeschen"]}})
        self.login_id(sid)
        self.assertEqual(self.call("DELETE", "/api/rc/candidates/%d" % c["id"])[0], 200)


del WebTests

if __name__ == "__main__":
    unittest.main()
