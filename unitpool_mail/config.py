"""Einstellungen aus Umgebungsvariablen. Geheimnisse (Graph-Secret, API-Key) stehen nur hier, nie in der Datenbank."""
import os

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(PKG_DIR, "static")

DATA_DIR = os.path.abspath(os.environ.get("UNITPOOL_DATA") or os.path.join(os.getcwd(), "data"))
HOST = os.environ.get("UNITPOOL_HOST", "127.0.0.1")
PORT = int(os.environ.get("UNITPOOL_PORT", "8080"))
SECURE_COOKIE = os.environ.get("UNITPOOL_HTTPS") == "1"   # hinter HTTPS-Proxy auf 1 setzen

# Mail-Anbindung: "demo" (Testdaten, sendet nichts) oder "graph" (Microsoft 365)
PROVIDER = os.environ.get("UNITPOOL_PROVIDER", "demo")
GRAPH_TENANT_ID = os.environ.get("GRAPH_TENANT_ID", "")
GRAPH_CLIENT_ID = os.environ.get("GRAPH_CLIENT_ID", "")
GRAPH_CLIENT_SECRET = os.environ.get("GRAPH_CLIENT_SECRET", "")

# Claude als Operator (optional; ohne Paket oder Key ist der Assistent aus)
CLAUDE_MODEL = os.environ.get("UNITPOOL_CLAUDE_MODEL", "claude-opus-5-5")

SESSION_DAYS = 14
INVITE_DAYS = 7
SCHEDULER_SECONDS = 20
