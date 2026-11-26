import json
import os
import sys
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, auth, db, recruit  # noqa: E402
from test_core import PW, Base, WebTests  # noqa: E402


class RecruitTests(Base):
    def setUp(self):
        super().setUp()
        self.lisa, _ = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.ben, _ = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)
        self.co = recruit.save_company(self.lisa, {"name": "Müller Steuerberatung GmbH", "city": "Köln", "industry": "Steuerberatung"})
        self.job = recruit.save_job(self.lisa, {"company_id": self.co["id"], "title": "Steuerfachangestellte (m/w/d)", "city": "Köln",
                                                "skills": "DATEV, Lohnbuchhaltung", "salary_max": "55.000", "fee_percent": "25"})
        self.anne = recruit.save_candidate(self.lisa, {"first_name": "Anne", "last_name": "Meier", "email": "anne@web.de", "phone": "0170 1234567",
                                                       "city": "Köln", "position": "Steuerfachangestellte", "skills": "DATEV, Lohnbuchhaltung, datev, Englisch",
                                                       "salary": "52000", "source": "LinkedIn"})

    def test_candidate_basics_and_duplicates(self):
        self.assertEqual(self.anne["skills"], "DATEV, Lohnbuchhaltung, Englisch")      # doppelter Skill entfernt
        self.assertEqual(self.job["salary_max"], 55000)
        with self.assertRaises(recruit.RecruitError) as e:
            recruit.save_candidate(self.lisa, {"first_name": "A.", "last_name": "Andere", "email": "ANNE@web.de"})
        self.assertEqual(e.exception.code, 409)
        with self.assertRaises(recruit.RecruitError):
            recruit.save_candidate(self.lisa, {"last_name": "Neu", "phone": "+49 170 123 4567"})     # gleiche Nummer
        c = recruit.save_candidate(self.lisa, {"last_name": "Neu", "phone": "+49 170 123 4567"}, force=True)
        self.assertTrue(c["id"])
        with self.assertRaises(recruit.RecruitError):
            recruit.save_candidate(self.ben, {"last_name": "X"})                           # Leser
        with self.assertRaises(recruit.RecruitError):
            recruit.save_candidate(self.lisa, {"first_name": "Ohne"})                     # Nachname fehlt

    def test_search(self):
        recruit.save_candidate(self.lisa, {"last_name": "Schmidt", "city": "Berlin", "skills": "SAP", "status": "archiv"})
        self.assertEqual([c["id"] for c in recruit.search_candidates("datev")], [self.anne["id"]])
        self.assertEqual(recruit.search_candidates(skill="lohn")[0]["id"], self.anne["id"])
        self.assertEqual(recruit.search_candidates(), [x for x in recruit.search_candidates() if x["status"] != "archiv"])   # Archiv ausgeblendet
        self.assertEqual(len(recruit.search_candidates(status="archiv")), 1)
        self.assertEqual(recruit.search_candidates("anne köln")[0]["name"], "Anne Meier")

    def test_pipeline_matching_and_log(self):
        m = recruit.matches(self.job["id"])
        self.assertEqual(m[0]["id"], self.anne["id"])
        self.assertIn("datev", m[0]["skills_hit"])
        recruit.set_stage(self.lisa, self.job["id"], self.anne["id"], "identifiziert")
        self.assertEqual(recruit.matches(self.job["id"]), [])                             # schon in der Pipeline
        recruit.set_stage(self.lisa, self.job["id"], self.anne["id"], "interview", "Termin Freitag")
        recruit.set_stage(self.lisa, self.job["id"], self.anne["id"], "platziert")
        self.assertEqual(recruit.get_candidate(self.anne["id"])["status"], "platziert")
        texts = [a["text"] for a in recruit.activities("kandidat", self.anne["id"])]
        self.assertTrue(any("Interview" in t and "Termin Freitag" in t for t in texts))
        self.assertEqual(recruit.overview()["stats"]["placed_month"], 1)
        with self.assertRaises(recruit.RecruitError):
            recruit.set_stage(self.lisa, self.job["id"], self.anne["id"], "erfunden")

    def test_delete_rules_and_export(self):
        f = recruit.upload(self.lisa, "kandidat", self.anne["id"], "Lebenslauf Anne.pdf", b"%PDF-1.4")
        stored = db.one("SELECT stored FROM rc_files WHERE id=?", (f["id"],))["stored"]
        export = json.loads(recruit.export_candidate(self.anne["id"]))
        self.assertEqual(export["email"], "anne@web.de")
        self.assertEqual(export["files"][0]["name"], "Lebenslauf Anne.pdf")
        with self.assertRaises(recruit.RecruitError):
            recruit.delete_candidate(self.lisa, self.anne["id"])                          # nur Admin
        with self.assertRaises(recruit.RecruitError):
            recruit.delete_company(self.admin, self.co["id"])                             # hat noch Aufträge
        recruit.delete_candidate(self.admin, self.anne["id"])
        self.assertFalse(os.path.exists(os.path.join(recruit.files_dir(), stored)))      # Datei weg
        self.assertIsNone(db.one("SELECT id FROM rc_activities WHERE entity='kandidat' AND entity_id=?", (self.anne["id"],)))
        self.assertNotIn("Anne", str(db.q("SELECT detail FROM audit WHERE action LIKE 'Kandidat gelöscht%'")))   # kein Name im Protokoll

    def test_agent_tools(self):
        out = agent.run(self.lisa, "kandidaten_suchen", {"skill": "DATEV"})
        self.assertIn("Anne Meier", out)
        out = agent.run(self.lisa, "kandidat_anlegen", {"vorname": "Tom", "nachname": "Berg", "skills": "SAP FI", "quelle": "XING"})
        self.assertIn("angelegt", out)
        self.assertIn("schon vorhanden", agent.run(self.lisa, "kandidat_anlegen", {"vorname": "Anne", "nachname": "Meier"}))
        self.assertIn("Anne Meier", agent.run(self.lisa, "passende_kandidaten", {"auftrag_id": self.job["id"]}))
        self.assertIn("Interview", agent.run(self.lisa, "kandidat_phase_setzen", {"auftrag_id": self.job["id"], "kandidat_id": self.anne["id"], "phase": "interview"}))
        self.assertIn("Eingetragen", agent.run(self.lisa, "recruiting_notiz", {"bereich": "kandidat", "id": self.anne["id"], "art": "anruf", "text": "Will wechseln"}))
        self.assertIn("Steuerfachangestellte", agent.run(self.lisa, "kandidat_anzeigen", {"kandidat_id": self.anne["id"]}))
        self.assertIn("Fehler", agent.run(self.ben, "kandidat_anlegen", {"nachname": "X"}))


class RecruitWebTests(WebTests):
    def test_flow(self):
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        code, co = self.call("POST", "/api/rc/companies", {"name": "Kunde A"})
        self.assertEqual(code, 200, co)
        self.assertEqual(self.call("POST", "/api/rc/companies", {"name": "kunde a"})[0], 409)
        code, k = self.call("POST", "/api/rc/contacts", {"company_id": co["id"], "name": "Maria Schulz", "email": "m@a.de"})
        self.assertEqual(code, 200, k)
        code, job = self.call("POST", "/api/rc/jobs", {"company_id": co["id"], "contact_id": k["id"], "title": "Buchhalter", "skills": "DATEV"})
        self.assertEqual((code, job["contact"]), (200, "Maria Schulz"))
        code, c = self.call("POST", "/api/rc/candidates", {"last_name": "Meier", "skills": "DATEV"})
        self.assertEqual(code, 200, c)
        self.assertEqual(self.call("POST", "/api/rc/candidates", {"last_name": "Meier", "email": ""})[0], 200)   # gleicher Nachname allein ist keine Dublette
        code, p = self.call("POST", "/api/rc/jobs/%d/pipeline" % job["id"], {"candidate_id": c["id"], "stage": "vorgestellt"})
        self.assertEqual(code, 200, p)
        code, d = self.call("GET", "/api/rc/jobs/%d" % job["id"])
        self.assertEqual(d["pipeline"][0]["stage"], "vorgestellt")
        self.assertIn(c["id"], [x["id"] for x in self.call("GET", "/api/rc/search?q=meier")[1]["candidates"]])   # zwei Meier, Reihenfolge egal
        # Upload und Download (immer als Anhang)
        req = urllib.request.Request("http://127.0.0.1:%d/api/rc/files/kandidat/%d" % (self.port, c["id"]), data=b"<html>cv</html>", method="POST")
        for kk, v in {"X-Requested-With": "unitpool", "Content-Type": "application/octet-stream", "X-Filename": "cv.html", "Cookie": self.cookie}.items():
            req.add_header(kk, v)
        with urllib.request.urlopen(req) as r:
            f = json.loads(r.read())
        req = urllib.request.Request("http://127.0.0.1:%d/api/rc/files/%d" % (self.port, f["id"]))
        req.add_header("Cookie", self.cookie)
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.headers["Content-Type"], "application/octet-stream")
        req = urllib.request.Request("http://127.0.0.1:%d/api/rc/candidates/%d/export" % (self.port, c["id"]))
        req.add_header("Cookie", self.cookie)
        with urllib.request.urlopen(req) as r:
            self.assertTrue(r.headers["Content-Disposition"].startswith("attachment"))
            self.assertEqual(json.loads(r.read())["last_name"], "Meier")
        # Leser darf lesen, nicht ändern, nicht löschen
        _, aid = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)
        self.cookie = ""
        self.call("POST", "/api/login/id", {"access_id": aid})
        self.assertEqual(self.call("GET", "/api/rc/candidates")[0], 200)
        self.assertEqual(self.call("POST", "/api/rc/candidates", {"last_name": "X"})[0], 403)
        self.assertEqual(self.call("DELETE", "/api/rc/candidates/%d" % c["id"])[0], 403)


del WebTests

if __name__ == "__main__":
    unittest.main()
