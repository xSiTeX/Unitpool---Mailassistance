"""Werkstatt: Routinen als Skripte. Sandbox (nichts außer Bausteinen erreichbar, Grenzen), Probelauf ohne Folgen,
Speichern nur als „nicht freigegeben“ mit Fassungen, echter Lauf über Freigabe/Entwurf, Schutzregeln (gesperrte Kandidaten,
schon geschrieben, Tageslimit, Not-Aus), Ereignisse und die Claude-Werkzeuge."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import agent, auth, db, engine, plans, providers, recruit, werkstatt  # noqa: E402
from test_core import Base  # noqa: E402

MB = "berater@unitpool.de"
D = 86400


class SandboxTests(unittest.TestCase):
    def run_src(self, src, **nat):
        interp = werkstatt.Interp(dict(werkstatt.builtins(), **nat), steps=20000, seconds=3)
        interp.run(werkstatt.parse(src))
        return interp

    def fails(self, src, text=None):
        with self.assertRaises(werkstatt.ScriptError) as cm:
            self.run_src(src)
        if text:
            self.assertIn(text, str(cm.exception))
        return cm.exception

    def test_syntax_errors_in_german(self):
        self.assertEqual(self.fails("if 1 > 0\n    x = 1", "Doppelpunkt").line, 1)
        self.fails("x = (1 + 2", "Klammer")
        self.fails("x = 'abc", "nicht geschlossen")
        self.assertEqual(self.fails("x = 1\nx = 1 +", "Ungültige Schreibweise").line, 2)

    def test_python_basics(self):
        i = self.run_src('''
def fak(n):
    return 1 if n < 2 else n * fak(n - 1)
xs = [x * 2 for x in range(5) if x != 2]
d = {k: len(k) for k in ["ab", "c"]}
s = 0
for i, x in enumerate(xs):
    if x > 6:
        break
    s += x
w = 0
while w < 3:
    w += 1
print(fak(5), xs, d, s, w, f"{2/3:.2f}", "%s/%d" % ("a", 2), sorted(["b", "a"]), max([1, 4], key=lambda v: -v))
print("A,B".lower().split(","), " x ".strip(), ", ".join(["a", "b"]))
''')
        self.assertEqual(i.output[0], "120 [0, 2, 6, 8] {'ab': 2, 'c': 1} 8 3 0.67 a/2 ['a', 'b'] 1")
        self.assertEqual(i.output[1], "['a', 'b'] x a, b")

    def test_escapes_are_blocked(self):
        for src in ["import os", "from os import system", "().__class__.__bases__", "x.__dict__", "_x = 1", "def _f():\n    pass",
                    "class A:\n    pass", "try:\n    x = 1\nexcept:\n    pass", "with open('a') as f:\n    pass", "global x",
                    "del x", "raise Exception()", "{1, 2}", "f(*a)", "lambda *a: a", "(y := 2)"]:
            with self.assertRaises(werkstatt.ScriptError, msg=src):
                werkstatt.parse(src)
        for src in ["open('x')", "eval('1')", "exec('1')", "__import__('os')", "getattr(1, 'real')", "type(1)", "globals()",
                    "'{0.__class__}'.format(1)", "[].__len__()", "'a'.encode()", "print.fn"]:
            self.assertRaises(werkstatt.ScriptError, self.run_src, src)

    def test_limits(self):
        self.fails("while True:\n    pass", "zu lange")
        self.fails("x = 'a' * 10**8", "zu groß")
        self.fails("x = list(range(10**7))", "range zu groß")
        self.fails("x = [i for i in range(5000)]\nx.append(1)", "Liste zu lang")
        self.fails("def f(n):\n    return f(n + 1)\nf(0)", "verschachtelt")
        self.fails("x = 2 ** 10000", "Potenz")
        e = self.fails("a = 1\nb = 'x' + a", "passen nicht zusammen")
        self.assertEqual(e.line, 2)
        e = self.fails("kandidatn = 1\nprint(kandidat)")
        self.assertIn("Meintest du „kandidatn“", str(e))
        self.fails("len = 3", "Baustein")


class WerkstattTests(Base):
    def setUp(self):
        super().setUp()
        self.user, _ = auth.create_member("Berater Test", MB, "staff", self.admin, mailbox=MB)
        self.other, _ = auth.create_member("Lena Kraus", "lena@unitpool.de", "staff", self.admin, mailbox="lena@unitpool.de")
        co = recruit.save_company(self.admin, {"name": "MedTec GmbH", "city": "Frankfurt"})["id"]
        ct = recruit.save_contact(self.admin, {"company_id": co, "name": "Dr. Vogel", "email": "vogel@medtec.de"})["id"]
        self.job = recruit.save_job(self.admin, {"company_id": co, "contact_id": ct, "title": "Java Entwickler"})["id"]
        self.cand = {}
        for f, l, e, st in [("Sarah", "Fischer", "sarah@web.de", "aktiv"), ("Deniz", "Yilmaz", "deniz@web.de", "aktiv"),
                            ("Gesperrt", "Person", "nein@web.de", "gesperrt")]:
            self.cand[f] = recruit.save_candidate(self.admin, {"first_name": f, "last_name": l, "email": e, "status": st}, force=True)["id"]
            recruit.set_stage(self.admin, self.job, self.cand[f], "interview")
        db.x("UPDATE rc_pipeline SET updated=?", (db.now() - 5 * D,))

    SRC = '''for p in pipeline(phase="interview", seit_tagen=3):
    if mail(p, betreff=f"Zwischenstand {p.auftrag}", text=f"Ihr Gespräch bei {p.kunde} ist angekommen, wir melden uns."):
        melden(p.name)
'''

    def save(self, src=None, user=None, **kw):
        data = {"name": "Zwischenstand", "skript": src or self.SRC, "wann": {"art": "zeitplan", "tage": ["Mo"], "uhrzeit": "09:00"}}
        data.update(kw)
        return werkstatt.save(user or self.user, data, kw.get("rid"))

    def test_probelauf_does_nothing(self):
        before = (db.one("SELECT COUNT(*) AS n FROM outbox")["n"], db.one("SELECT COUNT(*) AS n FROM notifications")["n"])
        r = {"id": None, "params": werkstatt.normalize({"skript": self.SRC}), "mailbox": MB, "created_by": self.user["id"]}
        res = werkstatt.preview(r, self.user)
        self.assertTrue(res["ok"], res["fehler"])
        self.assertEqual(sorted(m["an"] for m in res["mails"]), ["deniz@web.de", "sarah@web.de"])
        self.assertIn("Nicht kontaktieren", res["uebersprungen"][0]["reason"])           # gesperrter Kandidat
        self.assertIn("Ihr Gespräch bei MedTec GmbH", res["mails"][0]["text"])
        self.assertTrue(res["mails"][0]["text"].startswith(("Guten Tag", "Sehr geehrte", "Hallo")))   # Anrede setzt die Software
        self.assertEqual(len(res["bericht"]), 2)
        self.assertEqual(before, (db.one("SELECT COUNT(*) AS n FROM outbox")["n"], db.one("SELECT COUNT(*) AS n FROM notifications")["n"]))

    def test_save_is_proposed_with_versions_and_staff_approves_own(self):
        r = self.save()
        self.assertEqual((r["kind"], r["status"]), ("skript", "proposed"))
        self.save(src=self.SRC + "print('neu')\n", rid=r["id"], notiz="Ausgabe")
        self.save(src=self.SRC + "print('neu')\n", rid=r["id"])                                  # unverändert: keine neue Fassung
        self.assertEqual(len(werkstatt.versions(r["id"])), 2)
        with self.assertRaises(engine.RoutineError):
            engine.run_routine(r["id"])                                                         # läuft nicht ohne Freigabe
        with self.assertRaises(engine.RoutineError):
            engine.approve_routine(r["id"], self.other)                                         # fremdes Skript
        a = engine.approve_routine(r["id"], self.user)                                          # Mitarbeiter gibt eigenes frei
        self.assertEqual(a["status"], "active")
        with self.assertRaises(PermissionError):
            werkstatt.get(self.other, r["id"])
        with self.assertRaises(engine.RoutineError):
            self.save(user=self.user, mode="auto")                                               # selbst senden nur Admin
        viewer, _ = auth.create_member("Leser", "leser@unitpool.de", "viewer", self.admin)
        with self.assertRaises(engine.RoutineError):
            self.save(user=viewer)

    def test_real_run_queues_for_approval_once(self):
        sent_before = db.one("SELECT COUNT(*) AS n FROM demo_messages WHERE direction='out'")["n"]
        r = self.save()
        engine.approve_routine(r["id"], self.user)
        run = engine.run_routine(r["id"], "Test")
        self.assertEqual(run["status"], "done", run["error"])
        rows = db.q("SELECT * FROM outbox WHERE routine_id=?", (r["id"],))
        self.assertEqual(sorted((o["to_label"], o["status"]) for o in rows), [("deniz@web.de", "pending"), ("sarah@web.de", "pending")])
        self.assertTrue(db.one("SELECT * FROM notifications WHERE user_id=? AND title LIKE 'Bericht%'", (self.user["id"],)))
        engine.run_routine(r["id"], "Test")                                                     # zweiter Lauf: schon geschrieben
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=?", (r["id"],))["n"], 2)
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM demo_messages WHERE direction='out'")["n"], sent_before)   # nichts verschickt

    def test_draft_mode_and_claude_text(self):
        src = '''for p in pipeline(phase="interview"):
    mail_claude(p, "kurz zum Stand nachfragen", betreff="Ihr Interview")
mail("vogel@medtec.de", betreff="Wochenstand", text="anbei der Stand der Woche.")
'''
        r = self.save(src=src, mode="draft")
        engine.approve_routine(r["id"], self.user)
        engine.run_routine(r["id"])
        rows = {o["to_label"]: o for o in db.q("SELECT * FROM outbox WHERE routine_id=?", (r["id"],))}
        self.assertEqual(rows["vogel@medtec.de"]["status"], "draft")
        self.assertEqual(rows["sarah@web.de"]["status"], "claude")
        out = agent.run(self.user, "claude_entwurf", {"aufgabe_id": rows["sarah@web.de"]["id"], "text": "wie war Ihr Gespräch bei MedTec?"})
        self.assertIn("Entwurf", out)
        self.assertEqual(db.one("SELECT subject FROM outbox WHERE id=?", (rows["sarah@web.de"]["id"],))["subject"], "Ihr Interview")

    def test_error_means_nothing_happens(self):
        r = self.save(src='mail("sarah@web.de", betreff="A", text="Hallo zusammen")\nx = 1 / 0\n')
        engine.approve_routine(r["id"], self.user)
        run = engine.run_routine(r["id"])
        self.assertEqual(run["status"], "error")
        self.assertIn("Zeile 2", run["error"])
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=?", (r["id"],))["n"], 0)
        self.assertTrue(db.one("SELECT * FROM notifications WHERE user_id=? AND title LIKE '%Fehler%'", (self.user["id"],)))

    def test_limits_and_kill_switch(self):
        src = 'for i in range(30):\n    mail(f"k{i}@web.de", betreff="Info", text="eine kurze Info für Sie.")\n'
        r = self.save(src=src, pro_lauf=5)
        engine.approve_routine(r["id"], self.user)
        engine.run_routine(r["id"])
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=?", (r["id"],))["n"], 5)
        db.set_setting("kill_switch", "1")
        run = engine.run_routine(r["id"])
        self.assertEqual(run["status"], "stopped")
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=?", (r["id"],))["n"], 5)

    def test_event_runs_script_with_info(self):
        src = 'if ereignis and ereignis.art == "phase":\n    k = [p for p in pipeline() if p.kandidat_id == ereignis.kandidat_id][0]\n' \
              '    mail(k, betreff="Glückwunsch zum Angebot", text="herzlichen Glückwunsch zum Angebot!")\n'
        r = self.save(src=src, wann={"art": "ereignis", "ereignis": "phase", "phase": "angebot"})
        a = engine.approve_routine(r["id"], self.user)
        self.assertIsNone(a["next_run"])                                                        # läuft nur beim Ereignis
        recruit.set_stage(self.admin, self.job, self.cand["Deniz"], "abgesagt")                    # andere Phase: nichts
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM outbox WHERE routine_id=?", (r["id"],))["n"], 0)
        recruit.set_stage(self.admin, self.job, self.cand["Sarah"], "angebot")
        rows = db.q("SELECT to_label FROM outbox WHERE routine_id=?", (r["id"],))
        self.assertEqual([o["to_label"] for o in rows], ["sarah@web.de"])

    def test_reads_mailbox(self):
        providers.demo_add(MB, "c1", "out", MB, "Berater", [("Dr. Vogel", "vogel@medtec.de")], "Profil Sarah", db.now() - 6 * D)
        providers.demo_add(MB, "c2", "out", MB, "Berater", [("Kunde B", "b@kunde.de")], "Profil Deniz", db.now() - 6 * D)
        providers.demo_add(MB, "c2", "in", "b@kunde.de", "Kunde B", [("", MB)], "AW: Profil Deniz", db.now() - 5 * D)
        src = 'for m in gesendet(tage=10):\n    if not antwort_da(m):\n        mail(m.an, antwort_auf=m, text="kurze Nachfrage zu meiner Mail.")\n'
        r = {"id": None, "params": werkstatt.normalize({"skript": src}), "mailbox": MB, "created_by": self.user["id"]}
        res = werkstatt.preview(r, self.user)
        self.assertTrue(res["ok"], res["fehler"])
        self.assertEqual([(m["an"], m["betreff"], m["antwort"]) for m in res["mails"]], [("vogel@medtec.de", "AW: Profil Sarah", True)])

    def test_claude_tools(self):
        ref = agent.run(self.user, "werkstatt_bausteine", {})
        self.assertIn("pipeline(", ref)
        self.assertIn("mail_claude(", ref)
        out = agent.run(self.user, "skript_probelauf", {"skript": self.SRC})
        self.assertTrue(out.startswith("OK: 2 Mail(s)"), out)
        self.assertNotIn("wir melden uns. Viele Grüße", out[:60])
        self.assertTrue(agent.run(self.user, "skript_probelauf", {"skript": "import os"}).startswith("FEHLER Zeile 1"))
        out = agent.run(self.user, "skript_speichern", {"name": "Stand", "skript": self.SRC, "beschreibung": "Zwischenstände",
                                                        "wann": {"art": "zeitplan", "tage": ["Di"], "uhrzeit": "08:30"}})
        self.assertIn("Nicht freigegeben", out)
        rid = db.one("SELECT id FROM routines WHERE kind='skript'")["id"]
        self.assertIn("Di um 08:30", agent.run(self.user, "skript_lesen", {"skript_id": rid}))
        self.assertIn("Fehler", agent.run(self.user, "skript_speichern", {"name": "X", "skript": self.SRC, "modus": "auto"}))
        self.assertEqual(engine.get_routine(rid)["status"], "proposed")
        self.assertIn("Fehler", agent.run(self.other, "skript_lesen", {"skript_id": rid}))


if __name__ == "__main__":
    unittest.main()
