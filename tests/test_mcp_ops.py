"""MCP-Server gegen die echte HTTP-API, API-Schlüssel, Backups und Tageszusammenfassung."""
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, compose, db, engine, mcp_server, providers, web  # noqa: E402

PW = "sicheres-passwort-1"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        db.init(os.path.join(self.tmp, "m.db"))
        compose.seed_templates()
        providers.set_provider(providers.DemoProvider())
        engine._running.clear()
        self.admin = auth.create_user("Chef Admin", "chef@unitpool.de", PW, "admin")
        providers.seed_demo(self.admin["mailbox"])
        db.set_setting("test_mode", "0")


class McpTests(Base):
    def setUp(self):
        super().setUp()
        self.srv = web.make_server("127.0.0.1", 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        mcp_server.URL = "http://127.0.0.1:%d" % self.srv.server_address[1]
        mcp_server.KEY = auth.create_api_key(self.admin, "Test")["key"]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def tool(self, _tool, **args):
        r = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": _tool, "arguments": args}})
        return r["result"]["content"][0]["text"], r["result"]["isError"]

    def test_protocol(self):
        r = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        self.assertEqual(r["result"]["serverInfo"]["name"], "unitpool-mailassistant")
        tools = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertIn("freigabe_entscheiden", [t["name"] for t in tools])
        self.assertIsNone(mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_operator_flow(self):
        text, err = self.tool("routine_bauen", name="Claude-Routine", wann={"art": "zeitplan", "tage": ["Mo"], "uhrzeit": "09:00"},
                              wen={"art": "postfach"}, stufen=[{"nach_tagen": 21, "vorlage": "Erinnerung keine Antwort"}])
        self.assertFalse(err, text)
        self.assertIn("NICHT freigegeben", text)
        self.assertIn("4 Mails", text)
        rid = int(text.split("#")[1].split(" ")[0])
        self.assertEqual(engine.get_routine(rid)["status"], "proposed")
        self.assertIn("nicht freigegeben", self.tool("routine_starten", routine_id=rid)[0])   # Claude startet nichts
        self.assertIn("nicht freigegeben", self.tool("routine_aktiv", routine_id=rid, aktiv=True)[0])
        with self.assertRaises(mcp_server.ApiError) as cm:                                     # und gibt nicht frei
            mcp_server.call("POST", "/api/routines/%d/approve" % rid)
        self.assertIn("403", str(cm.exception))
        text, _ = self.tool("routine_bauen", routine_id=rid, name="Claude-Routine", tageslimit=3, wann={"art": "zeitplan", "tage": ["Mo"]},
                            wen={"art": "postfach"}, stufen=[{"nach_tagen": 21, "vorlage": "Erinnerung keine Antwort"}])
        self.assertIn("geändert, NICHT freigegeben", text)
        self.assertEqual(engine.get_routine(rid)["daily_limit"], 3)
        engine.approve_routine(rid, self.admin)                                               # der Mensch in der Software
        text, _ = self.tool("routine_starten", routine_id=rid)
        self.assertIn("3 zur Freigabe", text)
        ids = [o["id"] for o in db.q("SELECT id FROM outbox WHERE status='pending'")]
        text, err = self.tool("freigabe_entscheiden", ids=ids, aktion="send")
        self.assertTrue(err)
        self.assertIn("ausdrücklicher Freigabe", text)
        text, err = self.tool("freigabe_entscheiden", ids=ids, aktion="send", bestaetigt=True)
        self.assertFalse(err, text)
        self.assertEqual(text.count("sent"), 3)
        self.assertIn("heute gesendet: 3", self.tool("uebersicht")[0])
        self.assertIn("AKTIV", self.tool("not_aus", an=True)[0])
        self.assertIn("stopped", self.tool("routine_starten", routine_id=rid)[0])

    def test_revoked_key_and_viewer_rights(self):
        code = auth.create_invites(1, "viewer", "", self.admin)[0]["code"]
        viewer = auth.redeem(code, "Leser", "leser@unitpool.de", PW)
        k = auth.create_api_key(viewer, "Leser-Claude")
        mcp_server.KEY = k["key"]
        self.assertFalse(self.tool("uebersicht")[1])
        text, err = self.tool("routine_bauen", name="x", wann={"art": "zeitplan"}, wen={"art": "postfach"})
        self.assertIn("keine Berechtigung", text)
        self.assertFalse(db.q("SELECT id FROM routines"))
        auth.revoke_api_key(viewer, k["id"])
        text, err = self.tool("uebersicht")
        self.assertTrue(err)
        self.assertIn("401", text)


class OpsTests(Base):
    def test_backup_keeps_n(self):
        d = os.path.join(self.tmp, "bk")
        for _ in range(3):
            db.backup(d, keep=2)
            time.sleep(1.05)
        files = os.listdir(d)
        self.assertEqual(len(files), 2)
        import sqlite3
        c = sqlite3.connect(os.path.join(d, sorted(files)[-1]))
        self.assertEqual(c.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)
        c.close()

    def test_daily_backup_once_per_day(self):
        night = int(datetime.now().replace(hour=3, minute=0).timestamp())
        self.assertTrue(engine.daily_backup(night))
        self.assertIsNone(engine.daily_backup(night + 60))
        early = int(datetime.now().replace(hour=1, minute=0).timestamp())
        db.set_setting("last_backup", "")
        self.assertIsNone(engine.daily_backup(early))

    def test_digest(self):
        tpl = db.one("SELECT id FROM templates LIMIT 1")
        r = engine.save_routine({"name": "R", "template_id": tpl["id"], "mode": "review"}, self.admin)
        engine.approve_routine(r["id"], self.admin)
        engine.run_routine(r["id"], "Test")
        morning = int(datetime.now().replace(hour=8, minute=0).timestamp())
        self.assertIsNone(engine.daily_digest(morning))          # keine Adresse = aus
        db.set_setting("digest_to", "chef@unitpool.de")
        mail = engine.daily_digest(morning)
        self.assertIn("4 offen", mail["subject"])
        self.assertIn("Offene Freigaben:", mail["plain"])
        self.assertTrue(mail["plain"].startswith("Guten Tag,\n\nhier ist"))
        self.assertIsNone(engine.daily_digest(morning + 120))     # nur einmal am Tag
        db.set_setting("last_digest", "")
        db.set_setting("kill_switch", "1")
        self.assertIsNone(engine.daily_digest(morning))


if __name__ == "__main__":
    unittest.main()
