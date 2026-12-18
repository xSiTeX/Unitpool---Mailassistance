"""Einstellungen aus Umgebungsvariablen. Geheimnisse (Graph-Secret, API-Key) stehen nur hier, nie in der Datenbank.
Optional liest der Start eine Datei `.env` (KEY=wert pro Zeile) aus dem Startordner oder aus UNITPOOL_ENV_FILE.
Schon gesetzte Umgebungsvariablen haben Vorrang. Die Datei gehört nie ins Repo (.gitignore)."""
import os


def load_env_file(path=None):
    path = path or os.environ.get("UNITPOOL_ENV_FILE") or os.path.join(os.getcwd(), ".env")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            os.environ.setdefault(k, v)
    return path


ENV_FILE = load_env_file()

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(PKG_DIR, "static")

DATA_DIR = os.path.abspath(os.environ.get("UNITPOOL_DATA") or os.path.join(os.getcwd(), "data"))
HOST = os.environ.get("UNITPOOL_HOST", "127.0.0.1")
PORT = int(os.environ.get("UNITPOOL_PORT", "8080"))
SECURE_COOKIE = os.environ.get("UNITPOOL_HTTPS") == "1"   # hinter HTTPS-Proxy auf 1 setzen

# Mail-Anbindung: "demo" (Testdaten, sendet nichts) oder "graph" (Microsoft 365)
PROVIDER = os.environ.get("UNITPOOL_PROVIDER", "demo")
DEMO_LOGIN_HASH = ""   # nur die Vorführ-Version setzt das (demo.open_db): feste Dev-ID, die immer gilt
GRAPH_TENANT_ID = os.environ.get("GRAPH_TENANT_ID", "")
GRAPH_CLIENT_ID = os.environ.get("GRAPH_CLIENT_ID", "")
GRAPH_CLIENT_SECRET = os.environ.get("GRAPH_CLIENT_SECRET", "")
# "outlook": persönliches Outlook.com-Postfach zum Testen (App-Registrierung ohne Geheimnis, siehe ANLEITUNG-OUTLOOK-TEST.md)
OUTLOOK_CLIENT_ID = os.environ.get("OUTLOOK_CLIENT_ID", "")

# Claude als Operator (optional; ohne Paket oder Key ist der Assistent aus)
CLAUDE_MODEL = os.environ.get("UNITPOOL_CLAUDE_MODEL", "claude-opus-5-5")

SESSION_DAYS = 14
INVITE_DAYS = 7
SCHEDULER_SECONDS = 5     # Takt des Zeitplans; der kürzeste Abstand einer Routine ist eine Admin-Einstellung
