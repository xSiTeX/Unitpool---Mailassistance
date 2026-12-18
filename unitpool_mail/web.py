"""HTTP-Server mit JSON-API und der Oberfläche (nur Python-Standardbibliothek)."""
import json
import mimetypes
import os
import re
import secrets
import time
import traceback
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from urllib.parse import quote, unquote

from . import VERSION, agent, assistant, auth, calendar_, chat, compose, config, connector, db, engine, mcp_server, plans, postfach, providers, recruit, smart, sorting, werkstatt

COOKIE = "up_session"
SETUP_TOKEN = None
ROUTES = []


class FileResponse:
    """Datei-Download: immer als Anhang, außer bei harmlosen Bildformaten."""
    def __init__(self, data, ctype, name, inline=False):
        self.data, self.ctype, self.name, self.inline = data, ctype, name, inline


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def route(method, pattern, role=None):
    """role: None = öffentlich, 'viewer' = jeder Angemeldete, 'staff' = ab Mitarbeiter, 'admin' = Admin und Dev, 'dev' = nur Dev."""
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), role, fn))
        return fn
    return deco


RANK = auth.RANK


# Welche Rechte ein Aufruf braucht, ergibt sich aus Bereich (Pfad) und Art (Lesen, Schreiben, Löschen).
AREAS = [("/api/rc/", "datenbank"), ("/api/calendar", "kalender"), ("/api/chat", "chat"), ("/api/files/", "chat"),
         ("/api/team", "team"), ("/api/members", "team"), ("/api/users/", "team"), ("/api/invites", "team"),
         ("/api/rights", "rechte"), ("/api/killswitch", "notaus"), ("/api/audit", "protokoll"),
         ("/api/settings", "einstellungen"), ("/api/backup", "einstellungen"), ("/api/digest", "einstellungen"),
         ("/api/agent/", "claude"), ("/api/keys", "claude"), ("/api/connector", "claude"),
         ("/api/overview", "mail"), ("/api/routines", "mail"), ("/api/templates", "mail"), ("/api/runs", "mail"),
         ("/api/outbox", "mail"), ("/api/contacts", "mail"), ("/api/assistant", "mail"), ("/api/mailprefs", "mail"), ("/api/inbox", "mail"),
         ("/api/werkstatt", "mail")]


def required_perm(method, path, role):
    if role == "dev":
        return "__dev__"
    area = next((a for prefix, a in AREAS if path.startswith(prefix)), None)
    if area in ("mail", "kalender", "datenbank"):
        if method == "GET":
            return "datenbank.export" if area == "datenbank" and path.endswith("/export") else area
        if area == "datenbank" and method == "DELETE" and re.match(r"^/api/rc/(candidates|jobs|companies)/\d+$", path):
            return "datenbank.loeschen"
        return area + ".bearbeiten"
    if area == "chat":
        return "__admin__" if role == "admin" else "chat"      # Kanäle archivieren bleibt Admin-Sache
    if area == "einstellungen" and method == "GET":
        return None                       # jeder sieht seine Einstellungen-Seite
    if area:
        return area
    return "__admin__" if role == "admin" else None


def need(user, role, method="GET", path=""):
    if not user:
        raise ApiError("Bitte anmelden.", 401)
    perm = required_perm(method, path, role)
    if perm == "__dev__":
        ok = user["role"] == "dev"
    elif perm == "__admin__":
        ok = auth.is_admin(user)
    else:
        ok = perm is None or auth.has(user, perm)
    if not ok:
        raise ApiError("Dafür fehlt die Berechtigung.", 403)


def body_str(b, key, maxlen=20000):
    v = b.get(key)
    if v is None:
        return ""
    if not isinstance(v, str):
        raise ApiError("Feld %s muss Text sein." % key)
    return v[:maxlen]


# ================================================================ Hub und Chat
def chat_call(fn, *a):
    try:
        return fn(*a)
    except (chat.ChatError, calendar_.CalendarError, recruit.RecruitError) as e:
        raise ApiError(str(e), e.code)


@route("GET", "/api/rc/search", "viewer")
def rc_search(h, user, b, q):
    """Schnellsuche über Kandidaten, Aufträge und Kunden."""
    term = qs(q, "q")[:100]
    if len(term.strip()) < 2:
        return {"candidates": [], "jobs": [], "companies": []}
    return {"candidates": recruit.search_candidates(term, limit=8), "jobs": recruit.jobs(term, "alle")[:6],
            "companies": recruit.companies(term)[:6]}


@route("GET", "/api/hub", "viewer")
def hub(h, user, b, q):
    chans = chat.channels(user)
    latest = db.q("""SELECT m.id, m.channel_id, m.author, m.body, m.created, m.bot FROM messages m
                     JOIN channels c ON c.id=m.channel_id WHERE c.kind='channel' AND c.archived=0
                     AND (c.private=0 OR EXISTS(SELECT 1 FROM channel_members x WHERE x.channel_id=c.id AND x.user_id=?))
                     ORDER BY m.id DESC LIMIT 6""", (user["id"],))
    week = db.now() - 7 * 86400
    return {"unread": sum(c["unread"] for c in chans),
            "unread_channels": [c for c in chans if c["unread"]][:5],
            "latest": latest,
            "mail": {"pending": db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='pending'")["n"],
                     "active": db.one("SELECT COUNT(*) AS n FROM routines WHERE status='active'")["n"],
                     "sent_week": db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='sent' AND sent_at>?", (week,))["n"]},
            "team": db.one("SELECT COUNT(*) AS n FROM users WHERE active=1")["n"],
            "events": calendar_.upcoming(user, 5)}


@route("GET", "/api/chat", "viewer")
def chat_list(h, user, b, q):
    people = db.q("SELECT id, name, role FROM users WHERE active=1 AND id<>? ORDER BY name", (user["id"],))
    return {"channels": chat.channels(user), "people": people, "claude": assistant.available()[0]}


@route("POST", "/api/chat/channels", "viewer")
def chat_new(h, user, b, q):
    private = bool(b.get("private"))
    if not private and not auth.has(user, "chat.kanaele"):
        raise ApiError("Kanäle für alle darfst du nicht anlegen. Eine Gruppe geht.", 403)
    return {"id": chat_call(chat.create_channel, user, body_str(b, "name", 60), body_str(b, "topic", 200),
                            private, b.get("members") or [])}


@route("GET", r"/api/chat/(\d+)/members", "viewer")
def chat_members(h, user, b, q, cid):
    return chat_call(chat.members, user, cid)


@route("PUT", r"/api/chat/(\d+)/members", "viewer")
def chat_members_set(h, user, b, q, cid):
    chat_call(chat.update_members, user, cid, b.get("members") or [])
    return chat_call(chat.members, user, cid)


@route("GET", r"/api/chat/(\d+)/files", "viewer")
def chat_files(h, user, b, q, cid):
    return {"files": chat_call(chat.channel_files, user, cid)}


@route("POST", r"/api/chat/(\d+)/files", "viewer")
def chat_upload(h, user, b, q, cid):
    if "_raw" not in b:
        raise ApiError("Datei fehlt.")
    return chat_call(chat.upload, user, cid, b.get("_name"), b["_raw"], b.get("_caption") or "")


@route("GET", r"/api/files/(\d+)", "viewer")
def file_get(h, user, b, q, fid):
    f, data = chat_call(chat.get_file, user, fid)
    inline = f["ctype"] in chat.INLINE_TYPES and (q.get("inline") or [""])[0] == "1"
    return FileResponse(data, f["ctype"] if inline else "application/octet-stream", f["name"], inline)


# ================================================================ Kalender
@route("GET", "/api/calendar", "viewer")
def cal_list(h, user, b, q):
    one = lambda k: (q.get(k) or [None])[0]
    people = db.q("SELECT id, name FROM users WHERE active=1 ORDER BY name")
    return {"events": chat_call(calendar_.events, user, one("start"), one("end"), one("person")),
            "people": people, "kinds": calendar_.KINDS}


@route("GET", r"/api/calendar/(\d+)", "viewer")
def cal_get(h, user, b, q, eid):
    return chat_call(calendar_.get, user, eid)


@route("POST", "/api/calendar", "viewer")
def cal_create(h, user, b, q):
    return chat_call(calendar_.save, user, b)


@route("PUT", r"/api/calendar/(\d+)", "viewer")
def cal_update(h, user, b, q, eid):
    return chat_call(calendar_.save, user, b, eid)


def _check(user, people, start, end, exclude=None):
    ids = [int(i) for i in people or [] if str(i).isdigit()] or [user["id"]]
    return {"conflicts": smart.conflicts(user, ids, start, end, exclude),
            "free": smart.free_slots(ids, max(5, (end - start) // 60), max(db.now(), start - 3600 * 2), count=3)}


@route("POST", "/api/calendar/smart", "viewer")
def cal_smart(h, user, b, q):
    """Satz -> Terminvorschlag mit Überschneidungen und freien Alternativen. Legt nichts an."""
    text = body_str(b, "text", 500).strip()
    if not text:
        raise ApiError("Bitte einen Satz eingeben, z. B. „Morgen 14 Uhr Call mit Lisa“.")
    p = smart.parse(text, user)
    p.update(_check(user, p["people"], p["start"], p["end"]))
    return p


@route("POST", "/api/calendar/check", "viewer")
def cal_check(h, user, b, q):
    try:
        start, end = int(b.get("start")), int(b.get("end"))
    except (TypeError, ValueError):
        raise ApiError("Beginn und Ende fehlen.")
    if end <= start:
        return {"conflicts": [], "free": []}
    ex = b.get("exclude")
    return _check(user, b.get("people"), start, end, int(ex) if str(ex or "").isdigit() else None)


# ================================================================ Recruiting-Datenbank
def qs(q, key, default=""):
    return (q.get(key) or [default])[0]


@route("GET", "/api/rights", "viewer")
def rights_get(h, user, b, q):
    r = auth.rights()
    return {"perms": [{"key": k, "group": g, "label": l} for k, g, l in auth.PERMS], "roles": auth.ROLE_LABEL,
            "rights": {role: sorted(v) for role, v in r.items()}, "editable": list(auth.EDITABLE_BY.get(user["role"], ())),
            "fixed": {"admin": sorted(auth.ADMIN_FIXED)}}


@route("PUT", "/api/rights", "viewer")
def rights_put(h, user, b, q):
    data = b.get("rights")
    if not isinstance(data, dict):
        raise ApiError("Rechte fehlen.")
    auth.set_rights(user, {k: v for k, v in data.items() if isinstance(v, list)})
    return rights_get(h, user, b, q)


@route("GET", "/api/rc/meta", "viewer")
def rc_meta(h, user, b, q):
    return recruit.meta()


@route("GET", "/api/rc/overview", "viewer")
def rc_overview(h, user, b, q):
    return recruit.overview()


@route("GET", "/api/rc/candidates", "viewer")
def rc_candidates(h, user, b, q):
    owner = qs(q, "owner")
    return {"candidates": recruit.search_candidates(qs(q, "q")[:200], qs(q, "status"), qs(q, "skill")[:60], qs(q, "city")[:60],
                                                    int(owner) if owner.isdigit() else None, sort=qs(q, "sort", "updated"))}


@route("POST", "/api/rc/candidates", "viewer")
def rc_candidate_new(h, user, b, q):
    return chat_call(recruit.save_candidate, user, b, None, bool(b.get("force")))


@route("GET", r"/api/rc/candidates/(\d+)", "viewer")
def rc_candidate(h, user, b, q, cid):
    c = chat_call(recruit.candidate_detail, cid)
    c["mails"] = postfach.mails_for(user, "kandidat", cid) if auth.has(user, "mail") else []
    return c


@route("PUT", r"/api/rc/candidates/(\d+)", "viewer")
def rc_candidate_save(h, user, b, q, cid):
    return chat_call(recruit.save_candidate, user, b, cid, bool(b.get("force")))


@route("DELETE", r"/api/rc/candidates/(\d+)", "admin")
def rc_candidate_delete(h, user, b, q, cid):
    return {"name": chat_call(recruit.delete_candidate, user, cid)}


@route("GET", r"/api/rc/candidates/(\d+)/export", "staff")
def rc_candidate_export(h, user, b, q, cid):
    data = chat_call(recruit.export_candidate, cid).encode("utf-8")
    db.audit(user, "Kandidaten-Auskunft exportiert", "#%d" % cid)
    return FileResponse(data, "application/json", "kandidat-%d-auskunft.json" % cid)


@route("GET", "/api/rc/companies", "viewer")
def rc_companies(h, user, b, q):
    return {"companies": recruit.companies(qs(q, "q")[:100], qs(q, "status"))}


@route("POST", "/api/rc/companies", "viewer")
def rc_company_new(h, user, b, q):
    return chat_call(recruit.save_company, user, b)


@route("GET", r"/api/rc/companies/(\d+)", "viewer")
def rc_company(h, user, b, q, cid):
    return chat_call(recruit.company_detail, cid)


@route("PUT", r"/api/rc/companies/(\d+)", "viewer")
def rc_company_save(h, user, b, q, cid):
    return chat_call(recruit.save_company, user, b, cid)


@route("DELETE", r"/api/rc/companies/(\d+)", "admin")
def rc_company_delete(h, user, b, q, cid):
    chat_call(recruit.delete_company, user, cid)
    return {"ok": True}


@route("POST", "/api/rc/contacts", "viewer")
def rc_contact_new(h, user, b, q):
    return chat_call(recruit.save_contact, user, b)


@route("PUT", r"/api/rc/contacts/(\d+)", "viewer")
def rc_contact_save(h, user, b, q, kid):
    return chat_call(recruit.save_contact, user, b, kid)


@route("DELETE", r"/api/rc/contacts/(\d+)", "viewer")
def rc_contact_delete(h, user, b, q, kid):
    chat_call(recruit.delete_contact, user, kid)
    return {"ok": True}


@route("GET", "/api/rc/jobs", "viewer")
def rc_jobs(h, user, b, q):
    company = qs(q, "company")
    return {"jobs": recruit.jobs(qs(q, "q")[:100], qs(q, "status", "offen"), int(company) if company.isdigit() else None)}


@route("POST", "/api/rc/jobs", "viewer")
def rc_job_new(h, user, b, q):
    return chat_call(recruit.save_job, user, b)


@route("GET", r"/api/rc/jobs/(\d+)", "viewer")
def rc_job(h, user, b, q, jid):
    return chat_call(recruit.job_detail, jid)


@route("PUT", r"/api/rc/jobs/(\d+)", "viewer")
def rc_job_save(h, user, b, q, jid):
    return chat_call(recruit.save_job, user, b, jid)


@route("DELETE", r"/api/rc/jobs/(\d+)", "admin")
def rc_job_delete(h, user, b, q, jid):
    chat_call(recruit.delete_job, user, jid)
    return {"ok": True}


@route("POST", r"/api/rc/jobs/(\d+)/pipeline", "viewer")
def rc_stage(h, user, b, q, jid):
    try:
        cand = int(b.get("candidate_id"))
    except (TypeError, ValueError):
        raise ApiError("Kandidat fehlt.")
    return chat_call(recruit.set_stage, user, jid, cand, body_str(b, "stage", 20), body_str(b, "note", 500))


@route("DELETE", r"/api/rc/jobs/(\d+)/pipeline/(\d+)", "viewer")
def rc_stage_remove(h, user, b, q, jid, cid):
    chat_call(recruit.remove_from_pipeline, user, jid, cid)
    return {"ok": True}


@route("POST", "/api/rc/notes", "viewer")
def rc_note(h, user, b, q):
    try:
        eid = int(b.get("id"))
    except (TypeError, ValueError):
        raise ApiError("Eintrag fehlt.")
    chat_call(recruit.add_note, user, body_str(b, "entity", 20), eid, body_str(b, "kind", 20), body_str(b, "text", 4000))
    return {"activities": recruit.activities(body_str(b, "entity", 20), eid)}


@route("POST", r"/api/rc/files/(kandidat|kunde|auftrag)/(\d+)", "viewer")
def rc_upload(h, user, b, q, entity, eid):
    if "_raw" not in b:
        raise ApiError("Datei fehlt.")
    return chat_call(recruit.upload, user, entity, eid, b.get("_name"), b["_raw"])


@route("GET", r"/api/rc/files/(\d+)", "viewer")
def rc_file(h, user, b, q, fid):
    f, data = chat_call(recruit.get_file, fid)
    inline = f["ctype"] in chat.INLINE_TYPES and qs(q, "inline") == "1"
    return FileResponse(data, f["ctype"] if inline else "application/octet-stream", f["name"], inline)


@route("DELETE", r"/api/rc/files/(\d+)", "viewer")
def rc_file_delete(h, user, b, q, fid):
    chat_call(recruit.delete_file, user, fid)
    return {"ok": True}


# ================================================================ Benachrichtigungen
@route("GET", "/api/notifications", "viewer")
def notif_list(h, user, b, q):
    try:
        after = int((q.get("after") or ["0"])[0])
    except ValueError:
        after = 0
    return calendar_.notifications(user, after)


@route("POST", "/api/notifications/read", "viewer")
def notif_read(h, user, b, q):
    ids = b.get("ids")
    calendar_.mark_read(user, [int(i) for i in ids if str(i).isdigit()] if isinstance(ids, list) else None)
    return calendar_.notifications(user, limit=1)


# ================================================================ Claude-Werkzeuge (für MCP und Tests)
@route("GET", "/api/agent/tools", "viewer")
def agent_tools(h, user, b, q):
    return {"tools": agent.TOOLS}


@route("GET", "/api/agent/me", "viewer")
def agent_me(h, user, b, q):
    u = db.one("SELECT claude_accept FROM users WHERE id=?", (user["id"],))
    return {"accept": bool(u["claude_accept"]), "hours": [agent.WORK_START, agent.WORK_END], "log": agent.log_for(user)}


@route("PUT", "/api/agent/me", "viewer")
def agent_me_set(h, user, b, q):
    on = bool(b.get("accept"))
    db.x("UPDATE users SET claude_accept=? WHERE id=?", (1 if on else 0, user["id"]))
    db.audit(user, "Claude darf zusagen: " + ("ja" if on else "nein"))
    return agent_me(h, user, b, q)


@route("POST", "/api/agent/tool", "viewer")
def agent_tool(h, user, b, q):
    name = body_str(b, "name", 60)
    if name not in {t["name"] for t in agent.TOOLS}:
        raise ApiError("Unbekanntes Werkzeug.", 404)
    args = b.get("input") or {}
    if not isinstance(args, dict):
        raise ApiError("input muss ein Objekt sein.")
    return {"result": agent.run(user, name, args)}


@route("DELETE", r"/api/calendar/(\d+)", "viewer")
def cal_delete(h, user, b, q, eid):
    chat_call(calendar_.delete, user, eid)
    return {"ok": True}


@route("DELETE", r"/api/chat/(\d+)", "admin")
def chat_archive(h, user, b, q, cid):
    chat_call(chat.archive_channel, user, int(cid))
    return {"ok": True}


@route("POST", "/api/chat/dm", "viewer")
def chat_dm(h, user, b, q):
    try:
        other = int(b.get("user_id"))
    except (TypeError, ValueError):
        raise ApiError("Person fehlt.")
    return {"id": chat_call(chat.direct, user, other)}


@route("POST", "/api/chat/claude", "viewer")
def chat_claude(h, user, b, q):
    return {"id": chat.claude_channel(user)}


@route("GET", r"/api/chat/(\d+)/messages", "viewer")
def chat_messages(h, user, b, q, cid):
    try:
        after = int((q.get("after") or ["0"])[0])
    except ValueError:
        after = 0
    return chat_call(chat.messages, user, int(cid), after)


@route("POST", r"/api/chat/(\d+)/messages", "viewer")
def chat_post(h, user, b, q, cid):
    return {"message": chat_call(chat.post, user, int(cid), body_str(b, "body", chat.MAX_BODY + 1))}


# ================================================================ Konto
@route("GET", "/api/me")
def me(h, user, b, q):
    ok, why = assistant.available()
    p = providers.get()
    return {"user": user, "needs_setup": auth.needs_setup(), "version": VERSION,
            "company": db.setting("company"), "provider": p.name, "provider_label": p.label,
            "assistant": {"ok": ok, "info": why}, "kill_switch": db.setting("kill_switch") == "1",
            "test_mode": db.setting("test_mode") == "1",
            "pending": db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='pending'")["n"] if user else 0,
            "unread": chat.unread_total(user) if user and auth.has(user, "chat") else 0,
            "perms": auth.perms_of(user), "roles": auth.ROLE_LABEL,
            "notifications": calendar_.notifications(user, limit=1)["unread"] if user else 0,
            "inbox_new": sorting.new_count(user) if user and auth.has(user, "mail") else 0}


@route("GET", "/api/health")
def health(h, user, b, q):
    return {"ok": True, "version": VERSION}


@route("GET", "/api/keys", "viewer")
def keys(h, user, b, q):
    return {"keys": db.q("SELECT id, name, prefix, created, last_used FROM api_keys WHERE user_id=? AND revoked=0 "
                         "ORDER BY id DESC", (user["id"],))}


@route("POST", "/api/keys", "viewer")
def key_create(h, user, b, q):
    return auth.create_api_key(user, body_str(b, "name") or "Claude")


@route("DELETE", r"/api/keys/(\d+)", "viewer")
def key_delete(h, user, b, q, kid):
    auth.revoke_api_key(user, kid)
    return {"ok": True}


@route("GET", "/api/connector", "viewer")
def connector_info(h, user, b, q):
    return {"url": connector.mcp_url(h.headers), "grants": connector.grants_of(user)}


@route("DELETE", r"/api/connector/grants/(\d+)", "viewer")
def connector_revoke(h, user, b, q, gid):
    connector.revoke_grant(user, gid)
    return {"ok": True}


@route("GET", "/api/mailprefs", "viewer")
def mailprefs_get(h, user, b, q):
    """Eigenes Mail-Format: Schrift, Größe, Anrede-Stil, Gruß, Name, Signatur (Text oder HTML)."""
    return {"prefs": compose.user_prefs(user["id"]), "defaults": compose.default_prefs(), "styles": compose.SALUTATION_STYLES,
            "formats": compose.formats(user["id"])}


@route("GET", "/api/inbox", "viewer")
def inbox_get(h, user, b, q):
    """Sortierter Posteingang (nur in der Software, Outlook bleibt unverändert)."""
    try:
        d = sorting.listing(user, (q.get("cat") or [None])[0] or None, (q.get("mailbox") or [None])[0] or None)
        d["team"] = db.q("SELECT id, name FROM users WHERE active=1 AND role!='gast' ORDER BY name")
        return d
    except PermissionError as e:
        raise ApiError(str(e), 403)


@route("GET", r"/api/inbox/(\d+)", "viewer")
def inbox_detail(h, user, b, q, sid):
    try:
        d = sorting.detail(user, int(sid))
        if not d.get("read_at"):
            sorting.mark_read(user, int(sid), True)       # Öffnen heißt gelesen (wie in Outlook)
        d.update(postfach.extras(user, d))
        return d
    except PermissionError as e:
        raise ApiError(str(e), 403)
    except LookupError as e:
        raise ApiError(str(e), 404)


@route("PUT", r"/api/inbox/(\d+)", "viewer")
def inbox_move(h, user, b, q, sid):
    try:
        return sorting.recategorize(user, int(sid), body_str(b, "category"), b.get("remember", True) is not False)
    except PermissionError as e:
        raise ApiError(str(e), 403)
    except (ValueError, LookupError) as e:
        raise ApiError(str(e))


@route("PUT", r"/api/inbox/(\d+)/read", "viewer")
def inbox_read(h, user, b, q, sid):
    try:
        return sorting.mark_read(user, int(sid), b.get("read", True) is not False)
    except PermissionError as e:
        raise ApiError(str(e), 403)
    except LookupError as e:
        raise ApiError(str(e), 404)


def inbox_call(fn, *a):
    try:
        return fn(*a)
    except PermissionError as e:
        raise ApiError(str(e), 403)
    except (postfach.InboxError, LookupError, ValueError) as e:
        raise ApiError(str(e))
    except recruit.RecruitError as e:
        raise ApiError(str(e), e.code)


@route("POST", r"/api/inbox/(\d+)/reply", "viewer")
def inbox_reply(h, user, b, q, sid):
    """Antwort: mit text gleich als Entwurf in Outlook (oder zur Freigabe), ohne text als Aufgabe für Claude."""
    return inbox_call(postfach.reply, user, int(sid), body_str(b, "text"), body_str(b, "anweisung"), body_str(b, "ziel") or "entwurf")


@route("PUT", r"/api/inbox/(\d+)/assign", "viewer")
def inbox_assign(h, user, b, q, sid):
    return inbox_call(postfach.assign, user, int(sid), b.get("person_id"))


@route("POST", r"/api/inbox/(\d+)/notes", "viewer")
def inbox_note(h, user, b, q, sid):
    return {"notes": inbox_call(postfach.add_note, user, int(sid), body_str(b, "text"))}


@route("PUT", r"/api/inbox/(\d+)/follow", "viewer")
def inbox_follow(h, user, b, q, sid):
    try:
        due = int(b.get("due"))
    except (TypeError, ValueError):
        raise ApiError("Zeitpunkt fehlt.")
    return inbox_call(postfach.follow, user, int(sid), due, b.get("only_no_reply", True) is not False)


@route("DELETE", r"/api/inbox/(\d+)/follow", "viewer")
def inbox_unfollow(h, user, b, q, sid):
    return inbox_call(postfach.unfollow, user, int(sid))


@route("POST", r"/api/inbox/(\d+)/link", "viewer")
def inbox_link(h, user, b, q, sid):
    fn = postfach.unlink if b.get("remove") else postfach.link
    return {"links": inbox_call(fn, user, int(sid), body_str(b, "entity"), int(b.get("id") or 0))}


@route("POST", r"/api/inbox/(\d+)/candidate", "viewer")
def inbox_candidate(h, user, b, q, sid):
    return inbox_call(postfach.to_candidate, user, int(sid), bool(b.get("force")))


@route("POST", r"/api/inbox/(\d+)/summary", "viewer")
def inbox_summary(h, user, b, q, sid):
    return inbox_call(postfach.summarize, user, int(sid))


@route("GET", "/api/briefing", "viewer")
def briefing(h, user, b, q):
    """Dein Tag: was heute ansteht (feste Regeln, keine KI)."""
    return postfach.briefing(user)


@route("POST", "/api/inbox/run", "viewer")
def inbox_run(h, user, b, q):
    """Jetzt sortieren: nur das eigene Postfach (beim persönlichen Outlook das angemeldete Konto)."""
    p = providers.get()
    boxes = sorting.mailboxes(p)
    mb = sorting.own_mailbox(user)
    if mb not in boxes and not (auth.is_admin(user) or user["role"] == "dev"):
        raise ApiError("Für dein Postfach ist kein Mail-Zugang eingerichtet.")
    try:
        res = [sorting.sort_mailbox(x, p) for x in (boxes if mb not in boxes else [mb])]
    except providers.ProviderError as e:
        raise ApiError("Postfach nicht lesbar: %s" % e)
    return {"results": res, "new": sum(r["new"] for r in res)}


@route("PUT", "/api/mailprefs", "viewer")
def mailprefs_put(h, user, b, q):
    try:
        p = compose.save_prefs(user["id"], b)
    except compose.TemplateError as e:
        raise ApiError(str(e))
    db.audit(user, "Mail-Format geändert")
    return {"prefs": p}


@route("POST", "/api/mailprefs/formats", "viewer")
def mailformat_save(h, user, b, q):
    """Aktuelles Format unter einem Namen speichern (z. B. „Calibri 11“) und verwenden."""
    try:
        f = compose.save_format(user["id"], body_str(b, "name"), b.get("prefs") or {})
    except compose.TemplateError as e:
        raise ApiError(str(e))
    db.audit(user, "Mail-Format gespeichert", f["active"])
    return {"formats": f, "prefs": compose.user_prefs(user["id"])}


@route("POST", "/api/mailprefs/formats/use", "viewer")
def mailformat_use(h, user, b, q):
    try:
        f = compose.use_format(user["id"], body_str(b, "name"))
    except compose.TemplateError as e:
        raise ApiError(str(e))
    db.audit(user, "Mail-Format gewechselt", f["active"])
    return {"formats": f, "prefs": compose.user_prefs(user["id"])}


@route("POST", "/api/mailprefs/formats/delete", "viewer")
def mailformat_delete(h, user, b, q):
    name = body_str(b, "name")
    try:
        f = compose.delete_format(user["id"], name)
    except compose.TemplateError as e:
        raise ApiError(str(e))
    db.audit(user, "Mail-Format gelöscht", name)
    return {"formats": f, "prefs": compose.user_prefs(user["id"])}


@route("POST", "/api/setup")
def setup(h, user, b, q):
    if not auth.needs_setup():
        raise ApiError("Die Einrichtung ist schon erledigt.", 409)
    if not secrets.compare_digest(body_str(b, "token").strip(), SETUP_TOKEN or ""):
        raise ApiError("Der Einrichtungs-Code stimmt nicht. Er steht im Startfenster des Servers.", 403)
    u = auth.create_user(body_str(b, "name"), body_str(b, "email"), body_str(b, "password"), "admin",
                         body_str(b, "mailbox") or None)
    db.audit(u, "Admin-Konto eingerichtet")
    if providers.get().name == "demo":
        providers.seed_demo(u["mailbox"])
    return h.start_session(*auth.login(u["email"], body_str(b, "password"), h.client_address[0]))


@route("POST", "/api/login")
def login(h, user, b, q):
    return h.start_session(*auth.login(body_str(b, "email"), body_str(b, "password"), h.client_address[0]))


@route("POST", "/api/login/id")
def login_id(h, user, b, q):
    return h.start_session(*auth.login_access_id(body_str(b, "access_id"), h.client_address[0]))


@route("POST", "/api/redeem")
def redeem(h, user, b, q):
    u = auth.redeem(body_str(b, "code"), body_str(b, "name"), body_str(b, "email"), body_str(b, "password"))
    if providers.get().name == "demo":
        providers.seed_demo(u["mailbox"])
    return h.start_session(*auth.login(u["email"], body_str(b, "password"), h.client_address[0]))


@route("POST", "/api/logout", "viewer")
def logout(h, user, b, q):
    auth.logout(h.token())
    h.extra_headers.append(("Set-Cookie", "%s=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict" % COOKIE))
    return {"ok": True}


@route("POST", "/api/password", "viewer")
def password(h, user, b, q):
    auth.change_password(user, body_str(b, "old"), body_str(b, "new"))
    return {"ok": True}


# ================================================================ Übersicht
@route("GET", "/api/overview", "viewer")
def overview(h, user, b, q):
    day = engine.start_of_day()
    routines = [engine.routine_row(r) for r in db.q(
        "SELECT r.*, u.name AS owner FROM routines r LEFT JOIN users u ON u.id=r.created_by "
        "WHERE r.status!='deleted' ORDER BY r.next_run IS NULL, r.next_run")]
    for r in routines:
        r["running"] = r["id"] in engine._running
    return {
        "stats": {
            "active": sum(1 for r in routines if r["status"] == "active"),
            "pending": db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='pending'")["n"],
            "sent_today": db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='sent' AND sent_at>=?", (day,))["n"],
            "errors": db.one("SELECT COUNT(*) AS n FROM outbox WHERE status='error'")["n"]
                      + db.one("SELECT COUNT(*) AS n FROM runs WHERE status='error' AND started>=?", (day - 6 * 86400,))["n"],
            "limit": int(db.setting("global_daily_limit") or 50),
        },
        "routines": routines,
        "runs": recent_runs(8),
        "activity": db.q("SELECT at, user_name, action, detail FROM audit ORDER BY id DESC LIMIT 12"),
    }


def recent_runs(limit, routine_id=None):
    sql = ("SELECT runs.id, runs.routine_id, runs.started_by, runs.started, runs.finished, runs.status, runs.found, "
           "runs.skipped, runs.queued, runs.sent, runs.error, routines.name AS routine FROM runs "
           "LEFT JOIN routines ON routines.id=runs.routine_id")
    args = []
    if routine_id:
        sql += " WHERE runs.routine_id=?"
        args.append(routine_id)
    return db.q(sql + " ORDER BY runs.id DESC LIMIT ?", args + [limit])


# ================================================================ Vorlagen
def template_input(b):
    t = {k: body_str(b, k) for k in ("name", "subject", "salutation", "body", "body_du", "closing")}
    t["name"] = t["name"].strip()[:80]
    if not t["name"] or not t["body"].strip():
        raise ApiError("Name und Text der Vorlage sind Pflicht.")
    bad = [k for k in compose.placeholders_in(t) if k not in compose.FIELDS]
    if bad:
        raise ApiError("Unbekannter Platzhalter: %s" % ", ".join("{{%s}}" % k for k in bad))
    return t


SAMPLE_FIELDS = {"vorname": "Anna", "nachname": "Becker", "name": "Anna Becker", "email": "anna.becker@example.com",
                 "firma": "Becker Bau GmbH", "betreff": "Angebot Lagerfläche Halle 3", "tage": "23"}


@route("GET", "/api/templates", "viewer")
def templates(h, user, b, q):
    rows = db.q("SELECT t.*, u.name AS author FROM templates t LEFT JOIN users u ON u.id=t.created_by ORDER BY t.name")
    for r in rows:
        r["used_by"] = db.one("SELECT COUNT(*) AS n FROM routines WHERE template_id=? AND status!='deleted'", (r["id"],))["n"]
    return {"templates": rows, "fields": compose.FIELDS}


@route("POST", "/api/templates/preview", "viewer")
def template_preview(h, user, b, q):
    t = {k: body_str(b, k) for k in ("subject", "salutation", "body", "body_du", "closing")}
    f = dict(SAMPLE_FIELDS, gesendet_am=compose.ddmmyyyy(time.time() - 23 * 86400), termin="03.12.2026 um 10:00 Uhr",
             heute=compose.ddmmyyyy(time.time()), absender=user["name"], auftrag="Projektleiter Bau", kunde="Becker Bau GmbH",
             kandidat="Anna Becker", stufe="1")
    du = bool(b.get("du"))
    contact = {"first_name": "Anna", "last_name": "Becker", "gender": "f", "address": "du" if du else "sie"}
    prefs = compose.user_prefs(user["id"])
    if isinstance(b.get("prefs"), dict):   # Vorschau mit noch nicht gespeicherten eigenen Einstellungen
        prefs.update({k: b["prefs"][k] for k in compose.PREF_KEYS if k in b["prefs"]})
    try:
        return compose.render(t, f, contact, sender_name=user["name"], prefs=prefs, du=du)
    except compose.TemplateError as e:
        raise ApiError(str(e))


@route("POST", "/api/templates", "staff")
def template_create(h, user, b, q):
    t = template_input(b)
    if db.one("SELECT id FROM templates WHERE name=?", (t["name"],)):
        raise ApiError("Eine Vorlage mit diesem Namen gibt es schon.")
    tid = db.x("INSERT INTO templates(name, subject, salutation, body, body_du, closing, created_by, updated) VALUES(?,?,?,?,?,?,?,?)",
               (t["name"], t["subject"], t["salutation"], t["body"], t["body_du"], t["closing"], user["id"], db.now()))
    db.audit(user, "Vorlage angelegt", t["name"])
    return db.one("SELECT * FROM templates WHERE id=?", (tid,))


@route("PUT", r"/api/templates/(\d+)", "staff")
def template_update(h, user, b, q, tid):
    t = template_input(b)
    if not db.one("SELECT id FROM templates WHERE id=?", (tid,)):
        raise ApiError("Vorlage nicht gefunden.", 404)
    if db.one("SELECT id FROM templates WHERE name=? AND id!=?", (t["name"], tid)):
        raise ApiError("Eine Vorlage mit diesem Namen gibt es schon.")
    db.x("UPDATE templates SET name=?, subject=?, salutation=?, body=?, body_du=?, closing=?, updated=? WHERE id=?",
         (t["name"], t["subject"], t["salutation"], t["body"], t["body_du"], t["closing"], db.now(), tid))
    db.audit(user, "Vorlage geändert", t["name"])
    return db.one("SELECT * FROM templates WHERE id=?", (tid,))


@route("DELETE", r"/api/templates/(\d+)", "staff")
def template_delete(h, user, b, q, tid):
    t = db.one("SELECT * FROM templates WHERE id=?", (tid,))
    if not t:
        raise ApiError("Vorlage nicht gefunden.", 404)
    if db.one("SELECT id FROM routines WHERE template_id=? AND status!='deleted'", (tid,)):
        raise ApiError("Die Vorlage wird noch von einer Routine benutzt.")
    db.x("DELETE FROM templates WHERE id=?", (tid,))
    db.audit(user, "Vorlage gelöscht", t["name"])
    return {"ok": True}


# ================================================================ Routinen
@route("GET", "/api/routines", "viewer")
def routines(h, user, b, q):
    rows = db.q("SELECT r.*, u.name AS owner, t.name AS template FROM routines r LEFT JOIN users u ON u.id=r.created_by "
                "LEFT JOIN templates t ON t.id=r.template_id WHERE r.status!='deleted' ORDER BY r.created DESC")
    out = []
    for r in rows:
        r = engine.routine_row(r)
        r["running"] = r["id"] in engine._running
        out.append(r)
    return {"routines": out, "modes": engine.MODES, "kinds": engine.KINDS,
            "defaults": {"params": engine.DEFAULT_PARAMS, "test": engine.TEST_DEFAULTS, "daily_limit": 20,
                         "mailbox": (getattr(providers.get(), "account", lambda: "")() or user.get("mailbox"))}}


@route("GET", r"/api/routines/(\d+)", "viewer")
def routine_get(h, user, b, q, rid):
    r = engine.get_routine(rid)
    if not r or r["status"] == "deleted":
        raise ApiError("Routine nicht gefunden.", 404)
    owner = db.one("SELECT name FROM users WHERE id=?", (r["created_by"],))
    r["owner"] = owner["name"] if owner else ""
    r["running"] = rid in engine._running
    r["trust"] = postfach.trust(rid)
    r["trust_needed"] = postfach.TRUST_STREAK
    return {"routine": r, "runs": recent_runs(20, rid)}


@route("POST", r"/api/routines/(\d+)/autonom", "admin")
def routine_autonomous(h, user, b, q, rid):
    """Vertrauen: eine bewährte Routine selbst senden lassen. Nur ein Admin in der Software, nie über Claude."""
    if getattr(h, "via_key", False):
        raise ApiError("Selbst senden lassen geht nur in der Software, nicht über Claude.", 403)
    r = engine.get_routine(rid)
    if not r or r["status"] != "active":
        raise ApiError("Nur aktive, freigegebene Routinen.")
    db.x("UPDATE routines SET mode='auto' WHERE id=?", (rid,))
    db.audit(user, "Routine sendet selbst", "#%d %s (%d Freigaben in Folge ohne Verwerfen)" % (rid, r["name"], postfach.trust(rid)))
    return engine.get_routine(rid)


@route("POST", "/api/routines", "staff")
def routine_create(h, user, b, q):
    return engine.save_routine(b, user)


@route("PUT", r"/api/routines/(\d+)", "staff")
def routine_update(h, user, b, q, rid):
    return engine.save_routine(b, user, rid)


@route("POST", r"/api/routines/(\d+)/approve", "staff")
def routine_approve(h, user, b, q, rid):
    if getattr(h, "via_key", False):     # Claude (MCP) kann nicht freigeben, nur ein Mensch in der Software
        raise ApiError("Freigeben geht nur in der Software, nicht über Claude.", 403)
    return engine.approve_routine(rid, user)


@route("POST", r"/api/routines/(\d+)/(pause|resume)", "staff")
def routine_status(h, user, b, q, rid, what):
    engine.set_status(rid, "paused" if what == "pause" else "active", user)
    return engine.get_routine(rid)


@route("DELETE", r"/api/routines/(\d+)", "staff")
def routine_delete(h, user, b, q, rid):
    engine.delete_routine(rid, user)
    return {"ok": True}


@route("POST", r"/api/routines/(\d+)/preview", "viewer")
def routine_preview(h, user, b, q, rid):
    r = engine.get_routine(rid)
    if not r:
        raise ApiError("Routine nicht gefunden.", 404)
    return engine.preview(r)


@route("GET", "/api/werkstatt", "viewer")
def werkstatt_list(h, user, b, q):
    from . import recruit, sorting
    return {"skripte": werkstatt.scripts(user), "bausteine": werkstatt.BAUSTEINE, "beispiel": werkstatt.BEISPIEL,
            "phasen": recruit.STAGE_LABEL, "kategorien": sorting.KEYS, "modes": engine.MODES,
            "darf_autonom": auth.is_admin(user)}


def _ws_get(user, rid):
    try:
        return werkstatt.get(user, rid)
    except PermissionError as e:
        raise ApiError(str(e), 403)
    except LookupError as e:
        raise ApiError(str(e), 404)


@route("GET", r"/api/werkstatt/(\d+)", "viewer")
def werkstatt_get(h, user, b, q, rid):
    r = _ws_get(user, rid)
    owner = db.one("SELECT name FROM users WHERE id=?", (r["created_by"],))
    r["owner"] = owner["name"] if owner else ""
    r["running"] = rid in engine._running
    return {"skript": r, "runs": recent_runs(10, rid)}


@route("GET", r"/api/werkstatt/(\d+)/versionen/(\d+)", "viewer")
def werkstatt_version(h, user, b, q, rid, vid):
    _ws_get(user, rid)
    try:
        return werkstatt.version(rid, vid)
    except LookupError as e:
        raise ApiError(str(e), 404)


@route("POST", "/api/werkstatt", "staff")
def werkstatt_create(h, user, b, q):
    return werkstatt.save(user, b)


@route("PUT", r"/api/werkstatt/(\d+)", "staff")
def werkstatt_update(h, user, b, q, rid):
    _ws_get(user, rid)
    return werkstatt.save(user, b, rid)


@route("POST", "/api/werkstatt/probelauf", "staff")
def werkstatt_try(h, user, b, q):
    """Probelauf mit dem Text aus dem Editor (auch ungespeichert). Legt nichts an, verschickt nichts."""
    try:
        params = werkstatt.normalize(b)
    except werkstatt.ScriptError as e:
        return {"ok": False, "fehler": str(e), "zeile": e.line, "mails": [], "uebersprungen": [], "bericht": [], "notizen": [],
                "ausgabe": [], "schritte": 0, "ms": 0}
    r = {"id": None, "kind": "skript", "params": params, "created_by": user["id"],
         "mailbox": (getattr(providers.get(), "account", lambda: "")() or user.get("mailbox") or user["email"]).lower()}
    if b.get("id"):
        old = _ws_get(user, int(b["id"]))
        r.update(id=old["id"], mailbox=old["mailbox"])
    ev = b.get("ereignis") if isinstance(b.get("ereignis"), dict) else None
    return werkstatt.preview(r, user, event=ev)


@route("POST", "/api/routines/preview", "staff")
def routine_preview_draft(h, user, b, q):
    """Vorschau für ein noch nicht gespeichertes Formular."""
    if b.get("kind") == "plan":
        try:
            plan = engine.plans.normalize(b.get("plan") or b.get("params"))
        except engine.plans.PlanError as e:
            raise ApiError(str(e))
        acc = getattr(providers.get(), "account", lambda: "")()
        return engine.preview({"id": None, "kind": "plan", "name": body_str(b, "name") or "Routine", "params": plan,
                               "mode": b.get("mode") or "review", "daily_limit": b.get("daily_limit") or 20,
                               "mailbox": (acc or b.get("mailbox") or user.get("mailbox") or user["email"]).lower()})
    test = b.get("kind") == "test_mail"
    r = {"kind": b.get("kind") or "no_reply", "template_id": b.get("template_id"),
         "params": engine.clean_test_params(b.get("params")) if test else engine.clean_params(b.get("params")),
         "mailbox": (b.get("mailbox") or user.get("mailbox") or user["email"]).lower()}
    if not db.one("SELECT id FROM templates WHERE id=?", (r["template_id"],)):
        raise ApiError("Bitte eine Vorlage wählen.")
    return engine.preview(r)


@route("POST", r"/api/routines/(\d+)/run", "staff")
def routine_run(h, user, b, q, rid):
    r = engine.get_routine(rid)
    if not r:
        raise ApiError("Routine nicht gefunden.", 404)
    if not auth.is_admin(user) and r["created_by"] != user["id"]:
        raise ApiError("Nur eigene Routinen starten.", 403)
    db.audit(user, "Routine von Hand gestartet", r["name"])
    run = engine.run_routine(rid, user["name"], user)
    return {"run": run}


# ================================================================ Läufe
@route("GET", "/api/runs", "viewer")
def runs(h, user, b, q):
    return {"runs": recent_runs(100)}


@route("GET", r"/api/runs/(\d+)", "viewer")
def run_get(h, user, b, q, run_id):
    r = db.one("SELECT runs.*, routines.name AS routine FROM runs LEFT JOIN routines ON routines.id=runs.routine_id "
               "WHERE runs.id=?", (run_id,))
    if not r:
        raise ApiError("Lauf nicht gefunden.", 404)
    r["log"] = json.loads(r["log"] or "[]")
    r["items"] = db.q("SELECT id, to_label, subject, status, error, sent_at FROM outbox WHERE run_id=? ORDER BY id", (run_id,))
    return r


# ================================================================ Freigaben
@route("GET", "/api/outbox", "viewer")
def outbox(h, user, b, q):
    status = (q.get("status") or ["pending"])[0]
    rows = db.q("SELECT o.id, o.routine_id, o.run_id, o.mailbox, o.to_label, o.subject, o.plain, o.html, o.fixes, "
                "o.status, o.created, o.sent_at, o.error, o.owner_id, COALESCE(r.name, 'Antwort aus dem Posteingang') AS routine, r.created_by FROM outbox o "
                "LEFT JOIN routines r ON r.id=o.routine_id WHERE o.status=? ORDER BY o.id DESC LIMIT 300", (status,))
    for r in rows:
        r["fixes"] = json.loads(r["fixes"] or "[]")
        if not isinstance(r["fixes"], list):   # Claude-Aufgabe: dort steht der Bezug, keine Hinweise
            r["fixes"] = []
        r["can_decide"] = engine.may_decide(r, user)
    return {"items": rows}


@route("POST", r"/api/outbox/(\d+)/(send|draft|discard|retry)", "staff")
def outbox_action(h, user, b, q, oid, action):
    if action == "discard":
        return engine.discard(oid, user)
    if action == "retry":
        return engine.retry(oid, user)
    return engine.deliver(oid, user, action)


@route("POST", "/api/outbox/bulk", "staff")
def outbox_bulk(h, user, b, q):
    action = b.get("action")
    if action not in ("send", "draft", "discard"):
        raise ApiError("Unbekannte Aktion.")
    ids = [int(i) for i in (b.get("ids") or [])][:200]
    results = []
    for oid in ids:
        try:
            results.append(engine.discard(oid, user) if action == "discard" else engine.deliver(oid, user, action))
        except engine.RoutineError as e:
            results.append({"id": oid, "status": "error", "error": str(e)})
    return {"results": results}


# ================================================================ Kontakte
@route("GET", "/api/contacts", "viewer")
def contacts(h, user, b, q):
    return {"contacts": db.q("SELECT * FROM contacts ORDER BY last_name, first_name, email")}


@route("POST", "/api/contacts", "staff")
def contact_save(h, user, b, q):
    email = body_str(b, "email").strip().lower()
    if "@" not in email:
        raise ApiError("Gültige E-Mail-Adresse angeben.")
    vals = {k: body_str(b, k).strip() for k in ("first_name", "last_name", "gender", "address", "title", "salutation", "company")}
    if vals["gender"] not in ("", "f", "m", "d"):
        raise ApiError("Geschlecht: f, m, d oder leer.")
    if vals["address"] not in ("", "sie", "du"):
        raise ApiError("Anrede: sie oder du.")
    db.x("INSERT INTO contacts(email, first_name, last_name, gender, address, title, salutation, company, no_reminders) "
         "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(email) DO UPDATE SET first_name=excluded.first_name, "
         "last_name=excluded.last_name, gender=excluded.gender, address=excluded.address, title=excluded.title, "
         "salutation=excluded.salutation, company=excluded.company, no_reminders=excluded.no_reminders",
         (email, vals["first_name"], vals["last_name"], vals["gender"], vals["address"] or "sie", vals["title"],
          vals["salutation"], vals["company"], 1 if b.get("no_reminders") else 0))
    db.audit(user, "Kontakt gespeichert", email)
    return db.one("SELECT * FROM contacts WHERE email=?", (email,))


@route("DELETE", r"/api/contacts/(.+)", "staff")
def contact_delete(h, user, b, q, email):
    from urllib.parse import unquote
    email = unquote(email).lower()
    db.x("DELETE FROM contacts WHERE email=?", (email,))
    db.audit(user, "Kontakt gelöscht", email)
    return {"ok": True}


# ================================================================ Team (Admin)
@route("GET", "/api/team", "admin")
def team(h, user, b, q):
    users = db.q("SELECT id, name, email, role, mailbox, active, created, access_created, last_login, "
                 "access_hash IS NOT NULL AS has_access_id, pw != '' AS has_password FROM users ORDER BY created")
    invites = db.q("SELECT i.id, i.label, i.role, i.created, i.expires, i.used_at, u.name AS used_by_name FROM invites i "
                   "LEFT JOIN users u ON u.id=i.used_by ORDER BY i.id DESC LIMIT 50")
    roles = {k: v for k, v in auth.ROLE_LABEL.items() if k != "dev" or auth.is_dev(user)}
    return {"users": users, "invites": invites, "roles": roles}


@route("POST", "/api/members", "admin")
def members_create(h, user, b, q):
    """Mehrere Mitarbeiter auf einmal anlegen; jeder bekommt seine Unitpool-Zugangs-ID (nur jetzt sichtbar)."""
    rows = b.get("members") or []
    if not isinstance(rows, list) or not rows:
        raise ApiError("Mindestens einen Mitarbeiter eintragen.")
    rows = [r for r in rows if isinstance(r, dict) and ((r.get("name") or "").strip() or (r.get("email") or "").strip())]
    emails = [(r.get("email") or "").strip().lower() for r in rows]
    if len(set(emails)) != len(emails):
        raise ApiError("Eine E-Mail-Adresse steht doppelt in der Liste.")
    for r in rows:   # erst alles prüfen, dann anlegen: keine halben Listen
        if not (r.get("name") or "").strip() or "@" not in (r.get("email") or ""):
            raise ApiError("Für jeden Mitarbeiter Name und E-Mail-Adresse angeben.")
        if db.one("SELECT id FROM users WHERE email=?", ((r.get("email") or "").strip().lower(),)):
            raise ApiError("Für %s gibt es schon ein Konto." % r["email"].strip())
        if r.get("role") == "dev" and not auth.is_dev(user):
            raise ApiError("Entwickler-Konten legt nur ein Entwickler an.", 403)
        if (r.get("role") or "staff") not in auth.ROLES:
            raise ApiError("Unbekannte Rolle.")
    out = []
    for r in rows[:50]:
        u, aid = auth.create_member(r["name"], r["email"], r.get("role") or "staff", user)
        if providers.get().name == "demo":
            providers.seed_demo(u["mailbox"])
        out.append({"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"], "access_id": aid})
    return {"members": out}


@route("POST", r"/api/users/(\d+)/access", "admin")
def user_new_access(h, user, b, q, uid):
    u = db.one("SELECT id, name, email, role FROM users WHERE id=?", (uid,))
    if u and u["role"] == "dev" and not auth.is_dev(user):
        raise ApiError("Die ID eines Entwicklers erneuert nur ein Entwickler.", 403)
    if not u:
        raise ApiError("Konto nicht gefunden.", 404)
    return dict(u, access_id=auth.issue_access_id(uid, user))


@route("POST", "/api/invites", "admin")
def invites_create(h, user, b, q):
    try:
        return {"codes": auth.create_invites(b.get("count") or 1, b.get("role") or "staff", body_str(b, "label"), user)}
    except ValueError:
        raise ApiError("Anzahl muss eine Zahl sein.")


@route("DELETE", r"/api/invites/(\d+)", "admin")
def invite_delete(h, user, b, q, iid):
    db.x("UPDATE invites SET expires=0 WHERE id=? AND used_by IS NULL", (iid,))
    db.audit(user, "Zugangscode zurückgezogen", str(iid))
    return {"ok": True}


@route("PUT", r"/api/users/(\d+)", "admin")
def user_update(h, user, b, q, uid):
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise ApiError("Konto nicht gefunden.", 404)
    role = b.get("role", u["role"])
    active = 1 if b.get("active", u["active"]) else 0
    mailbox = (body_str(b, "mailbox") or u["mailbox"] or u["email"]).strip().lower()
    if role not in auth.ROLES:
        raise ApiError("Unbekannte Rolle.")
    if (u["role"] == "dev" or role == "dev") and not auth.is_dev(user):
        raise ApiError("Entwickler-Konten ändert nur ein Entwickler.", 403)
    if uid == user["id"] and (auth.RANK[role] < auth.RANK[u["role"]] or not active):
        raise ApiError("Du kannst dir selbst keine Rechte nehmen und dich nicht sperren.")
    db.x("UPDATE users SET role=?, active=?, mailbox=? WHERE id=?", (role, active, mailbox, uid))
    if not active:
        db.x("DELETE FROM sessions WHERE user_id=?", (uid,))
    db.audit(user, "Konto geändert", "%s: %s, %s" % (u["name"], auth.ROLE_LABEL[role], "aktiv" if active else "gesperrt"))
    if providers.get().name == "demo":
        providers.seed_demo(mailbox)
    return {"ok": True}


# ================================================================ Einstellungen, Not-Aus, Protokoll
EDITABLE = ("company", "test_mode", "test_address", "internal_domains", "global_daily_limit", "font", "font_size", "salutation_style",
            "closing", "signature", "digest_to", "digest_time", "digest_mailbox", "backup_keep", "min_interval_seconds",
            "sort_enabled", "sort_ai", "sort_every_minutes")


@route("GET", "/api/settings", "viewer")
def settings_get(h, user, b, q):
    ok, info = providers.get().check()
    return {"settings": {k: db.setting(k) for k in EDITABLE + ("kill_switch", "last_backup", "last_digest")},
            "provider": {"name": providers.get().name, "label": providers.get().label, "ok": ok, "info": info},
            "assistant": dict(zip(("ok", "info"), assistant.available()))}


@route("PUT", "/api/settings", "admin")
def settings_put(h, user, b, q):
    changed = []
    for k in EDITABLE:
        if k in b:
            v = b[k]
            v = ("1" if v else "0") if k in ("test_mode", "sort_enabled", "sort_ai") else str(v)[:4000]
            if k in ("global_daily_limit", "backup_keep", "min_interval_seconds", "sort_every_minutes") and not v.isdigit():
                raise ApiError("Tageslimit und Anzahl Backups müssen Zahlen sein.")
            if k == "digest_time" and not re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", v):
                raise ApiError("Uhrzeit der Zusammenfassung bitte als HH:MM.")
            if db.setting(k) != v:
                db.set_setting(k, v)
                changed.append(k)
    if changed:
        db.audit(user, "Einstellungen geändert", ", ".join(changed))
    return settings_get(h, user, b, q)


@route("POST", "/api/digest/test", "admin")
def digest_test(h, user, b, q):
    """Zusammenfassung sofort an die eingetragene Adresse schicken (zum Ausprobieren)."""
    if not db.setting("digest_to").strip():
        raise ApiError("Erst eine Adresse für die Zusammenfassung eintragen und speichern.")
    db.set_setting("last_digest", "")
    old = db.setting("digest_time")
    db.set_setting("digest_time", "00:00")
    try:
        mail = engine.daily_digest(db.now())
    finally:
        db.set_setting("digest_time", old)
    if not mail:
        raise ApiError("Nicht verschickt (Not-Aus aktiv oder kein Absender-Postfach).")
    return {"ok": True, "subject": mail["subject"], "plain": mail["plain"]}


@route("POST", "/api/backup", "admin")
def backup_now(h, user, b, q):
    path = db.backup()
    db.audit(user, "Backup erstellt", os.path.basename(path))
    return {"ok": True, "file": os.path.basename(path)}


@route("POST", "/api/killswitch", "admin")
def killswitch(h, user, b, q):
    on = bool(b.get("on"))
    db.set_setting("kill_switch", "1" if on else "0")
    db.audit(user, "NOT-AUS " + ("aktiviert" if on else "gelöst"))
    return {"kill_switch": on}


@route("GET", "/api/audit", "viewer")
def audit_log(h, user, b, q):
    return {"entries": db.q("SELECT * FROM audit ORDER BY id DESC LIMIT 500")}


@route("POST", "/api/assistant", "staff")
def assistant_call(h, user, b, q):
    text = body_str(b, "text", 8000).strip()
    if len(text) < 5:
        raise ApiError("Bitte beschreibe die Routine in einem Satz.")
    try:
        return assistant.build_with_claude(text, user)     # legt die Routine an; läuft erst nach Freigabe
    except assistant.AssistantError as e:
        raise ApiError(str(e), 503)


# ================================================================ Server
def dispatch(h, method, path, query, user, body):
    """Passende Route suchen, Rechte prüfen, ausführen. Auch für Aufrufe aus dem Konnektor (/mcp)."""
    for m, rx, role, fn in ROUTES:
        hit = rx.match(path)
        if m == method and hit:
            if role:
                need(user, role, method, path)
            args = [int(a) if a and a.isdigit() else a for a in hit.groups()]
            return fn(h, user, body, parse_qs(query), *args)
    raise ApiError("Unbekannte Adresse.", 404)


class KeyCaller:
    """Steht für einen Aufruf über den Konnektor: gilt wie ein API-Schlüssel (kann also z. B. nichts freigeben)."""
    via_key = True

    def __init__(self, handler):
        self.headers, self.client_address, self.extra_headers = handler.headers, handler.client_address, []


def internal_call(handler, user):
    """Für mcp_server.call: Werkzeug-Aufrufe direkt an die API, mit den Rechten des verbundenen Nutzers."""
    def call(method, path, body=None):
        url = urlparse(path)
        try:
            res = dispatch(KeyCaller(handler), method, url.path, url.query, user, body or {})
        except (ApiError, auth.AuthError, engine.RoutineError, compose.TemplateError, plans.PlanError) as e:
            raise mcp_server.ApiError(str(e))
        if isinstance(res, FileResponse):
            raise mcp_server.ApiError("Dateien gehen über Claude nicht.")
        return json.loads(json.dumps(res, ensure_ascii=False))
    return call


class Handler(BaseHTTPRequestHandler):
    server_version = "Unitpool-Mailassistant/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("UNITPOOL_LOG") == "1":
            super().log_message(fmt, *args)

    def token(self):
        c = cookies.SimpleCookie(self.headers.get("Cookie") or "")
        return c[COOKIE].value if COOKIE in c else None

    def start_session(self, token, user):
        flags = "Path=/; HttpOnly; SameSite=Strict; Max-Age=%d" % (config.SESSION_DAYS * 86400)
        if config.SECURE_COOKIE:
            flags += "; Secure"
        self.extra_headers.append(("Set-Cookie", "%s=%s; %s" % (COOKIE, token, flags)))
        return {"user": user}

    def send(self, code, data, ctype="application/json; charset=utf-8"):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                             "frame-src 'self' data:; frame-ancestors 'none'")
        self.send_header("Cache-Control", "no-store" if ctype.startswith("application/json") or self.path.startswith("/api/files/") else "no-cache")
        for k, v in self.extra_headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def static(self, path):
        rel = "index.html" if path in ("/", "") else path[len("/static/"):] if path.startswith("/static/") else None
        if rel is None:
            return False
        full = os.path.normpath(os.path.join(config.STATIC_DIR, rel))
        if not full.startswith(config.STATIC_DIR) or not os.path.isfile(full):
            return False
        with open(full, "rb") as f:
            data = f.read()
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send(200, data, ctype)
        return True

    def handle_any(self, method):
        self.extra_headers = []
        url = urlparse(self.path)
        if url.path == "/mcp" or url.path.startswith(("/oauth/", "/.well-known/")):
            return self.handle_connector(method, url)
        try:
            if method == "GET" and not url.path.startswith("/api/"):
                if not self.static(url.path):
                    self.send(404, b"Nicht gefunden", "text/plain; charset=utf-8")
                return
            body = {}
            authz = self.headers.get("Authorization") or ""
            bearer = authz[7:].strip() if authz.lower().startswith("bearer ") else None
            self.via_key = bool(bearer)
            if method in ("POST", "PUT", "DELETE"):
                # CSRF-Schutz für Browser; ein API-Schlüssel wird vom Browser nie automatisch mitgeschickt
                if not bearer and self.headers.get("X-Requested-With") != "unitpool":
                    raise ApiError("Ungültige Anfrage.", 403)
                n = int(self.headers.get("Content-Length") or 0)
                if (self.headers.get("Content-Type") or "").startswith("application/octet-stream"):
                    if n > chat.MAX_FILE:   # Datei-Upload als rohe Bytes, Name im Kopf (URL-kodiert)
                        raise ApiError("Die Datei ist zu groß (höchstens 25 MB).", 413)
                    body = {"_raw": self.rfile.read(n) if n else b"",
                            "_name": unquote(self.headers.get("X-Filename") or ""),
                            "_caption": unquote(self.headers.get("X-Caption") or "")[:chat.MAX_BODY]}
                    n = 0
                elif n > 1_000_000:
                    raise ApiError("Anfrage zu groß.", 413)
                if n:
                    try:
                        body = json.loads(self.rfile.read(n).decode("utf-8"))
                    except ValueError:
                        raise ApiError("Ungültiges JSON.")
                if not isinstance(body, dict):
                    raise ApiError("Ungültige Anfrage.")
            if bearer:
                user = auth.user_for_api_key(bearer)
                if not user:
                    raise ApiError("API-Schlüssel ungültig oder widerrufen.", 401)
            else:
                user = auth.user_for(self.token())
            res = dispatch(self, method, url.path, url.query, user, body)
            if isinstance(res, FileResponse):
                disp = "inline" if res.inline else "attachment"
                self.extra_headers.append(("Content-Disposition", "%s; filename*=UTF-8''%s" % (disp, quote(res.name))))
                self.extra_headers.append(("Content-Security-Policy", "default-src 'none'; img-src 'self'; sandbox"))
                self.send(200, res.data, res.ctype)
            else:
                self.send(200, res)
        except ApiError as e:
            self.send(e.code, {"error": str(e)})
        except (auth.AuthError, engine.RoutineError, compose.TemplateError) as e:
            self.send(400, {"error": str(e)})
        except Exception:
            traceback.print_exc()
            self.send(500, {"error": "Interner Fehler. Details stehen im Server-Fenster."})

    def handle_connector(self, method, url):
        """Konnektor für die Claude-App: OAuth-Anmeldung und MCP unter /mcp."""
        path = url.path
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 1_000_000:
                return self.send(413, {"error": "request_too_large"})
            raw = self.rfile.read(n) if n else b""
            if path.startswith("/.well-known/oauth-protected-resource") and method == "GET":
                return self.send(200, connector.resource_metadata(self.headers))
            if path in ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration") and method == "GET":
                return self.send(200, connector.server_metadata(self.headers))
            if path == "/oauth/register" and method == "POST":
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except ValueError:
                    raise connector.OAuthError("invalid_client_metadata", "Ungültiges JSON.")
                if not isinstance(body, dict):
                    raise connector.OAuthError("invalid_client_metadata", "Ungültige Anfrage.")
                return self.send(201, connector.register(body))
            if path == "/oauth/authorize":
                return self.oauth_authorize(method, url, raw)
            if path == "/oauth/token" and method == "POST":
                self.extra_headers.append(("Pragma", "no-cache"))
                return self.send(200, connector.token(connector.parse_form(raw, self.headers.get("Content-Type"))))
            if path == "/mcp":
                return self.mcp(method, raw)
            return self.send(404, {"error": "not_found"})
        except connector.OAuthError as e:
            return self.send(e.code, {"error": e.error, "error_description": e.description})
        except Exception:
            traceback.print_exc()
            return self.send(500, {"error": "server_error"})

    def oauth_authorize(self, method, url, raw):
        issuer = connector.base_url(self.headers)
        params = {k: v[0] for k, v in parse_qs(url.query).items()} if method == "GET" else connector.parse_form(raw, "")
        try:
            c, _ = connector.check_authorize(params)
        except connector.OAuthError as e:
            return self.send(400, connector.error_page(e.description), "text/html; charset=utf-8")
        if method == "GET":
            return self.send(200, connector.page(params, c["name"]), "text/html; charset=utf-8")
        if method != "POST":
            return self.send(405, {"error": "method_not_allowed"})
        if params.get("decision") == "deny":
            target = connector.deny(params, issuer)
        else:
            try:
                target = connector.approve(params, params.get("access_id"), self.client_address[0], issuer)
            except auth.AuthError as e:
                return self.send(200, connector.page(params, c["name"], str(e)), "text/html; charset=utf-8")
        self.extra_headers.append(("Location", target))
        return self.send(302, b"", "text/plain; charset=utf-8")

    def mcp(self, method, raw):
        if not connector.origin_ok(self.headers):
            return self.send(403, {"error": "origin_not_allowed"})
        authz = self.headers.get("Authorization") or ""
        tok = authz[7:].strip() if authz.lower().startswith("bearer ") else ""
        user = connector.user_for_token(tok)
        if not user:
            self.extra_headers.append(("WWW-Authenticate", connector.www_authenticate(self.headers, "invalid_token" if tok else None)))
            return self.send(401, {"error": "invalid_token" if tok else "unauthorized"})
        if not auth.has(user, "claude"):
            return self.send(403, {"error": "insufficient_scope", "error_description": "Konto darf Claude nicht nutzen."})
        if method != "POST":
            self.extra_headers.append(("Allow", "POST"))
            return self.send(405, {"error": "method_not_allowed"})
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            return self.send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
        mcp_server._local.dispatch = internal_call(self, user)
        try:
            if isinstance(msg, list):
                out = [r for r in (mcp_server.handle(m) for m in msg if isinstance(m, dict)) if r is not None]
            else:
                out = mcp_server.handle(msg) if isinstance(msg, dict) else None
        finally:
            mcp_server._local.dispatch = None
        if not out:
            return self.send(202, b"", "application/json")
        return self.send(200, out)

    def do_GET(self):
        self.handle_any("GET")

    def do_HEAD(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")

    def do_PUT(self):
        self.handle_any("PUT")

    def do_DELETE(self):
        self.handle_any("DELETE")


def make_server(host=None, port=None):
    global SETUP_TOKEN
    SETUP_TOKEN = os.environ.get("UNITPOOL_SETUP_TOKEN") or "-".join(
        "".join(secrets.choice(auth.CODE_ALPHABET) for _ in range(4)) for _ in range(3))
    return Server((host or config.HOST, port if port is not None else config.PORT), Handler)


class Server(ThreadingHTTPServer):
    """Unter Windows hieße allow_reuse_address, dass ein zweiter Start denselben Port bekommt und still der alte
    Server antwortet (andere Daten, andere Zugangs-ID). Deshalb dort exklusiv binden: der zweite Start bricht ab."""
    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
