"""Konten, Einmal-Codes und Sitzungen. Passwörter nur als scrypt-Hash."""
import hashlib
import hmac
import secrets
import time

from . import config, db

ROLES = ("dev", "admin", "staff", "viewer", "gast")
ROLE_LABEL = {"dev": "Entwickler", "admin": "Admin", "staff": "Mitarbeiter", "viewer": "Leser", "gast": "Gast"}
RANK = {"gast": 0, "viewer": 1, "staff": 2, "admin": 3, "dev": 4}

# Rechte je Rolle. Admin und Dev verwalten sie unter Verwaltung → Rechte; Devs haben immer alles,
# Admins behalten immer "team" und "rechte" (damit sich niemand aussperrt), nur ein Dev ändert die Admin-Rolle.
PERMS = [
    ("mail", "Mail-Assistant", "Mail-Assistant ansehen"),
    ("mail.bearbeiten", "Mail-Assistant", "Routinen und Vorlagen bearbeiten, Freigaben senden"),
    ("chat", "Chat", "Chat nutzen (Kanäle, Gruppen, Dateien)"),
    ("chat.kanaele", "Chat", "Kanäle für alle anlegen"),
    ("kalender", "Kalender", "Kalender ansehen"),
    ("kalender.bearbeiten", "Kalender", "Termine anlegen und ändern"),
    ("datenbank", "Datenbank", "Kandidaten, Kunden und Aufträge ansehen"),
    ("datenbank.bearbeiten", "Datenbank", "Anlegen und ändern, Pipeline, Notizen, Dokumente"),
    ("datenbank.export", "Datenbank", "Datenschutz-Auskunft exportieren"),
    ("datenbank.loeschen", "Datenbank", "Kandidaten, Aufträge und Kunden endgültig löschen"),
    ("claude", "Claude", "Claude nutzen (Chat, Claude-Zugang, Absprachen)"),
    ("protokoll", "Verwaltung", "Protokoll ansehen"),
    ("notaus", "Verwaltung", "Not-Aus auslösen und lösen"),
    ("einstellungen", "Verwaltung", "Einstellungen der Software ändern"),
    ("team", "Verwaltung", "Team und Zugangs-IDs verwalten"),
    ("rechte", "Verwaltung", "Rechte der Rollen verwalten"),
]
PERM_KEYS = [p[0] for p in PERMS]
ADMIN_FIXED = {"team", "rechte"}
DEFAULT_RIGHTS = {
    "admin": set(PERM_KEYS),
    "staff": {"mail", "mail.bearbeiten", "chat", "chat.kanaele", "kalender", "kalender.bearbeiten", "datenbank",
              "datenbank.bearbeiten", "datenbank.export", "claude", "protokoll"},
    "viewer": {"mail", "chat", "kalender", "datenbank", "claude", "protokoll"},
    "gast": {"chat", "kalender"},
}
EDITABLE_BY = {"dev": ("admin", "staff", "viewer", "gast"), "admin": ("staff", "viewer", "gast")}


def rights():
    """Aktuelle Rechte je Rolle (gespeicherte Einstellung, sonst Standard)."""
    import json
    out = {r: set(v) for r, v in DEFAULT_RIGHTS.items()}
    try:
        saved = json.loads(db.setting("rights") or "{}")
    except ValueError:
        saved = {}
    for role, perms in saved.items():
        if role in out and isinstance(perms, list):
            out[role] = {p for p in perms if p in PERM_KEYS}
    out["admin"] |= ADMIN_FIXED
    out["dev"] = set(PERM_KEYS)
    return out


def has(u, perm):
    if not u:
        return False
    if u.get("role") == "dev":
        return True
    return perm in rights().get(u.get("role"), set())


def perms_of(u):
    return sorted(rights().get(u["role"], set())) if u else []


def set_rights(user, data):
    import json
    allowed = EDITABLE_BY.get(user["role"])
    if not allowed:
        raise AuthError("Rechte verwalten nur Admins und Entwickler.")
    cur = rights()
    changed = []
    for role, perms in (data or {}).items():
        if role not in ROLES or role == "dev":
            continue
        if role not in allowed:
            raise AuthError("Die Rechte der Rolle %s ändert nur ein Entwickler." % ROLE_LABEL[role])
        new = {p for p in perms if p in PERM_KEYS}
        if role == "admin":
            new |= ADMIN_FIXED
        if new != cur[role]:
            changed.append("%s: %s" % (ROLE_LABEL[role], ", ".join(sorted(new)) or "nichts"))
            cur[role] = new
    db.set_setting("rights", json.dumps({r: sorted(v) for r, v in cur.items() if r != "dev"}))
    for c in changed:
        db.audit(user, "Rechte geändert", c)
    return rights()


def is_admin(u):
    """Admin oder Entwickler (Dev). Devs dürfen alles, was Admins dürfen, und zusätzlich Devs verwalten."""
    return bool(u) and u.get("role") in ("admin", "dev")


def is_dev(u):
    return bool(u) and u.get("role") == "dev"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # ohne 0/O, 1/I
_fails = {}


class AuthError(Exception):
    pass


def hash_pw(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return "scrypt$%s$%s" % (salt.hex(), h.hex())


def check_pw(pw, stored):
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1)
        return hmac.compare_digest(calc.hex(), h)
    except (ValueError, AttributeError):
        return False


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def check_password_rules(pw):
    if len(pw or "") < 10:
        raise AuthError("Das Passwort braucht mindestens 10 Zeichen.")


def public(u):
    if not u:
        return None
    p = {k: u[k] for k in ("id", "name", "email", "role", "mailbox", "active", "created")}
    p["has_access_id"] = bool(u.get("access_hash"))
    p["has_password"] = bool(u.get("pw"))
    p["access_created"] = u.get("access_created")
    p["last_login"] = u.get("last_login")
    return p


# ---------------------------------------------------------------- Unitpool-Zugangs-IDs
# Die Zugangs-ID ist Benutzername und Passwort in einem: 16 Zeichen aus 32 (80 Bit Zufall),
# gespeichert nur als Hash, jederzeit erneuerbar. Anzeige nur einmal beim Erzeugen.
def new_access_id():
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(16))
    return "UP-" + "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def norm_access_id(value):
    c = "".join(ch for ch in (value or "").upper() if ch.isalnum())
    if c.startswith("UP") and len(c) == 18:
        c = c[2:]
    return "UP-" + "-".join(c[i:i + 4] for i in range(0, 16, 4)) if len(c) == 16 else ""


def access_hash(access_id):
    return sha("access:" + access_id)


def issue_access_id(uid, by):
    """Neue Zugangs-ID für ein Konto. Die alte wird sofort ungültig, offene Sitzungen enden."""
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise AuthError("Konto nicht gefunden.")
    aid = new_access_id()
    db.x("UPDATE users SET access_hash=?, access_created=? WHERE id=?", (access_hash(aid), db.now(), uid))
    if not by or by.get("id") != uid:   # wer sich selbst eine neue ID gibt, bleibt angemeldet
        db.x("DELETE FROM sessions WHERE user_id=?", (uid,))
    db.audit(by, "Zugangs-ID ausgegeben", u["name"])
    return aid


def create_member(name, email, role, by, mailbox=None):
    """Mitarbeiter anlegen: Konto ohne Passwort, Anmeldung nur mit der Zugangs-ID."""
    name, email = (name or "").strip(), (email or "").strip().lower()
    if not name or "@" not in email:
        raise AuthError("Für jeden Mitarbeiter Name und E-Mail-Adresse angeben.")
    if role not in ROLES:
        raise AuthError("Unbekannte Rolle.")
    if db.one("SELECT id FROM users WHERE email=?", (email,)):
        raise AuthError("Für %s gibt es schon ein Konto." % email)
    uid = db.x("INSERT INTO users(name, email, role, pw, mailbox, created) VALUES(?,?,?,?,?,?)",
               (name, email, role, "", (mailbox or email).strip().lower(), db.now()))
    db.audit(by, "Mitarbeiter angelegt", "%s (%s)" % (name, ROLE_LABEL[role]))
    aid = issue_access_id(uid, by)
    return public(db.one("SELECT * FROM users WHERE id=?", (uid,))), aid


def _start(u):
    token = secrets.token_urlsafe(32)
    db.x("INSERT INTO sessions(token_hash, user_id, created, expires) VALUES(?,?,?,?)",
         (sha(token), u["id"], db.now(), db.now() + config.SESSION_DAYS * 86400))
    db.x("UPDATE users SET last_login=? WHERE id=?", (db.now(), u["id"]))
    return token, public(db.one("SELECT * FROM users WHERE id=?", (u["id"],)))


def login_access_id(value, ip=""):
    key = "id|%s" % ip
    aid = norm_access_id(value)
    if config.DEMO_LOGIN_HASH and aid and hmac.compare_digest(access_hash(aid), config.DEMO_LOGIN_HASH):
        from . import demo                 # nur Vorführ-Version: feste Dev-ID gilt immer, ohne Sperre nach Fehlversuchen
        u = demo.ensure_dev()
        _fails.pop(key, None)
        db.audit(u, "Angemeldet (Vorführ-Dev-ID)")
        return _start(u)
    if _throttled(key):
        raise AuthError("Zu viele Fehlversuche. Bitte 15 Minuten warten.")
    u = db.one("SELECT * FROM users WHERE access_hash=?", (access_hash(aid),)) if aid else None
    if not u or not u["active"]:
        _fails.setdefault(key, []).append(time.time())
        raise AuthError("Diese Zugangs-ID ist ungültig oder gesperrt.")
    _fails.pop(key, None)
    db.audit(u, "Angemeldet (Zugangs-ID)")
    return _start(u)


def needs_setup():
    return db.one("SELECT COUNT(*) AS n FROM users")["n"] == 0


def create_user(name, email, pw, role, mailbox=None):
    name, email = (name or "").strip(), (email or "").strip().lower()
    if not name or "@" not in email:
        raise AuthError("Name und gültige E-Mail-Adresse angeben.")
    if role not in ROLES:
        raise AuthError("Unbekannte Rolle.")
    check_password_rules(pw)
    if db.one("SELECT id FROM users WHERE email=?", (email,)):
        raise AuthError("Für diese Adresse gibt es schon ein Konto.")
    uid = db.x("INSERT INTO users(name, email, role, pw, mailbox, created) VALUES(?,?,?,?,?,?)",
               (name, email, role, hash_pw(pw), (mailbox or email).strip().lower(), db.now()))
    return public(db.one("SELECT * FROM users WHERE id=?", (uid,)))


def new_code():
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(12))
    return "UP-%s-%s-%s" % (raw[:4], raw[4:8], raw[8:])


def norm_code(code):
    c = "".join(ch for ch in (code or "").upper() if ch.isalnum())
    if c.startswith("UP"):
        c = c[2:]
    return "UP-%s-%s-%s" % (c[:4], c[4:8], c[8:12]) if len(c) == 12 else ""


def create_invites(count, role, label, by):
    if role not in ROLES:
        raise AuthError("Unbekannte Rolle.")
    count = max(1, min(int(count or 1), 20))
    out = []
    for i in range(count):
        code = new_code()
        lab = (label or "Zugang") + (" %d" % (i + 1) if count > 1 else "")
        iid = db.x("INSERT INTO invites(code_hash, label, role, created_by, created, expires) VALUES(?,?,?,?,?,?)",
                   (sha(code), lab, role, by["id"], db.now(), db.now() + config.INVITE_DAYS * 86400))
        out.append({"id": iid, "code": code, "label": lab, "role": role})
    db.audit(by, "Zugangscodes erstellt", "%d × %s" % (count, ROLE_LABEL[role]))
    return out


def redeem(code, name, email, pw):
    code = norm_code(code)
    inv = db.one("SELECT * FROM invites WHERE code_hash=?", (sha(code),)) if code else None
    if not inv or inv["used_by"] or inv["expires"] < db.now():
        raise AuthError("Der Code ist ungültig, abgelaufen oder schon benutzt.")
    user = create_user(name, email, pw, inv["role"])
    db.x("UPDATE invites SET used_by=?, used_at=? WHERE id=?", (user["id"], db.now(), inv["id"]))
    db.audit(user, "Konto über Zugangscode angelegt", inv["label"] or "")
    return user


def _throttled(key):
    now = time.time()
    hits = [t for t in _fails.get(key, []) if now - t < 900]
    _fails[key] = hits
    return len(hits) >= 10


def login(email, pw, ip=""):
    key = "%s|%s" % (ip, (email or "").lower())
    if _throttled(key):
        raise AuthError("Zu viele Fehlversuche. Bitte 15 Minuten warten.")
    u = db.one("SELECT * FROM users WHERE email=?", ((email or "").strip().lower(),))
    if not u or not u["active"] or not check_pw(pw or "", u["pw"]):
        _fails.setdefault(key, []).append(time.time())
        raise AuthError("E-Mail oder Passwort stimmt nicht.")
    _fails.pop(key, None)
    db.audit(u, "Angemeldet")
    return _start(u)


def user_for(token):
    if not token:
        return None
    s = db.one("SELECT * FROM sessions WHERE token_hash=?", (sha(token),))
    if not s or s["expires"] < db.now():
        return None
    u = db.one("SELECT * FROM users WHERE id=? AND active=1", (s["user_id"],))
    return public(u)


def create_api_key(user, name):
    """Persönlicher Schlüssel für Claude (MCP). Hat dieselben Rechte wie das Konto. Nur einmal sichtbar."""
    key = "upk_" + secrets.token_urlsafe(32)
    kid = db.x("INSERT INTO api_keys(user_id, name, key_hash, prefix, created) VALUES(?,?,?,?,?)",
               (user["id"], (name or "Claude").strip()[:60], sha(key), key[:10], db.now()))
    db.audit(user, "API-Schlüssel erstellt", (name or "Claude").strip()[:60])
    return {"id": kid, "key": key, "prefix": key[:10]}


def user_for_api_key(key):
    if not key or not key.startswith("upk_"):
        return None
    k = db.one("SELECT * FROM api_keys WHERE key_hash=? AND revoked=0", (sha(key),))
    if not k:
        return None
    if not k["last_used"] or db.now() - k["last_used"] > 60:
        db.x("UPDATE api_keys SET last_used=? WHERE id=?", (db.now(), k["id"]))
    return public(db.one("SELECT * FROM users WHERE id=? AND active=1", (k["user_id"],)))


def revoke_api_key(user, kid):
    k = db.one("SELECT * FROM api_keys WHERE id=?", (kid,))
    if not k or (k["user_id"] != user["id"] and not is_admin(user)):
        raise AuthError("Schlüssel nicht gefunden.")
    db.x("UPDATE api_keys SET revoked=1 WHERE id=?", (kid,))
    db.audit(user, "API-Schlüssel widerrufen", k["name"] or "")


def logout(token):
    if token:
        db.x("DELETE FROM sessions WHERE token_hash=?", (sha(token),))


def change_password(user, old, new):
    u = db.one("SELECT * FROM users WHERE id=?", (user["id"],))
    if u["pw"] and not check_pw(old or "", u["pw"]):
        raise AuthError("Das bisherige Passwort stimmt nicht.")
    check_password_rules(new)
    db.x("UPDATE users SET pw=? WHERE id=?", (hash_pw(new), u["id"]))
    db.x("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    db.audit(user, "Passwort geändert")
