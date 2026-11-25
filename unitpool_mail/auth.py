"""Konten, Einmal-Codes und Sitzungen. Passwörter nur als scrypt-Hash."""
import hashlib
import hmac
import secrets
import time

from . import config, db

ROLES = ("admin", "staff", "viewer")
ROLE_LABEL = {"admin": "Admin", "staff": "Mitarbeiter", "viewer": "Leser"}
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
    return {k: u[k] for k in ("id", "name", "email", "role", "mailbox", "active", "created")} if u else None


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
    token = secrets.token_urlsafe(32)
    db.x("INSERT INTO sessions(token_hash, user_id, created, expires) VALUES(?,?,?,?)",
         (sha(token), u["id"], db.now(), db.now() + config.SESSION_DAYS * 86400))
    db.audit(u, "Angemeldet")
    return token, public(u)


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
    if not k or (k["user_id"] != user["id"] and user["role"] != "admin"):
        raise AuthError("Schlüssel nicht gefunden.")
    db.x("UPDATE api_keys SET revoked=1 WHERE id=?", (kid,))
    db.audit(user, "API-Schlüssel widerrufen", k["name"] or "")


def logout(token):
    if token:
        db.x("DELETE FROM sessions WHERE token_hash=?", (sha(token),))


def change_password(user, old, new):
    u = db.one("SELECT * FROM users WHERE id=?", (user["id"],))
    if not check_pw(old or "", u["pw"]):
        raise AuthError("Das bisherige Passwort stimmt nicht.")
    check_password_rules(new)
    db.x("UPDATE users SET pw=? WHERE id=?", (hash_pw(new), u["id"]))
    db.x("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    db.audit(user, "Passwort geändert")
