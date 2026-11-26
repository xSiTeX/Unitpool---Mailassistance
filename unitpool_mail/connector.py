"""Unitpool als Konnektor für die Claude-App (Remote-MCP mit OAuth 2.1).

Jeder Mitarbeiter nutzt Claude mit seinem eigenen Abo. In der Claude-App wird einmal die Adresse
<öffentliche Adresse>/mcp eingetragen; beim Verbinden meldet sich der Mitarbeiter hier mit seiner
Unitpool-Zugangs-ID an. Claude arbeitet danach mit genau seinen Rechten und kann nichts freigeben.

- Entdeckung: /.well-known/oauth-protected-resource (RFC 9728) und /.well-known/oauth-authorization-server (RFC 8414)
- Registrierung: /oauth/register (RFC 7591), nur mit erlaubten Rücksprungadressen (Claude und localhost)
- Anmeldung: /oauth/authorize (Code mit PKCE S256), Token: /oauth/token (Code und Refresh, Refresh rotiert)
- Werkzeuge: /mcp (Streamable HTTP, Antworten als JSON), dieselben wie der lokale MCP-Server
Tokens liegen nur als Hash in der Datenbank. Nur Python-Standardbibliothek."""
import base64
import hashlib
import html
import json
import os
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlparse

from . import auth, db

ACCESS_TTL = 3600                 # Zugriffstoken: 1 Stunde
REFRESH_TTL = 30 * 86400          # Refresh-Token: 30 Tage, wird bei jeder Nutzung erneuert
CODE_TTL = 300                    # Anmelde-Code: 5 Minuten
SCOPE = "unitpool"
CLAUDE_CALLBACKS = ("https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback")
ALLOWED_ORIGINS = ("https://claude.ai", "https://claude.com")
MAX_NEW_CLIENTS_PER_HOUR = 60

SCHEMA = """
CREATE TABLE IF NOT EXISTS oauth_clients(
  id INTEGER PRIMARY KEY, client_id TEXT UNIQUE NOT NULL, name TEXT, redirect_uris TEXT NOT NULL, created INTEGER);
CREATE TABLE IF NOT EXISTS oauth_codes(
  code_hash TEXT PRIMARY KEY, client_id TEXT NOT NULL, user_id INTEGER NOT NULL, redirect_uri TEXT NOT NULL,
  challenge TEXT NOT NULL, scope TEXT, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS oauth_grants(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, client_id TEXT NOT NULL, client_name TEXT, scope TEXT,
  created INTEGER, last_used INTEGER, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS oauth_tokens(
  token_hash TEXT PRIMARY KEY, grant_id INTEGER NOT NULL, kind TEXT NOT NULL, expires INTEGER NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS oauth_tokens_grant ON oauth_tokens(grant_id);
"""


class OAuthError(Exception):
    def __init__(self, error, description, code=400):
        super().__init__(description)
        self.error, self.description, self.code = error, description, code


def init():
    c = db.connect()
    try:
        c.executescript(SCHEMA)
    finally:
        c.close()


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()


# ---------------------------------------------------------------- Adressen
def base_url(headers):
    """Öffentliche Adresse des Servers. Fest per UNITPOOL_PUBLIC_URL, sonst aus der Anfrage (hinter Caddy mit X-Forwarded-Proto)."""
    fixed = (os.environ.get("UNITPOOL_PUBLIC_URL") or "").strip().rstrip("/")
    if fixed:
        return fixed
    host = (headers.get("X-Forwarded-Host") or headers.get("Host") or "localhost").split(",")[0].strip()
    proto = (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip()
    if proto not in ("http", "https"):
        proto = "http" if host.split(":")[0] in ("localhost", "127.0.0.1") else "https"
    return "%s://%s" % (proto, host)


def mcp_url(headers):
    return base_url(headers) + "/mcp"


def resource_metadata(headers):
    b = base_url(headers)
    return {"resource": b + "/mcp", "authorization_servers": [b], "scopes_supported": [SCOPE],
            "bearer_methods_supported": ["header"], "resource_name": "Unitpool"}


def server_metadata(headers):
    b = base_url(headers)
    return {"issuer": b, "authorization_endpoint": b + "/oauth/authorize", "token_endpoint": b + "/oauth/token",
            "registration_endpoint": b + "/oauth/register", "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": [SCOPE]}


def www_authenticate(headers, error=None):
    v = 'Bearer resource_metadata="%s/.well-known/oauth-protected-resource"' % base_url(headers)
    return v + (', error="%s"' % error if error else "")


def origin_ok(headers):
    """Schutz gegen DNS-Rebinding: Kommt ein Browser-Origin mit, muss er Claude oder der Server selbst sein."""
    o = (headers.get("Origin") or "").rstrip("/")
    return not o or o in ALLOWED_ORIGINS or o == base_url(headers)


# ---------------------------------------------------------------- Rücksprungadressen
def redirect_allowed(uri):
    """Nur Claude (claude.ai/claude.com) und Claude Code auf dem eigenen Rechner (localhost, beliebiger Port)."""
    if uri in CLAUDE_CALLBACKS:
        return True
    p = urlparse(uri or "")
    return p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1") and not p.fragment


def same_redirect(registered, given):
    """Exakter Vergleich; bei localhost zählt der Port nicht (Claude Code wählt ihn bei jedem Start neu)."""
    if given in registered:
        return True
    g = urlparse(given or "")
    if g.hostname not in ("localhost", "127.0.0.1"):
        return False
    for r in registered:
        p = urlparse(r)
        if p.scheme == g.scheme and p.hostname == g.hostname and p.path == g.path and p.query == g.query:
            return True
    return False


# ---------------------------------------------------------------- Registrierung (RFC 7591)
def register(body):
    uris = body.get("redirect_uris")
    if not isinstance(uris, list) or not uris or not all(isinstance(u, str) for u in uris):
        raise OAuthError("invalid_redirect_uri", "redirect_uris fehlt.")
    bad = [u for u in uris if not redirect_allowed(u)]
    if bad:
        raise OAuthError("invalid_redirect_uri", "Nicht erlaubte Rücksprungadresse: %s" % bad[0][:200])
    method = body.get("token_endpoint_auth_method") or "none"
    if method != "none":
        raise OAuthError("invalid_client_metadata", "Nur öffentliche Clients (token_endpoint_auth_method none).")
    if db.one("SELECT COUNT(*) AS n FROM oauth_clients WHERE created>?", (db.now() - 3600,))["n"] >= MAX_NEW_CLIENTS_PER_HOUR:
        raise OAuthError("temporarily_unavailable", "Zu viele Registrierungen, bitte später erneut versuchen.", 429)
    name = str(body.get("client_name") or "Claude")[:80]
    cid = "upc_" + secrets.token_urlsafe(18)
    db.x("INSERT INTO oauth_clients(client_id, name, redirect_uris, created) VALUES(?,?,?,?)",
         (cid, name, json.dumps(uris[:10]), db.now()))
    return {"client_id": cid, "client_id_issued_at": db.now(), "client_name": name, "redirect_uris": uris[:10],
            "token_endpoint_auth_method": "none", "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"]}


def client(client_id):
    c = db.one("SELECT * FROM oauth_clients WHERE client_id=?", (client_id or "",))
    if c:
        c["redirect_uris"] = json.loads(c["redirect_uris"])
    return c


# ---------------------------------------------------------------- Anmeldung
def check_authorize(params):
    """Prüft die Anfrage. Fehler bei Client oder Rücksprungadresse werden angezeigt, nie weitergeleitet."""
    c = client(params.get("client_id"))
    if not c:
        raise OAuthError("invalid_client", "Diese Claude-Verbindung ist unbekannt. Bitte in Claude neu verbinden.")
    ru = params.get("redirect_uri") or (c["redirect_uris"][0] if len(c["redirect_uris"]) == 1 else "")
    if not ru or not same_redirect(c["redirect_uris"], ru):
        raise OAuthError("invalid_request", "Die Rücksprungadresse passt nicht zu dieser Verbindung.")
    if params.get("response_type") != "code":
        raise OAuthError("unsupported_response_type", "Nur response_type=code.")
    if params.get("code_challenge_method") != "S256" or len(params.get("code_challenge") or "") < 43:
        raise OAuthError("invalid_request", "PKCE (S256) fehlt.")
    return c, ru


def redirect_with(uri, **kw):
    sep = "&" if urlparse(uri).query else "?"
    return uri + sep + urlencode({k: v for k, v in kw.items() if v})


def approve(params, access_id, ip, issuer):
    """Mitarbeiter hat seine Zugangs-ID eingegeben. Liefert die Adresse, zu der weitergeleitet wird."""
    c, ru = check_authorize(params)
    aid = auth.norm_access_id(access_id)
    key = "id|%s" % ip
    if auth._throttled(key):
        raise auth.AuthError("Zu viele Fehlversuche. Bitte 15 Minuten warten.")
    u = db.one("SELECT * FROM users WHERE access_hash=? AND active=1", (auth.access_hash(aid),)) if aid else None
    if not u:
        auth._fails.setdefault(key, []).append(time.time())
        raise auth.AuthError("Diese Zugangs-ID ist ungültig oder gesperrt.")
    auth._fails.pop(key, None)
    user = auth.public(u)
    if not auth.has(user, "claude"):
        raise auth.AuthError("Dein Konto darf Claude nicht nutzen. Das stellt ein Admin unter Verwaltung → Rechte ein.")
    code = secrets.token_urlsafe(32)
    db.x("INSERT INTO oauth_codes(code_hash, client_id, user_id, redirect_uri, challenge, scope, expires) VALUES(?,?,?,?,?,?,?)",
         (h(code), c["client_id"], u["id"], ru, params["code_challenge"], SCOPE, db.now() + CODE_TTL))
    db.audit(user, "Claude-App verbunden", c["name"] or "")
    return redirect_with(ru, code=code, state=params.get("state"), iss=issuer)


def deny(params, issuer):
    _, ru = check_authorize(params)
    return redirect_with(ru, error="access_denied", error_description="Abgebrochen", state=params.get("state"), iss=issuer)


# ---------------------------------------------------------------- Token
def _issue(grant_id):
    access, refresh = "upa_" + secrets.token_urlsafe(32), "upr_" + secrets.token_urlsafe(32)
    now = db.now()
    db.x("INSERT INTO oauth_tokens(token_hash, grant_id, kind, expires) VALUES(?,?,?,?)", (h(access), grant_id, "access", now + ACCESS_TTL))
    db.x("INSERT INTO oauth_tokens(token_hash, grant_id, kind, expires) VALUES(?,?,?,?)", (h(refresh), grant_id, "refresh", now + REFRESH_TTL))
    db.x("DELETE FROM oauth_tokens WHERE expires<?", (now - 86400,))
    db.x("DELETE FROM oauth_codes WHERE expires<?", (now,))
    return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_TTL, "refresh_token": refresh, "scope": SCOPE}


def _pkce_ok(verifier, challenge):
    if not verifier or not 43 <= len(verifier) <= 128:
        return False
    calc = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return secrets.compare_digest(calc, challenge)


def token(form):
    grant = form.get("grant_type")
    if grant == "authorization_code":
        row = db.one("SELECT * FROM oauth_codes WHERE code_hash=?", (h(form.get("code") or ""),))
        if row:   # jeder Code gilt genau einmal, auch wenn danach etwas nicht passt
            db.x("DELETE FROM oauth_codes WHERE code_hash=?", (row["code_hash"],))
        if not row or row["expires"] < db.now():
            raise OAuthError("invalid_grant", "Code ungültig oder abgelaufen.")
        if form.get("client_id") != row["client_id"]:
            raise OAuthError("invalid_grant", "Code gehört zu einer anderen Verbindung.")
        if not same_redirect([row["redirect_uri"]], form.get("redirect_uri") or ""):
            raise OAuthError("invalid_grant", "Rücksprungadresse passt nicht.")
        if not _pkce_ok(form.get("code_verifier"), row["challenge"]):
            raise OAuthError("invalid_grant", "PKCE-Prüfung fehlgeschlagen.")
        c = client(row["client_id"])
        gid = db.x("INSERT INTO oauth_grants(user_id, client_id, client_name, scope, created, last_used) VALUES(?,?,?,?,?,?)",
                   (row["user_id"], row["client_id"], (c or {}).get("name") or "Claude", row["scope"], db.now(), db.now()))
        return _issue(gid)
    if grant == "refresh_token":
        t = db.one("SELECT t.*, g.client_id, g.revoked AS grant_revoked FROM oauth_tokens t JOIN oauth_grants g ON g.id=t.grant_id "
                   "WHERE t.token_hash=? AND t.kind='refresh'", (h(form.get("refresh_token") or ""),))
        if not t or t["revoked"] or t["grant_revoked"] or t["expires"] < db.now():
            raise OAuthError("invalid_grant", "Refresh-Token ungültig. Bitte in Claude neu verbinden.")
        if form.get("client_id") and form["client_id"] != t["client_id"]:
            raise OAuthError("invalid_grant", "Token gehört zu einer anderen Verbindung.")
        g = db.one("SELECT u.active FROM oauth_grants g JOIN users u ON u.id=g.user_id WHERE g.id=?", (t["grant_id"],))
        if not g or not g["active"]:
            raise OAuthError("invalid_grant", "Konto gesperrt.")
        db.x("UPDATE oauth_tokens SET revoked=1 WHERE token_hash=?", (t["token_hash"],))   # Refresh rotiert
        return _issue(t["grant_id"])
    raise OAuthError("unsupported_grant_type", "Nur authorization_code und refresh_token.")


def user_for_token(tok):
    """Nutzer zu einem Zugriffstoken, oder None. Ein API-Schlüssel (upk_) aus Einstellungen gilt auch."""
    if not tok:
        return None
    if tok.startswith("upk_"):
        return auth.user_for_api_key(tok)
    t = db.one("SELECT t.grant_id, t.expires, t.revoked, g.user_id, g.revoked AS gr, g.last_used FROM oauth_tokens t "
               "JOIN oauth_grants g ON g.id=t.grant_id WHERE t.token_hash=? AND t.kind='access'", (h(tok),))
    if not t or t["revoked"] or t["gr"] or t["expires"] < db.now():
        return None
    if not t["last_used"] or db.now() - t["last_used"] > 60:
        db.x("UPDATE oauth_grants SET last_used=? WHERE id=?", (db.now(), t["grant_id"]))
    return auth.public(db.one("SELECT * FROM users WHERE id=? AND active=1", (t["user_id"],)))


# ---------------------------------------------------------------- Verwaltung
def grants_of(user):
    return db.q("SELECT id, client_name, created, last_used FROM oauth_grants WHERE user_id=? AND revoked=0 ORDER BY id DESC",
                (user["id"],))


def revoke_grant(user, gid):
    g = db.one("SELECT * FROM oauth_grants WHERE id=?", (gid,))
    if not g or (g["user_id"] != user["id"] and not auth.is_admin(user)):
        raise auth.AuthError("Verbindung nicht gefunden.")
    db.x("UPDATE oauth_grants SET revoked=1 WHERE id=?", (gid,))
    db.x("UPDATE oauth_tokens SET revoked=1 WHERE grant_id=?", (gid,))
    db.audit(user, "Claude-App getrennt", g["client_name"] or "")


# ---------------------------------------------------------------- Anmeldeseite
def page(params, client_name, error=""):
    hidden = "".join('<input type="hidden" name="%s" value="%s">' % (html.escape(k), html.escape(params.get(k) or ""))
                     for k in ("client_id", "redirect_uri", "response_type", "code_challenge", "code_challenge_method",
                               "state", "scope", "resource"))
    err = '<p class="err" role="alert">%s</p>' % html.escape(error) if error else ""
    return ("""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Unitpool mit Claude verbinden</title><style>
:root{--bg:#f7f7f8;--card:#fff;--fg:#18181b;--muted:#71717a;--line:#e4e4e7;--btn:#18181b;--btnfg:#fff;--err:#b91c1c}
@media (prefers-color-scheme:dark){:root{--bg:#1c1c1e;--card:#232326;--fg:#f4f4f5;--muted:#a1a1aa;--line:#3f3f46;--btn:#f4f4f5;--btnfg:#18181b;--err:#f87171}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:16px}
main{width:100%%;max-width:400px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:28px}
h1{font-size:19px;margin:0 0 6px}p{margin:0 0 16px;color:var(--muted)}b{color:var(--fg)}
label{display:block;font-weight:600;font-size:13px;margin-bottom:6px}
input[type=password]{width:100%%;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:transparent;color:var(--fg);font:inherit;letter-spacing:.04em}
.row{display:flex;gap:8px;margin-top:18px}button{flex:1;padding:10px;border-radius:8px;font:inherit;font-weight:600;cursor:pointer;border:1px solid var(--line);background:transparent;color:var(--fg)}
button.primary{background:var(--btn);color:var(--btnfg);border-color:var(--btn)}.err{color:var(--err)}small{display:block;margin-top:14px;color:var(--muted)}
</style></head><body><main>
<h1>Unitpool mit Claude verbinden</h1>
<p><b>%s</b> möchte mit deinem Unitpool-Konto arbeiten. Claude hat dann genau deine Rechte. Routinen freigeben und Mails senden bleibt bei dir.</p>
%s<form method="post" action="/oauth/authorize">%s
<label for="aid">Deine Unitpool-Zugangs-ID</label>
<input id="aid" name="access_id" type="password" autocomplete="off" placeholder="UP-XXXX-XXXX-XXXX-XXXX" required autofocus>
<div class="row"><button type="submit" name="decision" value="deny" formnovalidate>Abbrechen</button>
<button class="primary" type="submit" name="decision" value="allow">Verbinden</button></div></form>
<small>Trennen kannst du die Verbindung jederzeit unter Einstellungen → Claude-Zugang.</small>
</main></body></html>""" % (html.escape(client_name or "Claude"), err, hidden)).encode()


def error_page(msg):
    return ("""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verbindung nicht möglich</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f7f7f8;color:#18181b;
font:15px/1.5 system-ui,sans-serif;padding:16px}@media (prefers-color-scheme:dark){body{background:#1c1c1e;color:#f4f4f5}}main{max-width:400px}</style>
</head><body><main><h1 style="font-size:19px">Verbindung nicht möglich</h1><p>%s</p></main></body></html>""" % html.escape(msg)).encode()


def parse_form(raw, ctype):
    if (ctype or "").startswith("application/json"):
        try:
            d = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            raise OAuthError("invalid_request", "Ungültiges JSON.")
        return {k: str(v) for k, v in d.items() if isinstance(v, (str, int))} if isinstance(d, dict) else {}
    return {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
