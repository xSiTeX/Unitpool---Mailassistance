"""Posteingang sortieren: feste Regeln, Lernen vom Nutzer, Haiku nur für unklare Mails, Rechte, Hintergrund-Lauf.
Und: Newsletter zählen nie als Antwort (Routinen)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, db, engine, plans, providers, recruit, sorting  # noqa: E402
from test_core import Base  # noqa: E402

MB = "berater@unitpool.de"
NOW = 1_800_000_000
UNSUB = "\n\nSie erhalten diesen Newsletter, weil Sie sich angemeldet haben. Hier abmelden <https://x.de/u>"


def inc(sender, subject, body="", at=None, name=""):
    return providers.demo_add(MB, "conv-" + subject, "in", sender, name, [("", MB)], subject, at or NOW - 3600, body)


class SortingTests(Base):
    def setUp(self):
        super().setUp()
        self.user, _ = auth.create_member("Berater Test", MB, "staff", self.admin, mailbox=MB)
        db.set_setting("internal_domains", "unitpool.de")
        co = recruit.save_company(self.admin, {"name": "Becker Bau", "website": "https://www.becker-bau.de"})
        recruit.save_candidate(self.admin, {"first_name": "Max", "last_name": "Weber", "email": "max.weber@gmail.com"}, force=True)
        self.co = co

    def sort(self, **kw):
        return sorting.sort_mailbox(MB, providers.get(), NOW, **kw)

    def cats(self):
        return {r["subject"]: r["category"] for r in db.q("SELECT subject, category FROM mail_sort WHERE mailbox=?", (MB,))}

    def test_readable_collapses_filler(self):
        # Newsletter-Vorspann aus geschützten Leerzeichen und Füllzeichen darf keine leeren Bildschirmseiten erzeugen
        t = "Hallo  ‌   　Welt\n   \n\n\n\nZeile   zwei  \n" + " ‌" * 300 + "\nEnde"
        self.assertEqual(sorting.readable(t), "Hallo Welt\n\nZeile zwei\n\nEnde")

    def test_bulk_detection(self):
        self.assertTrue(providers.is_bulk("noreply@shop.de"))
        self.assertTrue(providers.is_bulk("info@mail.my.saturn.de"))
        self.assertTrue(providers.is_bulk("shop@shop.de", "Angebot der Woche" + UNSUB))
        self.assertFalse(providers.is_bulk("p.lang@becker-bau.de", "Ich möchte mich vom Seminar abmelden."))
        self.assertFalse(providers.is_bulk("info@becker-bau.de", "Guten Tag, passt Donnerstag?"))

    def test_rules(self):
        inc("max.weber@gmail.com", "Frage zum Termin")
        inc("p.lang@becker-bau.de", "Profil passt")
        inc("kollege@unitpool.de", "Kurze Frage")
        inc("p.lang@becker-bau.de", "Automatische Antwort: Abwesend")
        inc("noreply@shop.de", "Ihre Bestellung wurde versandt")
        inc("deals@shop.de", "Nur heute 20 % Rabatt", "Tolle Angebote" + UNSUB)
        inc("buchhaltung@lieferant.de", "Rechnung 2026-117")
        inc("anna@firma-x.de", "Einladung: Kennenlernen Di 10:00")
        inc("jobs@stepstone.de", "Neue Bewerbung: Projektleiter", "Ein Kandidat hat sich beworben.")
        inc("freund@web.de", "Hallo")
        self.assertEqual(self.sort()["new"], 10)
        c = self.cats()
        self.assertEqual(c["Frage zum Termin"], "kandidat")          # Kandidat schlägt Stichwort
        self.assertEqual(c["Profil passt"], "kunde")
        self.assertEqual(c["Kurze Frage"], "intern")
        self.assertEqual(c["Automatische Antwort: Abwesend"], "automatisch")
        self.assertEqual(c["Ihre Bestellung wurde versandt"], "benachrichtigung")
        self.assertEqual(c["Nur heute 20 % Rabatt"], "newsletter")
        self.assertEqual(c["Rechnung 2026-117"], "rechnung")
        self.assertEqual(c["Einladung: Kennenlernen Di 10:00"], "termin")
        self.assertEqual(c["Neue Bewerbung: Projektleiter"], "bewerbung")
        self.assertEqual(c["Hallo"], "sonstiges")
        self.assertEqual(self.sort()["new"], 0)                       # nichts doppelt

    def test_learning_from_user(self):
        inc("team@verband.de", "Mitgliederinfo 1")
        inc("team@verband.de", "Mitgliederinfo 2", at=NOW - 7200)
        self.sort()
        row = db.one("SELECT id FROM mail_sort WHERE subject='Mitgliederinfo 1'")
        r = sorting.recategorize(self.user, row["id"], "newsletter")
        self.assertEqual((r["moved"], self.cats()["Mitgliederinfo 2"]), (1, "newsletter"))
        inc("team@verband.de", "Mitgliederinfo 3", at=NOW - 60)
        db.set_setting("sort_last:" + MB, str(NOW - 600))
        sorting.sort_mailbox(MB, providers.get(), NOW + 10)
        self.assertEqual(self.cats()["Mitgliederinfo 3"], "newsletter")

    def test_haiku_only_for_unclear_and_never_breaks(self):
        inc("freund@web.de", "Hallo")
        inc("noreply@shop.de", "Ihr Konto")
        with mock.patch.object(sorting, "ask_haiku", side_effect=lambda items: {i: ("kunde", "fragt nach Kandidaten") for i, _ in items}) as ask:
            res = self.sort(use_ai=True)
        sent = [m["subject"] for _, m in ask.call_args[0][0]]
        self.assertEqual(sent, ["Hallo"])                             # sichere Fälle gehen nicht an Haiku
        self.assertEqual((res["haiku"], self.cats()["Hallo"]), (1, "kunde"))
        inc("freund2@web.de", "Hallo 2", at=NOW - 10)
        db.set_setting("sort_last:" + MB, str(NOW - 600))
        with mock.patch.object(sorting, "ask_haiku", side_effect=RuntimeError("offline")):
            sorting.sort_mailbox(MB, providers.get(), NOW + 5, use_ai=True)
        self.assertEqual(self.cats()["Hallo 2"], "sonstiges")         # Fehler: Regel bleibt

    def test_detail_and_new_count(self):
        inc("p.lang@becker-bau.de", "Profil passt", "Guten Tag,\n \n\n\n[Logo]\npasst gut. <https://x.de/track>\n", at=db.now() - 60)
        inc("deals@shop.de", "Rabatt", "Angebot" + UNSUB, at=db.now() - 60)
        sorting.sort_mailbox(MB, providers.get(), db.now())
        self.assertEqual(sorting.new_count(self.user), 1)                   # Newsletter zählt nicht
        row = db.one("SELECT id FROM mail_sort WHERE subject='Profil passt'")
        d = sorting.detail(self.user, row["id"])
        self.assertEqual(d["text"], "Guten Tag,\n\npasst gut.")
        other, _ = auth.create_member("Andere", "andere@unitpool.de", "staff", self.admin, mailbox="andere@unitpool.de")
        with self.assertRaises(PermissionError):
            sorting.detail(other, row["id"])
        # gelesen/ungelesen nur in der Software
        self.assertEqual(sorting.listing(self.user)["unread"].get("kunde", 0) + sorting.listing(self.user)["unread"].get("sonstiges", 0), 1)
        sorting.mark_read(self.user, row["id"], True)
        self.assertEqual(sorting.new_count(self.user), 0)
        sorting.mark_read(self.user, row["id"], False)
        self.assertEqual(sorting.new_count(self.user), 1)
        with self.assertRaises(PermissionError):
            sorting.mark_read(other, row["id"], True)

    def test_haiku_off_without_switch(self):
        db.set_setting("sort_ai", "0")
        self.assertFalse(sorting.ai_ready())

    def test_only_own_mailbox(self):
        inc("freund@web.de", "Privat")
        self.sort()
        other, _ = auth.create_member("Andere", "andere@unitpool.de", "staff", self.admin, mailbox="andere@unitpool.de")
        self.assertEqual(sorting.listing(other)["items"], [])
        with self.assertRaises(PermissionError):
            sorting.listing(other, mailbox=MB)
        row = db.one("SELECT id FROM mail_sort WHERE subject='Privat'")
        with self.assertRaises(PermissionError):
            sorting.recategorize(other, row["id"], "newsletter")
        self.assertEqual(len(sorting.listing(self.admin, mailbox=MB)["items"]), 1)

    def test_scheduler_runs_in_background(self):
        inc("freund@web.de", "Im Hintergrund", at=db.now() - 60)
        db.set_setting("last_sort_run", "0")
        engine.Scheduler().tick()
        self.assertIn("Im Hintergrund", self.cats())
        db.set_setting("sort_enabled", "0")
        db.set_setting("last_sort_run", "0")
        self.assertEqual(sorting.tick(), [])

    def test_newsletter_from_client_domain_is_no_reply(self):
        providers.demo_add(MB, "c-1", "out", MB, "", [("Petra Lang", "p.lang@becker-bau.de")], "Profil Weber", NOW - 8 * 86400, "Guten Tag.")
        providers.demo_add(MB, "c-2", "in", "news@becker-bau.de", "", [("", MB)], "Becker Bau aktuell", NOW - 6 * 86400, "Neues" + UNSUB)
        tpl = db.x("INSERT INTO templates(name, subject, salutation, body, closing, updated) VALUES('E','', '', 'Erinnerung.', '', 0)")
        r = engine.save_routine({"name": "C", "kind": "plan", "mode": "draft", "mailbox": MB, "plan": {
            "wann": {"art": "intervall", "alle": 15, "einheit": "minuten"},
            "wen": {"art": "postfach", "antwort_firma": True}, "stufen": [{"nach_tagen": 7, "vorlage_id": tpl}]}}, self.user)
        tgts, skipped = plans.targets(engine.get_routine(r["id"]), providers.get(), NOW)
        self.assertEqual([t["subject"] for t in tgts], ["Profil Weber"])   # Newsletter der Firma ist keine Antwort


if __name__ == "__main__":
    unittest.main()
