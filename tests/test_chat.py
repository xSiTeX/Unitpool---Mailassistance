import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, chat, db  # noqa: E402
from test_core import PW, Base, WebTests  # noqa: E402


class ChatTests(Base):
    def setUp(self):
        super().setUp()
        self.lisa, _ = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.ben, _ = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)

    def general(self):
        return db.one("SELECT id FROM channels WHERE kind='channel' AND name='allgemein'")["id"]

    def test_default_channel_and_unread(self):
        cid = self.general()
        chat.post(self.admin, cid, "Hallo Team", run_claude=False)
        self.assertEqual(chat.unread_total(self.lisa), 1)
        self.assertEqual(chat.unread_total(self.admin), 0)          # eigene Nachricht zählt nicht
        msgs = chat.messages(self.lisa, cid)["messages"]
        self.assertEqual(msgs[-1]["body"], "Hallo Team")
        self.assertEqual(chat.unread_total(self.lisa), 0)           # beim Lesen markiert

    def test_direct_messages_are_private(self):
        dm = chat.direct(self.admin, self.lisa["id"])
        self.assertEqual(chat.direct(self.lisa, self.admin["id"]), dm)   # gleiche Unterhaltung
        chat.post(self.lisa, dm, "Nur für dich", run_claude=False)
        with self.assertRaises(chat.ChatError):
            chat.messages(self.ben, dm)
        names = {c["name"] for c in chat.channels(self.admin)}
        self.assertIn("Lisa Lager", names)
        self.assertNotIn("Nur für dich", str(chat.channels(self.ben)))

    def test_claude_channel_private_and_without_key(self):
        cid = chat.claude_channel(self.lisa)
        self.assertEqual(chat.claude_channel(self.lisa), cid)
        with self.assertRaises(chat.ChatError):
            chat.messages(self.admin, cid)
        with mock.patch.object(chat.assistant, "available", return_value=(False, "kein Schlüssel")):
            chat.post(self.lisa, cid, "Hilf mir bitte")
            for _ in range(50):
                if cid not in chat._busy:
                    break
                time.sleep(0.05)
        last = chat.messages(self.lisa, cid)["messages"][-1]
        self.assertEqual((last["bot"], last["author"]), (1, "Claude"))
        self.assertIn("nicht eingerichtet", last["body"])

    def test_mention_triggers_claude(self):
        ch = {"kind": "channel"}
        self.assertTrue(chat.wants_claude(ch, "@Claude kannst du das kurz zusammenfassen?"))
        self.assertTrue(chat.wants_claude(ch, "Frage an @claude"))
        self.assertFalse(chat.wants_claude(ch, "mail an claude@firma.de"))
        self.assertFalse(chat.wants_claude(ch, "Hallo"))

    def test_channels_create_and_archive(self):
        cid = chat.create_channel(self.lisa, "Angebote 2026!")
        self.assertEqual(db.one("SELECT name FROM channels WHERE id=?", (cid,))["name"], "angebote-2026")
        with self.assertRaises(chat.ChatError):
            chat.create_channel(self.lisa, "angebote 2026")
        chat.archive_channel(self.admin, cid)
        self.assertNotIn(cid, [c["id"] for c in chat.channels(self.lisa)])
        with self.assertRaises(chat.ChatError):
            chat.archive_channel(self.admin, self.general())        # letzter Kanal bleibt

    def test_limits(self):
        with self.assertRaises(chat.ChatError):
            chat.post(self.lisa, self.general(), "   ")
        with self.assertRaises(chat.ChatError):
            chat.post(self.lisa, self.general(), "x" * (chat.MAX_BODY + 1))

    def test_situation_has_no_mail_text(self):
        self.routine()
        s = chat.situation()
        self.assertIn("Wartende Freigaben", s)
        self.assertIn("Test", s)


class ChatWebTests(WebTests):
    def test_flow(self):   # ersetzt den geerbten Mail-Ablauf
        self.assertEqual(self.call("GET", "/api/hub")[0], 401)
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        code, hub = self.call("GET", "/api/hub")
        self.assertEqual(code, 200)
        self.assertIn("mail", hub)
        lst = self.call("GET", "/api/chat")[1]
        cid = lst["channels"][0]["id"]
        code, r = self.call("POST", "/api/chat/%d/messages" % cid, {"body": "Guten Morgen"})
        self.assertEqual(code, 200, r)
        code, r = self.call("GET", "/api/chat/%d/messages?after=0" % cid)
        self.assertEqual(r["messages"][-1]["body"], "Guten Morgen")
        self.assertEqual(self.call("GET", "/api/chat/9999/messages")[0], 404)
        self.assertEqual(self.call("POST", "/api/chat/%d/messages" % cid, {"body": ""})[0], 400)
        # Leser dürfen schreiben, aber keine Kanäle anlegen
        _, aid = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)
        self.cookie = ""
        self.call("POST", "/api/login/id", {"access_id": aid})
        self.assertEqual(self.call("POST", "/api/chat/channels", {"name": "x"})[0], 403)
        self.assertEqual(self.call("GET", "/api/me")[1]["unread"], 1)
        code, dm = self.call("POST", "/api/chat/dm", {"user_id": self.admin["id"]})
        self.assertEqual(code, 200)


del WebTests   # nicht doppelt ausführen

if __name__ == "__main__":
    unittest.main()
