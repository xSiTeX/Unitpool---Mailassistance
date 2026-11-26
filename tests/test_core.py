import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, compose, db, engine, providers, web  # noqa: E402

PW = "sicheres-passwort-1"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        db.init(os.path.join(self.tmp, "t.db"))
        compose.seed_templates()
        providers.set_provider(providers.DemoProvider())
        engine._running.clear()
        self.admin = auth.create_user("Chef Admin", "chef@unitpool.de", PW, "admin")
        providers.seed_demo(self.admin["mailbox"])
        db.set_setting("test_mode", "0")

    def routine(self, **kw):
        tpl = db.one("SELECT id FROM templates WHERE name='Erinnerung keine Antwort'")
        data = {"name": "Test", "template_id": tpl["id"], "mode": "review", "params": {"days": 21, "max_age_days": 60}}
        data.update(kw)
        r = engine.save_routine(data, self.admin)
        self.assertEqual((r["status"], r["next_run"]), ("proposed", None))   # läuft erst nach Freigabe
        return engine.approve_routine(r["id"], self.admin)


class AuthTests(Base):
    def test_invite_codes_redeem_once(self):
        codes = auth.create_invites(4, "staff", "Mitarbeiter", self.admin)
        self.assertEqual(len({c["code"] for c in codes}), 4)
        u = auth.redeem(codes[0]["code"].lower().replace("-", " "), "Lisa", "lisa@unitpool.de", PW)
        self.assertEqual(u["role"], "staff")
        with self.assertRaises(auth.AuthError):
            auth.redeem(codes[0]["code"], "Max", "max@unitpool.de", PW)

    def test_login_and_wrong_password(self):
        token, u = auth.login("CHEF@unitpool.de", PW)
        self.assertEqual(auth.user_for(token)["id"], u["id"])
        with self.assertRaises(auth.AuthError):
            auth.login("chef@unitpool.de", "falsch-falsch")

    def test_access_id_login_and_renewal(self):
        u, aid = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.assertRegex(aid, r"^UP-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertNotIn(aid, str(db.q("SELECT * FROM users")))          # nur der Hash ist gespeichert
        token, me = auth.login_access_id(aid.lower().replace("-", " "))   # Eingabe tolerant
        self.assertEqual((me["id"], me["has_password"]), (u["id"], False))
        new = auth.issue_access_id(u["id"], self.admin)
        self.assertIsNone(auth.user_for(token))                           # alte Sitzung beendet
        with self.assertRaises(auth.AuthError):
            auth.login_access_id(aid)
        auth.login_access_id(new)
        with self.assertRaises(auth.AuthError):
            auth.login("lisa@unitpool.de", "")                            # kein Passwort-Login ohne Passwort

    def test_access_id_throttle_and_blocked(self):
        u, aid = auth.create_member("Max", "max@unitpool.de", "viewer", self.admin)
        db.x("UPDATE users SET active=0 WHERE id=?", (u["id"],))
        with self.assertRaises(auth.AuthError):
            auth.login_access_id(aid, "9.9.9.9")
        for _ in range(10):
            with self.assertRaises(auth.AuthError):
                auth.login_access_id("UP-AAAA-AAAA-AAAA-AAAA", "1.2.3.4")
        db.x("UPDATE users SET active=1 WHERE id=?", (u["id"],))
        with self.assertRaises(auth.AuthError) as cm:
            auth.login_access_id(aid, "1.2.3.4")
        self.assertIn("Fehlversuche", str(cm.exception))

    def test_audit_is_append_only(self):
        db.audit(self.admin, "x")
        with self.assertRaises(Exception):
            db.x("DELETE FROM audit")


class ComposeTests(Base):
    def test_din_layout_and_fields(self):
        tpl = db.one("SELECT * FROM templates WHERE name='Erinnerung keine Antwort'")
        f, c = compose.fields_for([("Anna Becker", "anna@x.de")], "AW: Re: Angebot", time.time() - 23 * 86400, "Chef Admin")
        self.assertEqual(f["betreff"], "Angebot")
        r = compose.render(tpl, f, c, sender_name="Chef Admin")
        lines = r["plain"].split("\n")
        self.assertEqual(lines[0], "Guten Tag Anna Becker,")
        self.assertEqual(lines[1], "")
        self.assertTrue(lines[2].startswith("ich möchte"))
        self.assertIn("Freundliche Grüße\n\nChef Admin", r["plain"])
        self.assertIn("Calibri", r["html"])

    def test_contact_salutation(self):
        db.x("INSERT INTO contacts(email, first_name, last_name, gender, address) VALUES(?,?,?,?,?)",
             ("anna@x.de", "Anna", "Becker", "f", "sie"))
        tpl = db.one("SELECT * FROM templates WHERE name='Erinnerung keine Antwort'")
        f, c = compose.fields_for([("", "anna@x.de")], "Angebot", time.time(), "Chef")
        self.assertTrue(compose.render(tpl, f, c)["plain"].startswith("Sehr geehrte Frau Becker,"))

    def test_unknown_placeholder(self):
        with self.assertRaises(compose.TemplateError):
            compose.render({"subject": "x", "body": "Hallo {{quatsch}}"}, {"vorname": "A"})


class EngineTests(Base):
    def test_finder_rules(self):
        hits, skipped = engine.find_no_reply(self.routine())
        got = sorted(h["to"][0][1] for h in hits)
        # Anna (23 T.), Sabine (nur Abwesenheitsnotiz), Jonas (22 T.), Markus (41 T.)
        self.assertEqual(got, ["anna.becker@becker-bau.de", "jonas@hoffmann-it.de",
                               "markus.weber@weber-transporte.de", "sabine.wolf@wolf-handel.de"])
        reasons = {s["to"]: s["reason"] for s in skipped}
        self.assertEqual(reasons["t.krueger@krueger-logistik.de"], "hat geantwortet")
        self.assertEqual(reasons["intern@unitpool.de"], "nur interne Empfänger")

    def test_run_review_then_no_duplicates(self):
        r = self.routine()
        run = engine.run_routine(r["id"], "Test")
        self.assertEqual((run["status"], run["queued"]), ("done", 4))
        run2 = engine.run_routine(r["id"], "Test")
        self.assertEqual(run2["queued"], 0)

    def test_send_marks_thread_and_limits(self):
        r = self.routine(daily_limit=2)
        run = engine.run_routine(r["id"], "Test")
        self.assertEqual(run["queued"], 2)
        items = db.q("SELECT id FROM outbox WHERE status='pending'")
        res = engine.deliver(items[0]["id"], self.admin)
        self.assertEqual(res["status"], "sent")

    def test_kill_switch_blocks_everything(self):
        r = self.routine()
        engine.run_routine(r["id"], "Test")
        db.set_setting("kill_switch", "1")
        oid = db.one("SELECT id FROM outbox WHERE status='pending'")["id"]
        with self.assertRaises(engine.RoutineError):
            engine.deliver(oid, self.admin)
        self.assertEqual(engine.run_routine(r["id"], "Test")["status"], "stopped")

    def test_test_mode_redirects(self):
        db.set_setting("test_mode", "1")
        db.set_setting("test_address", "test@unitpool.de")
        r = self.routine()
        engine.run_routine(r["id"], "Test")
        oid = db.one("SELECT id FROM outbox WHERE status='pending'")["id"]
        res = engine.deliver(oid, self.admin)
        self.assertIn("Testmodus", res["error"])
        last = db.one("SELECT * FROM demo_messages ORDER BY at DESC, rowid DESC LIMIT 1")
        self.assertIn("test@unitpool.de", last["to_json"])

    def test_test_mode_without_address_keeps_item_waiting(self):
        db.set_setting("test_mode", "1")
        r = self.routine()
        engine.run_routine(r["id"], "Test")
        oid = db.one("SELECT id FROM outbox WHERE status='pending'")["id"]
        with self.assertRaises(engine.RoutineError):
            engine.deliver(oid, self.admin)
        self.assertEqual(engine.outbox_item(oid)["status"], "pending")

    def test_auto_mode_sends_in_run(self):
        r = self.routine(mode="auto")
        run = engine.run_routine(r["id"], "Test")
        self.assertEqual(run["sent"], 4)

    def test_auto_only_for_admin(self):
        staff = auth.redeem(auth.create_invites(1, "staff", "", self.admin)[0]["code"], "Lisa", "lisa@unitpool.de", PW)
        tpl = db.one("SELECT id FROM templates LIMIT 1")
        with self.assertRaises(engine.RoutineError):
            engine.save_routine({"name": "x", "template_id": tpl["id"], "mode": "auto"}, staff)

    def test_schedule(self):
        s = engine.clean_schedule({"days": [0, 1, 2, 3, 4], "time": "9:30"})
        nr = engine.next_run(s)
        self.assertTrue(time.localtime(nr).tm_wday < 5)
        self.assertEqual(engine.schedule_label(s), "Mo–Fr um 09:30 Uhr")


class WebTests(Base):
    def setUp(self):
        super().setUp()
        self.srv = web.make_server("127.0.0.1", 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.cookie = ""

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def call(self, method, path, body=None, csrf=True):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if csrf:
            req.add_header("X-Requested-With", "unitpool")
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        try:
            with urllib.request.urlopen(req) as r:
                sc = r.headers.get("Set-Cookie")
                if sc:
                    self.cookie = sc.split(";")[0]
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_flow(self):
        self.assertEqual(self.call("GET", "/api/overview")[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW}, csrf=False)[0], 403)
        code, r = self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        self.assertEqual(code, 200)
        code, codes = self.call("POST", "/api/invites", {"count": 4, "role": "staff", "label": "Mitarbeiter"})
        self.assertEqual(len(codes["codes"]), 4)
        tpl = self.call("GET", "/api/templates")[1]["templates"][0]
        code, rt = self.call("POST", "/api/routines", {"name": "R1", "template_id": tpl["id"], "mode": "review",
                                                       "schedule": {"days": [0], "time": "09:00"}})
        self.assertEqual((code, rt["status"]), (200, "proposed"), rt)
        code, pv = self.call("POST", "/api/routines/%d/preview" % rt["id"])
        self.assertEqual(len(pv["hits"]), 4)
        self.assertEqual(self.call("POST", "/api/routines/%d/run" % rt["id"])[0], 400)      # nicht freigegeben
        self.assertEqual(self.call("POST", "/api/routines/%d/resume" % rt["id"])[0], 400)   # Fortsetzen ist keine Freigabe
        code, ok = self.call("POST", "/api/routines/%d/approve" % rt["id"])
        self.assertEqual((code, ok["status"]), (200, "active"), ok)
        self.assertEqual(self.call("POST", "/api/routines/%d/approve" % rt["id"])[0], 400)  # nur einmal
        code, run = self.call("POST", "/api/routines/%d/run" % rt["id"])
        self.assertEqual(run["run"]["queued"], 4)
        items = self.call("GET", "/api/outbox?status=pending")[1]["items"]
        code, res = self.call("POST", "/api/outbox/bulk", {"action": "send", "ids": [i["id"] for i in items]})
        self.assertTrue(all(x["status"] == "sent" for x in res["results"]))
        ov = self.call("GET", "/api/overview")[1]
        self.assertEqual(ov["stats"]["sent_today"], 4)

    def test_members_and_id_login_over_http(self):
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        rows = [{"name": "Mitarbeiter %d" % i, "email": "m%d@unitpool.de" % i, "role": "staff"} for i in range(4)]
        code, r = self.call("POST", "/api/members", {"members": rows + [{"name": "", "email": ""}]})
        self.assertEqual(code, 200, r)
        self.assertEqual(len({m["access_id"] for m in r["members"]}), 4)
        code, r2 = self.call("POST", "/api/members", {"members": [{"name": "X", "email": "m0@unitpool.de"}]})
        self.assertEqual(code, 400)
        self.cookie = ""
        code, me = self.call("POST", "/api/login/id", {"access_id": r["members"][2]["access_id"]})
        self.assertEqual((code, me["user"]["name"]), (200, "Mitarbeiter 2"))
        self.assertEqual(self.call("GET", "/api/overview")[0], 200)
        self.assertEqual(self.call("POST", "/api/members", {"members": rows})[0], 403)

    def test_viewer_cannot_write(self):
        code = auth.create_invites(1, "viewer", "", self.admin)[0]["code"]
        auth.redeem(code, "Leser", "leser@unitpool.de", PW)
        self.call("POST", "/api/login", {"email": "leser@unitpool.de", "password": PW})
        self.assertEqual(self.call("POST", "/api/templates", {"name": "x", "body": "y"})[0], 403)

    def test_setup_needs_token(self):
        db.init(os.path.join(self.tmp, "leer.db"))
        self.assertEqual(self.call("POST", "/api/setup", {"token": "falsch", "name": "A", "email": "a@b.de",
                                                          "password": PW})[0], 403)
        code, r = self.call("POST", "/api/setup", {"token": web.SETUP_TOKEN, "name": "A", "email": "a@b.de", "password": PW})
        self.assertEqual(code, 200, r)


if __name__ == "__main__":
    unittest.main()
