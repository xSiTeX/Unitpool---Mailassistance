# Unitpool-Mailassistant

Interne Software von Unitpool für Routine-Mails: Claude legt Routinen an und schreibt, feste Skripte führen sie schnell und zuverlässig aus. Übersicht über alle Routinen, Läufe, Freigaben und Mitarbeiter.

Status: **Planung**, noch kein Code.

## Grundidee

- Ein Mitarbeiter schreibt in normaler Sprache, z. B. „Erinnere alle, die seit 3 Wochen nicht geantwortet haben, mit Vorlage Erinnerung-Angebot“.
- Claude macht daraus eine Routine (wen, wann, Vorlage, Grenzen) und zeigt eine Vorschau. Der Mitarbeiter bestätigt.
- Die Routine läuft danach ohne KI als Skript: Fälle finden, Platzhalter (Namen, Daten, Betreff) in die Vorlage setzen, Entwurf anlegen oder senden.
- Claude nur dort, wo Urteil nötig ist: Routine aus Sprache bauen, Antworten einordnen (echte Antwort oder Abwesenheitsnotiz), auf Wunsch eine persönliche Zeile.

## Aufbau

- Web-App auf einem Server in Deutschland (Docker), im Browser für alle Mitarbeiter.
- Backend: Python + FastAPI, Zeitplaner, SQLite (später PostgreSQL bei Bedarf).
- DIN-5008-Technik (Layout, Datum, Beträge, Anrede) aus dem bisherigen Mail-Plugin übernommen.
- Oberfläche: React + Tailwind, auch am Handy nutzbar.
- Mail über Microsoft Graph (Lesen, Entwürfe im Outlook-Entwurfsordner, Senden), keine Mail-Passwörter in der Software.
- Claude über die Anthropic-API; zusätzlich MCP-Schnittstelle für Claude Code / Claude Desktop.

## Funktionen

1. Übersicht: laufende Routinen, nächste Läufe, heute versendet, offene Freigaben, Fehler, wer was beantragt hat.
2. Routinen: Auslöser (Zeitplan/von Hand), Suche (z. B. „gesendet vor 21 Tagen, keine Antwort“, Filter, Ausschlüsse), Vorlage, Modus (Entwurf zur Freigabe / autonom), Grenzen (pro Tag, Domains, Sendezeiten).
3. Vorlagen mit Platzhaltern wie `{{vorname}}`, `{{gesendet_am}}`, `{{betreff}}`, DIN-Prüfung und Live-Vorschau.
4. Läufe: Protokoll je Lauf (gefunden, übersprungen mit Grund, versendet).
5. Freigabe-Liste: einzeln oder gesammelt freigeben, bearbeiten, verwerfen.
6. Zugänge für 4 Mitarbeiter: Einladung per Einmal-Code, Rollen Admin / Mitarbeiter / Leser. Autonomes Senden schaltet nur der Admin frei.
7. Sicherheit: Not-Aus, unveränderliches Protokoll, nie doppelt erinnern, Stopp bei Antwort, Testmodus (alles an sich selbst).

## Erinnerungs-Erkennung (Skript)

Gesendete Mails 21–60 Tage alt; je Verlauf prüfen: Antwort des Empfängers danach? Nur Abwesenheitsnotiz? Intern oder ausgeschlossen? Schon erinnert? Nur wenn alles passt, ist es ein Treffer. Graph-Anfragen gebündelt.

## Phasen

0. Klären + App-Registrierung bei Microsoft
1. Fundament: Server, Anmeldung, gesendete Mails lesen
2. Vorlagen: DIN-Technik, Platzhalter, Vorschau
3. Erinnerungs-Routine mit Freigabe-Liste und Testmodus (ab hier nutzbar)
4. Übersicht, Läufe, Rollen, Not-Aus
5. Claude als Operator (Chat in der App, MCP)
6. Autonomer Modus, Zeitplaner, Tageszusammenfassung
7. Härtung: Tests, Backups, Überwachung, DSGVO (AVV mit Anthropic und Hoster)

## Offen

- Nutzt Unitpool Microsoft 365 mit eigener Domain? (sonst IMAP/SMTP statt Graph)
- Hosting: Server in Deutschland oder Rechner im Büro
