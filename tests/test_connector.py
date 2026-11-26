"""Konnektor für die Claude-App: Entdeckung, Registrierung, Anmeldung mit Zugangs-ID, PKCE, Token, /mcp."""
import base64
import hashlib
import http.client
import json
import os
import secrets
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlencode, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, compose, connector, db, engine, providers, web  # noqa: E402

CB = "https://claude.ai/api/mcp/auth_callback"


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        db.init(os.path.join(self.tmp, "c.db"))
        compose.seed_templates()
        providers.set_provider(providers.DemoProvider())
        engine._running.clear()
        auth._fails.clear()
        self.admin = auth.create_user("Chef Admin", "chef@unitpool.de", "sicheres-passwort-1", "admin")
        self.staff, self.aid = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.srv = web.make_server("127.0.0.1", 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    # ---------------------------------------------------------------- Hilfen
    def req(self, method, path, body=None, headers=None, form=False):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        hdr = dict(headers or {})
        data = None
        if body is not None:
            if form:
                data = urlencode(body).encode()
                hdr["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                data = json.dumps(body).encode()
                hdr["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=hdr)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            js = json.loads(raw) if raw and (r.getheader("Content-Type") or "").startswith("application/json") else None
        except ValueError:
            js = None
        return r.status, dict(r.getheaders()), js, raw

    def register(self, uris=(CB,)):
        st, _, js, _ = self.req("POST", "/oauth/register", {"client_name": "Claude", "redirect_uris": list(uris)})
        self.assertEqual(st, 201, js)
        return js["client_id"]

    def pkce(self):
        ver = secrets.token_urlsafe(48)
        ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).decode().rstrip("=")
        return ver, ch

    def authorize(self, cid, ch, access_id, redirect=CB, decision="allow"):
        params = {"client_id": cid, "redirect_uri": redirect, "response_type": "code", "code_challenge": ch,
                  "code_challenge_method": "S256", "state": "xyz", "scope": "unitpool"}
        st, _, _, raw = self.req("GET", "/oauth/authorize?" + urlencode(params))
        self.assertEqual(st, 200)
        self.assertIn("Zugangs-ID".encode(), raw)
        params.update(access_id=access_id, decision=decision)
        return self.req("POST", "/oauth/authorize", params, form=True)

    def connect(self, access_id=None):
        cid = self.register()
        ver, ch = self.pkce()
        st, hdr, _, _ = self.authorize(cid, ch, access_id or self.aid)
        self.assertEqual(st, 302)
        q = parse_qs(urlparse(hdr["Location"]).query)
        self.assertEqual(q["state"], ["xyz"])
        st, _, tok, _ = self.req("POST", "/oauth/token", {"grant_type": "authorization_code", "code": q["code"][0],
                                                          "redirect_uri": CB, "client_id": cid, "code_verifier": ver}, form=True)
        self.assertEqual(st, 200, tok)
        return cid, tok

    def mcp(self, token, msg):
        return self.req("POST", "/mcp", msg, headers={"Authorization": "Bearer " + token})

    # ---------------------------------------------------------------- Tests
    def test_discovery_and_401(self):
        st, hdr, js, _ = self.req("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(st, 401)
        self.assertIn('resource_metadata="http://127.0.0.1:%d/.well-known/oauth-protected-resource"' % self.port, hdr["WWW-Authenticate"])
        st, _, pr, _ = self.req("GET", "/.well-known/oauth-protected-resource")
        self.assertEqual(pr["resource"], "http://127.0.0.1:%d/mcp" % self.port)
        st, _, md, _ = self.req("GET", "/.well-known/oauth-authorization-server")
        self.assertEqual(md["code_challenge_methods_supported"], ["S256"])
        self.assertIn("registration_endpoint", md)
        self.assertNotIn("client_id_metadata_document_supported", md)

    def test_public_url_from_env(self):
        os.environ["UNITPOOL_PUBLIC_URL"] = "https://mail.unitpool.de/"
        try:
            _, _, pr, _ = self.req("GET", "/.well-known/oauth-protected-resource")
            self.assertEqual(pr["resource"], "https://mail.unitpool.de/mcp")
        finally:
            del os.environ["UNITPOOL_PUBLIC_URL"]

    def test_register_only_allowed_redirects(self):
        st, _, js, _ = self.req("POST", "/oauth/register", {"redirect_uris": ["https://boese.example/cb"]})
        self.assertEqual(st, 400)
        self.assertEqual(js["error"], "invalid_redirect_uri")
        self.register(["http://localhost:3118/callback"])

    def test_full_flow_tools_and_rights(self):
        _, tok = self.connect()
        st, _, js, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                                      "params": {"protocolVersion": "2025-11-25"}})
        self.assertEqual(st, 200)
        self.assertEqual(js["result"]["protocolVersion"], "2025-11-25")
        st, _, _, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(st, 202)
        _, _, js, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in js["result"]["tools"]}
        self.assertIn("routine_bauen", names)
        self.assertIn("uebersicht", names)
        _, _, js, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                                     "params": {"name": "uebersicht", "arguments": {}}})
        self.assertFalse(js["result"]["isError"], js)
        self.assertIn("Aktive Routinen", js["result"]["content"][0]["text"])
        # Mitarbeiter darf den Not-Aus nicht: dieselben Rechte wie in der Software
        _, _, js, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                                     "params": {"name": "not_aus", "arguments": {"an": True}}})
        self.assertTrue(js["result"]["isError"])
        self.assertEqual(db.setting("kill_switch"), "0")

    def test_routine_built_via_connector_cannot_be_approved(self):
        _, tok = self.connect()
        tpl = db.one("SELECT name FROM templates ORDER BY id LIMIT 1")["name"]
        _, _, js, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "routine_bauen", "arguments": {"name": "Zwischenstand", "wann": {"art": "einmalig", "am": "2030-01-07 09:00"},
                                                   "wen": {"art": "adressen", "adressen": ["a@example.org"]},
                                                   "stufen": [{"nach_tagen": 0, "vorlage": tpl}]}}})
        self.assertIn("NICHT freigegeben", js["result"]["content"][0]["text"], js)
        r = db.one("SELECT id, status FROM routines ORDER BY id DESC LIMIT 1")
        self.assertEqual(r["status"], "proposed")
        handler = type("H", (), {"headers": {}, "client_address": ("127.0.0.1", 0)})()
        call = web.internal_call(handler, auth.public(db.one("SELECT * FROM users WHERE id=?", (self.staff["id"],))))
        with self.assertRaises(Exception) as cm:
            call("POST", "/api/routines/%d/approve" % r["id"])
        self.assertIn("nur in der Software", str(cm.exception))
        self.assertEqual(db.one("SELECT status FROM routines WHERE id=?", (r["id"],))["status"], "proposed")

    def test_pkce_and_code_single_use(self):
        cid = self.register()
        ver, ch = self.pkce()
        _, hdr, _, _ = self.authorize(cid, ch, self.aid)
        code = parse_qs(urlparse(hdr["Location"]).query)["code"][0]
        base = {"grant_type": "authorization_code", "code": code, "redirect_uri": CB, "client_id": cid}
        st, _, js, _ = self.req("POST", "/oauth/token", dict(base, code_verifier="x" * 50), form=True)
        self.assertEqual((st, js["error"]), (400, "invalid_grant"))
        st, _, js, _ = self.req("POST", "/oauth/token", dict(base, code_verifier=ver), form=True)
        self.assertEqual((st, js["error"]), (400, "invalid_grant"))   # Code war schon verbraucht

    def test_wrong_access_id_and_deny(self):
        cid = self.register()
        _, ch = self.pkce()
        st, _, _, raw = self.authorize(cid, ch, "UP-AAAA-BBBB-CCCC-DDDD")
        self.assertEqual(st, 200)
        self.assertIn("ungültig".encode(), raw)
        st, hdr, _, _ = self.authorize(cid, ch, "", decision="deny")
        self.assertEqual(st, 302)
        self.assertIn("error=access_denied", hdr["Location"])

    def test_bad_redirect_is_shown_not_followed(self):
        cid = self.register()
        _, ch = self.pkce()
        st, hdr, _, raw = self.req("GET", "/oauth/authorize?" + urlencode({
            "client_id": cid, "redirect_uri": "https://boese.example/cb", "response_type": "code",
            "code_challenge": ch, "code_challenge_method": "S256"}))
        self.assertEqual(st, 400)
        self.assertNotIn("Location", hdr)

    def test_localhost_port_ignored(self):
        cid = self.register(["http://localhost:3118/callback"])
        ver, ch = self.pkce()
        st, hdr, _, _ = self.authorize(cid, ch, self.aid, redirect="http://localhost:5555/callback")
        self.assertEqual(st, 302)
        self.assertTrue(hdr["Location"].startswith("http://localhost:5555/callback?"))

    def test_refresh_rotates_and_revoke(self):
        cid, tok = self.connect()
        st, _, new, _ = self.req("POST", "/oauth/token", {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                                          "client_id": cid}, form=True)
        self.assertEqual(st, 200)
        self.assertNotEqual(new["refresh_token"], tok["refresh_token"])
        st, _, js, _ = self.req("POST", "/oauth/token", {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                                         "client_id": cid}, form=True)
        self.assertEqual((st, js["error"]), (400, "invalid_grant"))
        user = auth.public(db.one("SELECT * FROM users WHERE id=?", (self.staff["id"],)))
        grants = connector.grants_of(user)
        self.assertEqual(len(grants), 1)
        connector.revoke_grant(user, grants[0]["id"])
        st, hdr, _, _ = self.mcp(new["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(st, 401)
        self.assertIn('error="invalid_token"', hdr["WWW-Authenticate"])

    def test_blocked_user_loses_access(self):
        _, tok = self.connect()
        db.x("UPDATE users SET active=0 WHERE id=?", (self.staff["id"],))
        st, _, _, _ = self.mcp(tok["access_token"], {"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(st, 401)

    def test_foreign_origin_rejected(self):
        _, tok = self.connect()
        st, _, _, _ = self.req("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"},
                               headers={"Authorization": "Bearer " + tok["access_token"], "Origin": "https://boese.example"})
        self.assertEqual(st, 403)

    def test_api_key_works_on_mcp(self):
        key = auth.create_api_key(self.admin, "Code")["key"]
        st, _, js, _ = self.mcp(key, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(st, 200)
        self.assertTrue(js["result"]["tools"])


if __name__ == "__main__":
    unittest.main()
