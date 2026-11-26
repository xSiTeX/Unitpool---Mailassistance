# Claude-App mit Unitpool verbinden (Konnektor)

Jeder Mitarbeiter nutzt Claude in seiner eigenen Claude-App (Desktop, Browser oder Handy) mit seinem eigenen Abo. Unitpool wird dort als **Konnektor** eingetragen. Danach kann man in Claude sagen: „Erstelle mir eine Routine …“, „Welche Termine habe ich morgen?“ oder „Zeig mir die Kandidaten beim Kunden Müller“.

- Claude arbeitet mit genau den Rechten des Mitarbeiters (Entwickler, Admin, Mitarbeiter oder Leser).
- Routinen legt Claude als **nicht freigegeben** an. Freigeben und Mails senden geht nur in der Software.
- Es braucht **keinen API-Schlüssel** von Anthropic. Jeder verbraucht sein eigenes Abo-Limit.

> **Für Claude:** Hilf Schritt für Schritt. Zugangs-IDs und Passwörter gibt der Mitarbeiter nur auf der Unitpool-Anmeldeseite ein, nie im Chat.

## Voraussetzung: Server mit HTTPS

Claude verbindet sich aus dem Internet (von Anthropic aus) mit Unitpool. Deshalb muss die Software auf dem Server laufen, mit HTTPS auf Port 443 (siehe ANLEITUNG-SERVER.md). Auf einem Büro-PC mit `localhost` geht es nicht.

In der `.env` auf dem Server die öffentliche Adresse eintragen und neu starten:

```
UNITPOOL_PUBLIC_URL=https://mailassistant.unitpool.de
```

Die Konnektor-Adresse ist dann `https://mailassistant.unitpool.de/mcp`. Jeder sieht sie auch in der Software unter **Einstellungen → Claude-Zugang**.

## Einrichten

**Team- oder Enterprise-Abo:** Der Inhaber (Owner) trägt den Konnektor einmal für alle ein:
1. claude.ai → **Organisationseinstellungen → Konnektoren → Eigenen Konnektor hinzufügen**
2. Name: `Unitpool`, Adresse: `https://mailassistant.unitpool.de/mcp`
3. Unter „Erweitert“ nichts ändern.

Danach verbindet sich jeder Mitarbeiter selbst (Schritt „Verbinden“ unten).

**Pro- oder Max-Abo:** Jeder trägt den Konnektor selbst ein: **Einstellungen → Konnektoren → Eigenen Konnektor hinzufügen**, Name und Adresse wie oben.

## Verbinden (jeder Mitarbeiter)

1. In Claude bei „Unitpool“ auf **Verbinden** klicken.
2. Es öffnet sich die Unitpool-Seite „Unitpool mit Claude verbinden“. Dort die eigene **Unitpool-Zugangs-ID** eingeben und **Verbinden** klicken.
3. Fertig. Im Chat das Werkzeug-Symbol prüfen: Unitpool ist eingeschaltet.

Unter **Einstellungen → Claude-Zugang → Verbundene Claude-Apps** sieht jeder seine Verbindungen und kann sie mit **Trennen** sofort beenden. Wird ein Konto gesperrt oder bekommt es eine neue Zugangs-ID, hat Claude ab dann keinen Zugriff mehr: Die Verbindung läuft spätestens nach einer Stunde aus und erneuert sich nicht.

## Was im Hintergrund passiert

- Anmeldung nach OAuth 2.1 mit PKCE, so wie Claude es für Konnektoren verlangt. Claude registriert sich selbst (Dynamic Client Registration). Erlaubt sind nur Rücksprungadressen von Claude (`claude.ai`, `claude.com`) und von Claude Code auf dem eigenen Rechner (`localhost`).
- Zugriffstoken gelten 1 Stunde, Refresh-Token 30 Tage und werden bei jeder Erneuerung ausgetauscht. In der Datenbank liegen nur Hashes.
- Die Werkzeuge sind dieselben wie beim lokalen MCP-Server und im Claude-Chat der Software.
- Jede Verbindung und jede Trennung steht im Protokoll.

## Claude Code (Entwickler)

Claude Code kann denselben Konnektor nutzen:

```
claude mcp add --transport http unitpool https://mailassistant.unitpool.de/mcp
```

Beim ersten Aufruf von `/mcp` öffnet sich die Anmeldeseite im Browser. Der bisherige Weg mit API-Schlüssel und `mcp_server.py` funktioniert weiter.
