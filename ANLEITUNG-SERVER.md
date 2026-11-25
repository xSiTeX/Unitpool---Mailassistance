# Auf einem Server betreiben

Ziel: Die Software läuft rund um die Uhr unter einer eigenen Adresse wie `https://mailassistant.unitpool.de`, mit HTTPS. Alle Mitarbeiter erreichen sie im Browser. Kein Büro-PC muss dafür an sein.

**Kosten:** Ein kleiner Server in Deutschland reicht, zum Beispiel Hetzner CX22 für etwa 5 € im Monat.

> **Für Claude:** Hilf Schritt für Schritt. Zugangsdaten (Server-Passwort, Microsoft-Schlüssel, API-Keys) trägt der Admin selbst ein. Frag nie im Chat danach.

## 1. Server mieten

- Bei Hetzner Cloud (oder einem anderen deutschen Anbieter) einen Server anlegen:
  - Standort: Nürnberg oder Falkenstein
  - System: **Ubuntu 24.04**
  - Größe: die kleinste reicht
- Beim Anlegen einen **SSH-Schlüssel** hinterlegen statt eines Passworts.

## 2. Domain auf den Server zeigen lassen

Beim Domain-Anbieter von `unitpool.de` einen **A-Eintrag** anlegen:

```
mailassistant   A   <IP-Adresse des Servers>
```

Es kann bis zu einer Stunde dauern, bis der Eintrag überall bekannt ist.

## 3. Docker installieren und Software holen

Per SSH auf den Server, dann:

```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/xSiTeX/Unitpool---Mailassistance.git unitpool
cd unitpool
mkdir -p data && chown 10001 data
cp .env.example .env
nano .env
```

Das Repo ist privat. Für `git clone` braucht es deshalb einen GitHub-Zugang, zum Beispiel einen „Deploy Key“ mit Lesezugriff.

In der `.env` mindestens `DOMAIN=mailassistant.unitpool.de` eintragen. Die Microsoft-Daten kommen später dazu, siehe ANLEITUNG-M365.md.

## 4. Starten

```bash
docker compose up -d --build
docker compose logs app
```

Im Log steht der **Einrichtungs-Code**. Danach `https://mailassistant.unitpool.de` öffnen und das Admin-Konto anlegen. Das HTTPS-Zertifikat holt Caddy automatisch.

## 5. Firewall

In der Hetzner-Firewall nur diese Ports öffnen:
- **22** (SSH, am besten nur von der Büro-IP)
- **80** und **443**

Port 8080 bleibt zu, denn die Software ist nur über Caddy erreichbar.

## Alltag

- **Update:**
  ```bash
  cd unitpool && git pull && docker compose up -d --build
  ```
- **Backups:**
  - Jede Nacht ab 2 Uhr landet eine Kopie in `data/backups/`. Wie viele aufbewahrt werden, steht in den Einstellungen.
  - Zusätzlich lohnt sich das Backup des Servers beim Anbieter (bei Hetzner etwa 20 % Aufpreis).
- **Wiederherstellen:**
  ```bash
  docker compose stop app
  cp data/backups/<datei>.db data/unitpool.db
  docker compose start app
  ```
- **Logs:**
  ```bash
  docker compose logs -f app
  ```
- **Claude-Assistent in der Oberfläche einschalten:** `ANTHROPIC_API_KEY` in die `.env` eintragen, dann:
  ```bash
  docker compose build --build-arg WITH_CLAUDE=1 && docker compose up -d
  ```

## Claude Code oder Claude Desktop anbinden (MCP)

Damit kann Claude die Software bedienen: Lagebild abrufen, Routinen anlegen und starten, Freigaben bearbeiten, den Not-Aus auslösen. Claude hat dabei die Rechte des Kontos, zu dem der Schlüssel gehört.

1. In der Software unter **Einstellungen**, Bereich **Claude-Zugang**, einen Schlüssel erzeugen. Die Seite zeigt den fertigen Befehl.
2. Auf dem PC mit Claude Code das Repo klonen und den angezeigten Befehl ausführen. `<Pfad zum Repo>` ersetzt du durch den Ordner, in den du geklont hast:
   ```
   claude mcp add unitpool --scope user -e UNITPOOL_URL=https://mailassistant.unitpool.de -e UNITPOOL_API_KEY=<schlüssel> -- python "<Pfad zum Repo>/unitpool_mail/mcp_server.py"
   ```
   Der Schlüssel steht danach in deiner Claude-Konfiguration (`~/.claude.json`). Dieser PC sollte also nur dir gehören.
3. Eine neue Claude-Sitzung starten, dann zum Beispiel fragen: „Was steht im Mailassistenten an?“

Ein Schlüssel lässt sich jederzeit unter Einstellungen widerrufen. Ab dann hat Claude sofort keinen Zugang mehr.
