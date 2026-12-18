"""SQLite-Speicher. Eine Datei, keine Zusatzsoftware."""
import json
import os
import sqlite3
import time

from . import config

PATH = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL COLLATE NOCASE,
  role TEXT NOT NULL, pw TEXT NOT NULL, mailbox TEXT, active INTEGER NOT NULL DEFAULT 1, created INTEGER);
CREATE TABLE IF NOT EXISTS invites(
  id INTEGER PRIMARY KEY, code_hash TEXT UNIQUE NOT NULL, label TEXT, role TEXT NOT NULL,
  created_by INTEGER, created INTEGER, expires INTEGER, used_by INTEGER, used_at INTEGER);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created INTEGER, expires INTEGER);
CREATE TABLE IF NOT EXISTS api_keys(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT, key_hash TEXT UNIQUE NOT NULL, prefix TEXT,
  created INTEGER, last_used INTEGER, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS templates(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, subject TEXT, salutation TEXT, body TEXT,
  closing TEXT, created_by INTEGER, updated INTEGER);
CREATE TABLE IF NOT EXISTS contacts(
  email TEXT PRIMARY KEY COLLATE NOCASE, first_name TEXT, last_name TEXT, gender TEXT, address TEXT,
  title TEXT, salutation TEXT, company TEXT, no_reminders INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS routines(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, params TEXT, template_id INTEGER,
  mode TEXT NOT NULL, schedule TEXT, daily_limit INTEGER NOT NULL DEFAULT 20, status TEXT NOT NULL,
  mailbox TEXT, created_by INTEGER, approved_by INTEGER, created INTEGER, updated INTEGER,
  next_run INTEGER, last_run INTEGER);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY, routine_id INTEGER, started_by TEXT, started INTEGER, finished INTEGER,
  status TEXT, found INTEGER DEFAULT 0, skipped INTEGER DEFAULT 0, queued INTEGER DEFAULT 0,
  sent INTEGER DEFAULT 0, log TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS outbox(
  id INTEGER PRIMARY KEY, run_id INTEGER, routine_id INTEGER, mailbox TEXT, conversation_id TEXT,
  message_id TEXT, to_json TEXT, to_label TEXT, subject TEXT, plain TEXT, html TEXT, fixes TEXT,
  status TEXT NOT NULL, created INTEGER, decided_by INTEGER, decided_at INTEGER, sent_at INTEGER, error TEXT);
CREATE INDEX IF NOT EXISTS outbox_conv ON outbox(conversation_id);
CREATE INDEX IF NOT EXISTS outbox_status ON outbox(status);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, at INTEGER, user_id INTEGER, user_name TEXT, action TEXT, detail TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
  BEGIN SELECT RAISE(ABORT, 'Protokoll ist unveränderlich'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
  BEGIN SELECT RAISE(ABORT, 'Protokoll ist unveränderlich'); END;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS demo_messages(
  id TEXT PRIMARY KEY, mailbox TEXT, conversation_id TEXT, direction TEXT, from_email TEXT,
  from_name TEXT, to_json TEXT, subject TEXT, at INTEGER, auto INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS mail_prefs(user_id INTEGER PRIMARY KEY, data TEXT NOT NULL);
"""

DEFAULT_SETTINGS = {
    "company": "Unitpool",
    "kill_switch": "0",
    "test_mode": "1",            # sicherer Start: alles geht an die Testadresse
    "test_address": "",
    "internal_domains": "",
    "global_daily_limit": "50",
    "font": "Calibri",
    "font_size": "11pt",
    "closing": "Freundliche Grüße",
    "salutation_style": "sehr_geehrt",   # sehr_geehrt: „Sehr geehrte Frau …“, guten_tag: „Guten Tag Frau …“
    "signature": "",
    "digest_to": "",             # Tageszusammenfassung an diese Adresse(n), leer = aus
    "digest_time": "07:30",
    "digest_mailbox": "",        # Absender-Postfach der Zusammenfassung, leer = erster Admin
    "last_digest": "",
    "last_backup": "",
    "backup_keep": "14",
    "min_interval_seconds": "60",   # kürzester Abstand, den eine Routine haben darf (Admin)
}


def backup(dest_dir=None, keep=None):
    """Konsistente Kopie der Datenbank (SQLite-Backup-API), alte Kopien werden aufgeräumt."""
    import sqlite3 as _s
    dest_dir = dest_dir or os.path.join(os.path.dirname(PATH), "backups")
    os.makedirs(dest_dir, exist_ok=True)
    name = time.strftime("unitpool-%Y%m%d-%H%M%S.db")
    dest = os.path.join(dest_dir, name)
    src, dst = connect(), _s.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    keep = int(keep or setting("backup_keep") or 14)
    files = sorted(f for f in os.listdir(dest_dir) if f.startswith("unitpool-") and f.endswith(".db"))
    for old in files[:-keep] if keep > 0 else []:
        os.remove(os.path.join(dest_dir, old))
    return dest


def init(path=None):
    global PATH
    PATH = path or os.path.join(config.DATA_DIR, "unitpool.db")
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    c = connect()
    try:
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(users)")}
        for col, typ in (("access_hash", "TEXT"), ("access_created", "INTEGER"), ("last_login", "INTEGER")):
            if col not in cols:   # Nachrüsten für bestehende Datenbanken
                c.execute("ALTER TABLE users ADD COLUMN %s %s" % (col, typ))
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_access ON users(access_hash)")
        for table, col, typ in (("templates", "body_du", "TEXT"), ("demo_messages", "body", "TEXT")):
            if col not in {r[1] for r in c.execute("PRAGMA table_info(%s)" % table)}:
                c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, typ))
        c.execute("PRAGMA journal_mode=WAL")
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
    finally:
        c.close()
    from . import calendar_, chat, connector, recruit, sorting   # Chat, Kalender, Konnektor, Recruiting-Datenbank, Sortierung
    chat.init()
    sorting.init()
    from . import postfach, werkstatt
    postfach.init()
    werkstatt.init()
    connector.init()
    calendar_.init()
    recruit.init()


def connect():
    c = sqlite3.connect(PATH, timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def q(sql, args=()):
    c = connect()
    try:
        return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally:
        c.close()


def one(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


def x(sql, args=()):
    c = connect()
    try:
        return c.execute(sql, args).lastrowid
    finally:
        c.close()


def now():
    return int(time.time())


def setting(key):
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else DEFAULT_SETTINGS.get(key, "")


def settings():
    s = dict(DEFAULT_SETTINGS)
    s.update({r["key"]: r["value"] for r in q("SELECT key, value FROM settings")})
    return s


def set_setting(key, value):
    x("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
      (key, str(value)))


def audit(user, action, detail=""):
    x("INSERT INTO audit(at, user_id, user_name, action, detail) VALUES(?,?,?,?,?)",
      (now(), (user or {}).get("id"), (user or {}).get("name") or "System", action,
       detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)))
