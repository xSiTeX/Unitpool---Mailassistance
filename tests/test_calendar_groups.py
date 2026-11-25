import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unitpool_mail import auth, calendar_, chat, db  # noqa: E402
from test_core import PW, Base, WebTests  # noqa: E402

DAY = 86400
T0 = 1_800_000_000


class GroupFileTests(Base):
    def setUp(self):
        super().setUp()
        self.lisa, _ = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.ben, _ = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)

    def test_private_group_only_for_members(self):
        gid = chat.create_channel(self.lisa, "Lager Team", private=True, members=[self.admin["id"]])
        self.assertIn(gid, [c["id"] for c in chat.channels(self.admin)])
        self.assertNotIn(gid, [c["id"] for c in chat.channels(self.ben)])
        with self.assertRaises(chat.ChatError):
            chat.post(self.ben, gid, "Hallo", run_claude=False)
        with self.assertRaises(chat.ChatError):   # nur Ersteller oder Admin
            chat.update_members(self.ben, gid, [self.ben["id"]])
        chat.update_members(self.lisa, gid, [self.lisa["id"], self.ben["id"]])
        self.assertIn(gid, [c["id"] for c in chat.channels(self.ben)])
        self.assertNotIn(gid, [c["id"] for c in chat.channels(self.admin)])

    def test_files_follow_channel_rights(self):
        gid = chat.create_channel(self.lisa, "geheim", private=True)
        r = chat.upload(self.lisa, gid, "..\\..\\Angebot<1>.pdf", b"%PDF-1.4 test", "Hier das Angebot")
        self.assertEqual(r["file"]["name"], "Angebot_1_.pdf")
        f, data = chat.get_file(self.lisa, r["file"]["id"])
        self.assertEqual(data, b"%PDF-1.4 test")
        self.assertNotIn("Angebot", f["stored"])                     # gespeichert unter Zufallsnamen
        with self.assertRaises(chat.ChatError):
            chat.get_file(self.ben, r["file"]["id"])
        msgs = chat.messages(self.lisa, gid)["messages"]
        self.assertEqual((msgs[-1]["file_name"], msgs[-1]["body"]), ("Angebot_1_.pdf", "Hier das Angebot"))
        with self.assertRaises(chat.ChatError):
            chat.upload(self.lisa, gid, "leer.txt", b"")


class CalendarTests(Base):
    def setUp(self):
        super().setUp()
        self.lisa, _ = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        self.ben, _ = auth.create_member("Ben Buero", "ben@unitpool.de", "viewer", self.admin)

    def ev(self, user, **kw):
        data = {"title": "Kundengespräch Müller", "start": T0, "end": T0 + 3600, "kind": "kunde", "people": [self.lisa["id"]]}
        data.update(kw)
        return calendar_.save(user, data)

    def test_event_for_colleague(self):
        e = self.ev(self.admin)
        self.assertEqual([p["name"] for p in e["people"]], ["Lisa Lager"])
        self.assertEqual(calendar_.upcoming(self.lisa)[0]["id"], e["id"]) if T0 > db.now() else None
        seen = calendar_.events(self.ben, T0 - DAY, T0 + DAY)
        self.assertEqual(len(seen), 1)                               # Team-Termin sehen alle
        self.assertFalse(seen[0]["can_edit"])
        with self.assertRaises(calendar_.CalendarError):
            calendar_.delete(self.lisa, e["id"])                    # nur Ersteller oder Admin
        only_lisa = calendar_.events(self.admin, T0 - DAY, T0 + DAY, person=self.lisa["id"])
        self.assertEqual(len(only_lisa), 1)
        self.assertEqual(calendar_.events(self.admin, T0 - DAY, T0 + DAY, person=self.ben["id"]), [])

    def test_private_event_and_rules(self):
        e = self.ev(self.lisa, visibility="privat", people=[self.lisa["id"]])
        self.assertEqual(calendar_.events(self.ben, T0 - DAY, T0 + DAY), [])
        with self.assertRaises(calendar_.CalendarError):
            calendar_.get(self.ben, e["id"])
        with self.assertRaises(calendar_.CalendarError):
            self.ev(self.ben)                                        # Leser legen nichts an
        with self.assertRaises(calendar_.CalendarError):
            self.ev(self.lisa, end=T0 - 1)
        with self.assertRaises(calendar_.CalendarError):
            self.ev(self.lisa, title="  ")
        e2 = calendar_.save(self.lisa, {"title": "Neu", "start": T0, "end": T0 + 60, "people": [self.ben["id"]]}, e["id"])
        self.assertEqual(e2["title"], "Neu")
        calendar_.delete(self.admin, e["id"])
        self.assertEqual(calendar_.events(self.lisa, T0 - DAY, T0 + DAY), [])


class EnvWebTests(WebTests):
    def test_flow(self):
        self.call("POST", "/api/login", {"email": "chef@unitpool.de", "password": PW})
        lisa, aid = auth.create_member("Lisa Lager", "lisa@unitpool.de", "staff", self.admin)
        code, g = self.call("POST", "/api/chat/channels", {"name": "chefs", "private": True, "members": []})
        self.assertEqual(code, 200, g)
        # Datei als rohe Bytes hochladen
        req = urllib.request.Request("http://127.0.0.1:%d/api/chat/%d/files" % (self.port, g["id"]), data=b"<script>x</script>", method="POST")
        for k, v in {"X-Requested-With": "unitpool", "Content-Type": "application/octet-stream", "X-Filename": "test%20seite.html",
                     "Cookie": self.cookie}.items():
            req.add_header(k, v)
        with urllib.request.urlopen(req) as r:
            up = json.loads(r.read())
        self.assertEqual(up["file"]["name"], "test seite.html")
        req = urllib.request.Request("http://127.0.0.1:%d/api/files/%d?inline=1" % (self.port, up["file"]["id"]))
        req.add_header("Cookie", self.cookie)
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.headers["Content-Type"], "application/octet-stream")   # HTML nie im Browser anzeigen
            self.assertTrue(r.headers["Content-Disposition"].startswith("attachment"))
            self.assertEqual(r.read(), b"<script>x</script>")
        code, ev = self.call("POST", "/api/calendar", {"title": "Termin", "start": T0, "end": T0 + 600, "people": [lisa["id"]]})
        self.assertEqual(code, 200, ev)
        code, lst = self.call("GET", "/api/calendar?start=%d&end=%d" % (T0 - DAY, T0 + DAY))
        self.assertEqual(len(lst["events"]), 1)
        self.assertIn("kunde", lst["kinds"])
        # Lisa sieht die Gruppe und die Datei nicht
        self.cookie = ""
        self.call("POST", "/api/login/id", {"access_id": aid})
        self.assertEqual(self.call("GET", "/api/chat/%d/files" % g["id"])[0], 404)
        self.assertNotIn(g["id"], [m["channel_id"] for m in self.call("GET", "/api/hub")[1]["latest"]])   # Gruppe bleibt privat
        try:
            req = urllib.request.Request("http://127.0.0.1:%d/api/files/%d" % (self.port, up["file"]["id"]))
            req.add_header("Cookie", self.cookie)
            urllib.request.urlopen(req)
            self.fail("Datei hätte gesperrt sein müssen")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)
            e.close()
        self.assertEqual(len(self.call("GET", "/api/hub")[1]["events"]), 1 if T0 > __import__("time").time() else 0)


del WebTests

if __name__ == "__main__":
    unittest.main()
