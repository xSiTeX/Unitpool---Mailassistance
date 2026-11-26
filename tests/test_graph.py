"""Microsoft-Graph-Anbindung mit nachgebauten Antworten (kein Netz, kein echtes Postfach)."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, compose, config, db, engine, providers  # noqa: E402

MB = "chef@unitpool.de"


def iso(days_ago):
    return providers.iso(time.time() - days_ago * 86400)


def msg(mid, conv, frm, to, subject, days_ago, folder="sent"):
    key = "sentDateTime" if folder == "sent" else "receivedDateTime"
    return {"id": mid, "conversationId": conv, "subject": subject, key: iso(days_ago), "isDraft": False,
            "from": {"emailAddress": {"address": frm, "name": ""}},
            "toRecipients": [{"emailAddress": {"address": a, "name": n}} for n, a in to]}


class FakeGraph(providers.GraphProvider):
    """Ersetzt nur die HTTP-Schicht; alle Pfade und Bodies werden mitgeschrieben."""

    def __init__(self, sent=None, threads=None):
        super().__init__()
        self.calls = []
        self.sent_msgs = sent or []
        self.threads = threads or {}

    def _raw(self, method, url, data=None, headers=None):
        body = json.loads(data) if data and headers.get("Content-Type") == "application/json" else data
        self.calls.append((method, url, body))
        if "login.microsoftonline.com" in url:
            return {"access_token": "tok", "expires_in": 3600}
        if "mailFolders('sentitems')/messages" in url:
            return {"value": self.sent_msgs}
        if "conversationId" in url:
            conv = url.split("conversationId%20eq%20%27")[1].split("%27")[0]
            return {"value": self.threads.get(conv, [])}
        if url.endswith("/createReply"):
            return {"id": "draft1", "body": {"content": "<html><body><div>Zitat der Originalmail</div></body></html>"}}
        return {}


class Base(unittest.TestCase):
    def setUp(self):
        db.init(os.path.join(tempfile.mkdtemp(), "g.db"))
        compose.seed_templates()
        self.env = mock.patch.multiple(config, GRAPH_TENANT_ID="t", GRAPH_CLIENT_ID="c", GRAPH_CLIENT_SECRET="s")
        self.env.start()
        self.admin = auth.create_user("Chef", MB, "sicheres-passwort-1", "admin")
        db.set_setting("test_mode", "0")

    def tearDown(self):
        self.env.stop()
        providers.set_provider(None)


class GraphProviderTests(Base):
    def test_token_cached_and_sent_query(self):
        g = FakeGraph(sent=[msg("m1", "c1", MB, [("Anna Becker", "Anna@Becker.de")], "Angebot", 25)])
        out = g.sent(MB, time.time() - 60 * 86400, time.time() - 21 * 86400)
        g.sent(MB, time.time() - 60 * 86400, time.time() - 21 * 86400)
        self.assertEqual(sum(1 for c in g.calls if "login.microsoftonline.com/t/" in c[1]), 1)
        url = g.calls[1][1]
        self.assertIn("/users/chef%40unitpool.de/mailFolders('sentitems')/messages", url)
        self.assertIn("sentDateTime%20ge%20", url)
        self.assertEqual(out[0]["direction"], "out")
        self.assertEqual(out[0]["to"], [("Anna Becker", "anna@becker.de")])

    def test_thread_drops_drafts_sorts_and_flags_auto(self):
        t = [msg("b", "c1", "anna@becker.de", [("", MB)], "Automatische Antwort: Angebot", 20, "in"),
             msg("a", "c1", MB, [("", "anna@becker.de")], "Angebot", 25),
             dict(msg("d", "c1", MB, [], "Entwurf", 1), isDraft=True)]
        out = FakeGraph(threads={"c1": t}).thread(MB, "c1")
        self.assertEqual([m["id"] for m in out], ["a", "b"])
        self.assertTrue(out[1]["auto"])
        self.assertEqual(out[1]["direction"], "in")

    def test_send_reply_sets_recipients_and_keeps_quote(self):
        g = FakeGraph()
        g.send_reply(MB, "m1", {"to": [("Anna", "anna@becker.de")], "subject": "Erinnerung: Angebot",
                                "html": "<html><body><p>Guten Tag Anna,</p></body></html>", "plain": ""})
        methods = [(c[0], c[1].split("/v1.0")[-1]) for c in g.calls if "graph.microsoft.com" in c[1]]
        self.assertEqual(methods, [("POST", "/users/chef%40unitpool.de/messages/m1/createReply"),
                                   ("PATCH", "/users/chef%40unitpool.de/messages/draft1"),
                                   ("POST", "/users/chef%40unitpool.de/messages/draft1/send")])
        patch = g.calls[2][2]
        self.assertEqual(patch["toRecipients"][0]["emailAddress"]["address"], "anna@becker.de")
        html = patch["body"]["content"]
        self.assertLess(html.index("Guten Tag Anna"), html.index("Zitat der Originalmail"))

    def test_finder_with_graph_data(self):
        sent = [msg("m1", "c1", MB, [("Anna Becker", "anna@becker.de")], "Angebot Halle 3", 25),
                msg("m2", "c2", MB, [("Tom", "tom@krueger.de")], "Rechnung", 24),
                msg("m3", "c3", MB, [("Kollege", "kollege@unitpool.de")], "Intern", 23)]
        threads = {"c1": [sent[0]], "c2": [sent[1], msg("r2", "c2", "tom@krueger.de", [("", MB)], "AW: Rechnung", 20, "in")],
                   "c3": [sent[2]]}
        g = FakeGraph(sent, threads)
        tpl = db.one("SELECT id FROM templates WHERE name='Erinnerung keine Antwort'")
        r = engine.save_routine({"name": "R", "template_id": tpl["id"], "mode": "review"}, self.admin)
        r = engine.approve_routine(r["id"], self.admin)
        hits, skipped = engine.find_no_reply(r, provider=g)
        self.assertEqual([h["to"][0][1] for h in hits], ["anna@becker.de"])
        self.assertEqual({s["reason"] for s in skipped}, {"hat geantwortet", "nur interne Empfänger"})
        run = engine.run_routine(r["id"], "Test", provider=g)
        oid = db.one("SELECT id FROM outbox WHERE run_id=?", (run["id"],))["id"]
        res = engine.deliver(oid, self.admin, provider=g)
        self.assertEqual(res["status"], "sent")
        self.assertTrue(any(c[1].endswith("/messages/m1/createReply") for c in g.calls))

    def test_403_gives_exchange_hint(self):
        err = urllib.error.HTTPError("https://graph", 403, "Forbidden", {}, io.BytesIO(b'{"error":"denied"}'))
        g = providers.GraphProvider()
        g._token, g._exp = "tok", time.time() + 3600
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(providers.ProviderError) as cm:
                g.probe(MB)
        self.assertIn("Exchange-Rollenzuweisung", str(cm.exception))

    def test_merge_reply(self):
        out = providers.merge_reply("<html><body><p>Neu</p></body></html>", "<html><body class=x><p>Alt</p></body></html>")
        self.assertTrue(out.index("Neu") < out.index("Alt"))
        self.assertEqual(providers.merge_reply("<p>Neu</p>", ""), "<p>Neu</p>")


class EnvFileTests(unittest.TestCase):
    def test_env_file_does_not_override(self):
        p = os.path.join(tempfile.mkdtemp(), ".env")
        with open(p, "w", encoding="utf-8") as f:
            f.write('# Kommentar\nUNITPOOL_TEST_A="aus datei"\nUNITPOOL_TEST_B=b\n')
        with mock.patch.dict(os.environ, {"UNITPOOL_TEST_B": "schon gesetzt"}):
            config.load_env_file(p)
            self.assertEqual(os.environ["UNITPOOL_TEST_A"], "aus datei")
            self.assertEqual(os.environ["UNITPOOL_TEST_B"], "schon gesetzt")
        os.environ.pop("UNITPOOL_TEST_A", None)


if __name__ == "__main__":
    unittest.main()
