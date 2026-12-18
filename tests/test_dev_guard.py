"""Wächter: An der Software (Code, Oberfläche, Design) baut nur der Entwickler, über das Git-Repo.

Aus der laufenden Software heraus darf das niemand: kein Admin, kein Mitarbeiter und kein Claude (Chat, MCP).
Diese Tests schlagen an, sobald jemand einen Weg dafür einbaut."""
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, mcp_server, web  # noqa: E402
from test_core import WebTests  # noqa: E402

# Jedes neue Claude-Werkzeug muss hier bewusst eingetragen werden.
AGENT_TOOLS = {"team", "kalender_anzeigen", "termin_aus_satz", "termin_anlegen", "termin_aendern", "freie_zeit_finden",
               "abgleich_mit_kollege", "chat_nachricht", "kandidaten_suchen", "kandidat_anzeigen", "kandidat_anlegen",
               "auftraege_anzeigen", "passende_kandidaten", "kandidat_phase_setzen", "recruiting_notiz", "mail_lagebild",
               "routine_bauen", "routinen_anzeigen", "vorlagen_anzeigen", "claude_aufgaben", "claude_entwurf",
               "claude_aufgabe_ueberspringen", "mein_tag", "posteingang", "mail_lesen", "mail_aktion",
               "werkstatt_bausteine", "skript_probelauf", "skript_speichern", "skript_lesen"}
FORBIDDEN_WORDS = ("code", "datei_schreiben", "design", "css", "static", "deploy", "shell", "befehl", "update_software")


class DevOnlyGuard(unittest.TestCase):
    def test_no_route_writes_the_software(self):
        for method, rx, role, fn in web.ROUTES:
            if method != "GET":
                self.assertNotIn("static", rx.pattern, "%s %s würde die Oberfläche ändern" % (method, rx.pattern))

    def test_claude_tools_cannot_change_software(self):
        names = {t["name"] for t in agent.TOOLS}
        self.assertEqual(names, AGENT_TOOLS, "Neues Claude-Werkzeug: bewusst prüfen und hier eintragen")
        mcp_names = {t[0] for t in mcp_server.TOOLS}
        for n in names | mcp_names:
            for w in FORBIDDEN_WORDS:
                self.assertNotIn(w, n.lower(), "Werkzeug %s sieht nach Software-Änderung aus" % n)


class StaticReadOnly(WebTests):
    def test_flow(self):
        for path in ("/static/../web.py", "/static/..%2fweb.py", "/static/%2e%2e/auth.py"):
            req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path))
            try:
                with urllib.request.urlopen(req) as r:
                    self.assertNotIn(b"def ", r.read(), path)            # niemals Server-Code ausliefern
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404, path)
                e.close()
        for method in ("PUT", "POST", "DELETE"):
            req = urllib.request.Request("http://127.0.0.1:%d/static/core.js" % self.port, data=b"x", method=method)
            req.add_header("X-Requested-With", "unitpool")
            try:
                urllib.request.urlopen(req).close()
                self.fail("%s auf eine Oberflächen-Datei darf nicht gehen" % method)
            except urllib.error.HTTPError as e:
                self.assertIn(e.code, (400, 401, 404, 405), method)   # abgelehnt, egal in welcher Stufe
                e.close()


del WebTests

if __name__ == "__main__":
    unittest.main()
