"""Gespeicherte Mail-Formate: unter einem Namen sichern, wechseln, löschen; Routinen nutzen das aktive Format."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, compose  # noqa: E402
from test_core import Base  # noqa: E402

MB = "lena@unitpool.de"


class FormatTests(Base):
    def setUp(self):
        super().setUp()
        self.u, _ = auth.create_member("Lena Test", MB, "staff", self.admin, mailbox=MB)

    def test_save_switch_delete(self):
        uid = self.u["id"]
        f = compose.save_format(uid, "Calibri 11", {"font": "Calibri", "font_size": "11pt", "closing": "Viele Grüße"})
        self.assertEqual(f["active"], "Calibri 11")
        f = compose.save_format(uid, "  Arial   10 ", {"font": "Arial", "font_size": "10pt", "closing": "Beste Grüße"})
        self.assertEqual(f["active"], "Arial 10")
        self.assertEqual([x["name"] for x in f["items"]], ["Arial 10", "Calibri 11"])
        self.assertEqual(compose.prefs_for_mailbox(MB)["font"], "Arial")          # Routinen nutzen das aktive Format
        compose.use_format(uid, "Calibri 11")
        p = compose.prefs_for_mailbox(MB)
        self.assertEqual((p["font"], p["font_size"], p["closing"]), ("Calibri", "11pt", "Viele Grüße"))
        # Ändern des aktuellen Formats ändert das aktive gespeicherte mit, das andere nicht
        compose.save_prefs(uid, {"closing": "Freundliche Grüße"})
        items = {x["name"]: x for x in compose.formats(uid)["items"]}
        self.assertEqual(items["Calibri 11"]["closing"], "Freundliche Grüße")
        self.assertEqual(items["Arial 10"]["closing"], "Beste Grüße")
        f = compose.delete_format(uid, "Calibri 11")
        self.assertIsNone(f["active"])
        self.assertEqual(compose.user_prefs(uid)["font"], "Calibri")              # aktuelles Format bleibt

    def test_save_prefs_keeps_formats(self):
        uid = self.u["id"]
        compose.save_format(uid, "Kurz", {"font": "Calibri"})
        compose.save_prefs(uid, {"font": "Verdana"})
        self.assertEqual(len(compose.formats(uid)["items"]), 1)

    def test_errors(self):
        uid = self.u["id"]
        with self.assertRaises(compose.TemplateError):
            compose.save_format(uid, "   ", {})
        with self.assertRaises(compose.TemplateError):
            compose.use_format(uid, "Gibt es nicht")
        for i in range(compose.FORMAT_MAX):
            compose.save_format(uid, "F%d" % i, {})
        with self.assertRaises(compose.TemplateError):
            compose.save_format(uid, "Eins zu viel", {})
        compose.save_format(uid, "F0", {"font": "Arial"})                        # überschreiben geht weiter


if __name__ == "__main__":
    unittest.main()
