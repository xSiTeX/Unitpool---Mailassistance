# Unitpool-Umgebung (mit Mail-Assistant)

**Vorführ-Version auf einem Laptop:** Python installieren, Repo holen, `Demo-starten.bat` doppelklicken. Genaue Schritte (auch für Claude): [ANLEITUNG-LAPTOP-DEMO.md](ANLEITUNG-LAPTOP-DEMO.md).

Interne Arbeitsumgebung von Unitpool. Nach der Anmeldung mit der persönlichen Zugangs-ID kommt man auf die **Startseite** und wechselt oben über Tabs zwischen den Bereichen:

1. **Mail-Assistant:** Routine-Mails. Claude legt Routinen an, feste Skripte führen sie schnell und zuverlässig aus: Routinen, Läufe, Freigaben, Vorlagen, Kontakte.
2. **Chat:**
   - Kanäle für alle und Gruppen nur für ausgewählte Mitglieder.
   - Direktnachrichten und Dateien ablegen (bis 25 MB, per Büroklammer oder Ziehen ins Fenster).
   - Ein privater Chat mit Claude; mit `@claude` holt man Claude in jeden Kanal. Claude sieht dabei nur Zahlen und Routinen-Namen aus dem Mail-Assistant, versendet und speichert nichts.
3. **Datenbank (Recruiting, ähnlich Starhunter):** Kandidaten mit Skills, Gehaltswunsch, Kündigungsfrist, Quelle, Dokumenten und Verlauf; Kunden mit Ansprechpartnern; Suchaufträge mit Pipeline (identifiziert bis platziert), Matching passender Kandidaten, Dubletten-Prüfung, Suche und Filter, Interview direkt in den Kalender, Datenschutz (Einwilligung bis, Auskunft als Datei, endgültiges Löschen nur durch Admins). Claude kann Kandidaten suchen und anlegen (z. B. aus einem eingefügten Lebenslauf), Matching zeigen, Phasen setzen und Notizen eintragen.
4. **Kalender:**
   - Termine für sich selbst und für Kollegen, zum Beispiel Kundengespräche.
   - Wochen- und Monatsansicht, Filter nach Person.
   - "Privat" sehen nur die Teilnehmer.

Dazu kommt die **Verwaltung** mit Team und Zugangs-IDs, Protokoll und Einstellungen.

Version 0.20: Antworten aus dem Posteingang (selbst oder durch Claude, als Entwurf in Outlook), Routinen sofort bei Ereignissen (neue Phase, neue Mail), Mail → Kandidat/Auftrag/Kunde, Nachverfolgen mit Erinnerung, Zuweisen und Notizen, Vertrauen pro Routine, „Heute für dich“ und Morgen-Meldung. Für den Claude der Mitarbeiter (Konnektor) vier sparsame Werkzeuge: mein_tag, posteingang, mail_lesen, mail_aktion. Vorher 0.19: Posteingang wie Outlook: Ordner links (Kategorien mit Zahl ungelesener Mails), Mails in der Mitte nach Tagen mit „Relevant“ und „Sonstige“, Lesebereich rechts; gelesen/ungelesen nur in der Software (Outlook bleibt unverändert). Vorher 0.18: Posteingang neu: öffnet ohne ausgewählte Mail als ganze Liste (eine Zeile je Mail), Klick öffnet die Mail rechts, X oder Esc schließt; Mailtexte ohne leere Füllflächen, gemischte Schriften (z. B. Arabisch) richtig ausgerichtet. Posteingang nur noch über den Knopf oben rechts. Vorher 0.17: Konto-Menü (Klick auf den eigenen Namen unten links: Konto, Mail-Formate, Claude, Design, Team, Rechte, Protokoll, Abmelden), Einstellungen in Bereichen, Mail-Formate unter einem Namen speichern und wechseln (z. B. „Calibri 11“), ruhigere Übersichten. Vorher 0.16: Farben wie GitHub (Dunkel wie GitHub Dark, Hell gedämpft ohne reines Weiß), grüner Hauptknopf, blauer Strich am aktiven Eintrag der Seitenleiste. Vorher 0.15: Neuer Rahmen mit Seitenleiste links (aufklappbar, einklappbar), Posteingang-Knopf oben rechts und Posteingang als Split-Ansicht (Liste links, Mail rechts). Vorher 0.14: Posteingang sortiert sich im Hintergrund (Kunden, Kandidaten, Bewerbungen, Termine, Rechnungen, Newsletter …), lernt aus Korrekturen, unklare Mails optional mit Claude Haiku; Newsletter und No-Reply-Mails zählen nie als Antwort. Vorher 0.13: Postfach-Regeln für Routinen und Mail-Format je Mitarbeiter. Vorher 0.12: Konnektor für die Claude-App (jeder nutzt sein eigenes Claude-Abo, Anmeldung mit Zugangs-ID) und Routinen frei aus Bausteinen. Vorher 0.11: Rollen mit einstellbaren Rechten (Admin, Mitarbeiter, Leser, Gast; Dev über allem). Vorher 0.10: Recruiting-Datenbank. Vorher 0.9: Claude legt Termine an (im Claude-Chat der Software und über MCP), Claude-Profile der Mitarbeiter schreiben sich gegenseitig, Termine per Satz mit Überschneidungs-Prüfung und freien Zeiten, Erinnerungen (Glocke, Desktop-Hinweis, Claude-Nachricht), neue Rolle Entwickler, Not-Aus nur für Admins und Entwickler.

Dateien aus dem Chat liegen im Datenordner unter `files/` mit Zufallsnamen. Heruntergeladen werden sie immer als Anhang, nur Bilder (PNG, JPEG, GIF, WebP) zeigt der Browser direkt an. Wer den Chat nicht sieht, bekommt auch die Datei nicht.

## Starten

Du brauchst nur Python 3.9 oder neuer, ohne Zusatzpakete.

```
python -m unitpool_mail
```

Danach im Browser `http://localhost:8080` öffnen.

- Beim ersten Start zeigt das Fenster einen **Einrichtungs-Code**. Mit diesem Code legst du das erste Admin-Konto an.
- Ohne weitere Einstellungen läuft die Software mit **Demo-Daten**: Das Postfach ist simuliert, es wird nichts verschickt.
- Der **Testmodus** ist am Anfang an. Jede Mail geht dann an die Testadresse aus den Einstellungen, nicht an Kunden.

## So funktioniert es

1. **Vorlage:** Ein fester Text mit Platzhaltern wie `{{vorname}}`, `{{gesendet_am}}` oder `{{betreff}}`. Anrede, Gruß, Signatur und das DIN-5008-Layout setzt die Software selbst.
2. **Routine:** Legt fest, was erledigt wird, zum Beispiel: "Kandidaten beim Kunden: nach 7 Tagen Zwischenstand, nach 21 Tagen zweiter Zwischenstand, Mo–Fr um 9:00 Uhr, zur Freigabe". Sie wird aus Bausteinen zusammengesetzt (wann, an wen, Stufen, Stopp, Mail oder Bericht). Anlegen kannst du sie per Formular oder mit einem Satz an Claude.
3. **Lauf:** Ein festes Skript sucht die Fälle. Es überspringt alles, wo jemand geantwortet hat, wo nur eine Abwesenheitsnotiz kam, wo die Adresse intern oder ausgeschlossen ist oder wo schon erinnert wurde. Danach erzeugt es die Mails.
4. **Freigabe:** Mails einzeln oder gesammelt senden, als Entwurf im Postfach ablegen oder verwerfen. Im Modus "autonom", den nur ein Admin einschalten darf, gehen sie ohne Freigabe raus.
5. **Sicherheit:**
   - Der Not-Aus stoppt alles sofort.
   - Tageslimits gelten pro Routine und insgesamt.
   - Jeder Gesprächsverlauf wird höchstens einmal erinnert.
   - Das Protokoll ist unveränderlich.

Rollen:
- **Admin:** darf alles.
- **Mitarbeiter:** legt eigene Routinen an und gibt deren Mails frei.
- **Leser:** schaut nur zu.

**Zugang mit der Unitpool-Zugangs-ID:** Der Admin legt im Bereich **Team** die Mitarbeiter an (Name, E-Mail, Rolle). Jeder bekommt eine persönliche ID wie `UP-XXXX-XXXX-XXXX-XXXX`. Diese ID ist Benutzername und Passwort zugleich.

- Mitarbeiter melden sich im Anmeldefenster nur mit dieser ID an.
- Die IDs lassen sich als Zugangskarten drucken.
- Gespeichert wird nur ein Hash, also ein Fingerabdruck der ID, nicht die ID selbst.
- Ist eine ID weg, erzeugt der Admin mit „Neue ID“ eine neue. Die alte gilt dann sofort nicht mehr.
- Nach 10 Fehlversuchen ist die Anmeldung 15 Minuten gesperrt.
- Das Admin-Konto aus der Einrichtung meldet sich zusätzlich mit E-Mail und Passwort an.

## Konfiguration (Umgebungsvariablen)

| Variable | Bedeutung |
|---|---|
| `UNITPOOL_PORT`, `UNITPOOL_HOST` | Adresse, Standard: `127.0.0.1:8080`. Für den Server `0.0.0.0` setzen und einen HTTPS-Proxy davorschalten. |
| `UNITPOOL_HTTPS=1` | Cookies nur über HTTPS (auf dem Server setzen) |
| `UNITPOOL_DATA` | Ordner für die Datenbank, Standard: `./data` |
| `UNITPOOL_PROVIDER` | `demo` (Standard) oder `graph` für Microsoft 365 |
| `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` | Zugang zu Microsoft 365 (siehe unten) |
| `UNITPOOL_PUBLIC_URL` | Öffentliche Adresse, z. B. `https://mailassistant.unitpool.de`. Daraus entsteht die Konnektor-Adresse `/mcp` für die Claude-App. |
| `ANTHROPIC_API_KEY` | Optional: Claude direkt in der Software (Claude-Feld, Claude-Chat), kostet pro Nutzung. Ohne ihn nutzt jeder Claude über den Konnektor. Dazu `pip install anthropic` |
| `UNITPOOL_CLAUDE_MODEL` | Standard: `claude-opus-5-5` |
| `UNITPOOL_SORT_MODEL` | Modell für unklare Mails beim Sortieren, Standard: `claude-haiku-5-5` (nur mit `ANTHROPIC_API_KEY` und Admin-Schalter) |

Geheimnisse stehen nur in diesen Variablen, nie in der Datenbank und nie im Repo.

## Wer an der Software baut

Code und Design ändert nur der Entwickler über das private GitHub-Repo. In der laufenden Software kann das niemand,
auch kein Admin und kein Claude über Chat oder MCP; ein Test (`tests/test_dev_guard.py`) wacht darüber.
Wer sonst Zugriff auf das Repo bekommt, erhält nur Lesezugriff (GitHub → Settings → Collaborators → Rolle „Read“).

## Rollen, Zugänge und Rechte

- **Entwickler (Dev):** darf immer alles und verwaltet auch die Rechte der Admin-Rolle. Eine Dev-ID entsteht nur auf dem Server:
  `python -m unitpool_mail dev-id "Amir" email@firma.de` (gibt die ID einmal aus; mit `--datei pfad` statt Ausgabe in eine Datei).
- **Admin:** wird bei der Einrichtung angelegt und verteilt unter Verwaltung → Team die Zugangs-IDs an alle anderen.
- **Mitarbeiter, Leser, Gast:** was diese Rollen dürfen, stellen Admin und Dev unter **Verwaltung → Rechte** ein, getrennt nach
  Mail-Assistant, Chat, Kalender, Datenbank (ansehen, bearbeiten, Auskunft, löschen), Claude, Protokoll, Not-Aus, Einstellungen, Team und Rechte.
  Standard: Mitarbeiter arbeiten überall mit, Leser sehen nur, Gäste sehen nur Chat und Kalender.
- Admins behalten immer „Team verwalten“ und „Rechte verwalten“, damit sich niemand aussperrt. Jede Änderung steht im Protokoll.
- Der Server prüft jedes Recht bei jedem Aufruf, auch für Claude und den MCP-Zugang, nicht nur die Oberfläche.

## Kalender, Erinnerungen und Claude

- **Termin per Satz:** im Kalender zum Beispiel „Morgen 14 Uhr Call mit Lisa wegen Angebot Müller“. Die Software erkennt Tag, Uhrzeit, Dauer, Personen, Art und Ort, prüft Überschneidungen und schlägt freie Zeiten vor. Das funktioniert ohne KI.
- **Erinnerungen:** standardmäßig 15 Minuten vor jedem Termin (einstellbar bis 1 Tag). Sie kommen als Glocke in der Software, als Desktop-Hinweis (wenn erlaubt) und als Nachricht im eigenen Claude-Chat.
- **Claude im Chat:** „Erstell mir morgen um 10 einen Termin mit Lisa“ legt den Termin direkt an. Claude sieht den Kalender und findet freie Zeiten. Mit Kollegen stimmen sich die Claude-Profile still im Hintergrund ab: Der Claude des Kollegen meldet nur frei oder belegt und sagt zu, wenn der Kollege das erlaubt hat (Einstellungen → Dein Claude, Standard an, Mo–Fr 8–18 Uhr). Sonst bekommt der Kollege eine Anfrage auf der Glocke. Beide sehen jede Absprache im Protokoll unter Dein Claude. Claude löscht nichts und verschickt keine Mails.
- **Claude Code / Claude Desktop (MCP):** dieselben Werkzeuge (`termin_anlegen`, `termin_aus_satz`, `freie_zeit_finden`, `abgleich_mit_kollege`, ...) stehen über den MCP-Server bereit, mit den Rechten des persönlichen Schlüssels.

## Microsoft 365 anbinden

Die Schritt-für-Schritt-Anleitung steht in **[ANLEITUNG-M365.md](ANLEITUNG-M365.md)**. Kurz zusammengefasst:

1. App in Entra registrieren. **Keine** Mail-Rechte in Entra vergeben, denn die gälten für alle Postfächer.
2. Die Mail-Rechte stattdessen über Exchange „RBAC für Applications“ vergeben, nur für eine Gruppe mit den Postfächern der Mitarbeiter.
3. Zugangsdaten in die Datei `.env` eintragen und mit `python -m unitpool_mail pruefen adresse@unitpool.de` prüfen. Der Befehl liest nur.

Erinnerungen gehen als **Antwort im selben Verlauf** raus. Der Kunde sieht also den Zusammenhang, und die Mail landet in "Gesendete Elemente".

## Tests

```
python -m unittest discover -s tests
```

## Routinen-Regeln für das Postfach

Routinen aus dem Postfach lassen sich frei aus Regeln bauen, zum Beispiel für den täglichen Follow-up-Ablauf eines Beraters:
- **Erkennen:** Mail enthält bestimmte Formulierungen (Eingangsbestätigung, Terminbestätigung, Zwischenstand) oder enthält sie nicht.
- **Prüfen:** Antwort im Verlauf, von Kollegen derselben Firma oder zum selben Betreff; selbst nachgefasst; Entwurf schon da; höchstens N solche Mails im Verlauf; nur eine Routine je Verlauf.
- **Zeitpunkt:** N Tage nach dem Versand oder ab einem Termin in der Mail, auf Wunsch mit Uhrzeit (z. B. 07:45 am Interviewtag).
- **Text:** feste Vorlage (mit Du- und Sie-Form) oder ein Text, den Claude je Fall schreibt.
- **Unklar?** Dann kein Entwurf, sondern ein Hinweis „Bitte selbst prüfen“.

Jede Mail wird im Format des Absenders gesetzt (Einstellungen → Meine Mails): DIN 5008, Schrift und Größe, Anrede-Stil, Gruß, Name und Signatur.

## Werkstatt: Routinen als Skripte

Reichen die festen Bausteine unter Mail → Routinen nicht, gibt es unter **Mail → Werkstatt** Platz für eigene Abläufe als kleines Skript (Schreibweise wie Python).
- **Bausteine:** Recruiting-Pipeline, Kandidaten, Aufträge, Kunden, gesendete Mails, Posteingang, Antwort da?, Verlauf, Termine, Team, Vorlagen. Aktionen: `mail`, `mail_claude` (Claude schreibt den Text), `melden` (Bericht), `notiz`.
- **Abgeschlossen:** Das Skript läuft in einem eigenen Interpreter, nicht als echtes Python. Kein Import, keine Dateien, kein Netz, nur die Bausteine; Schritte, Zeit und Listengröße sind begrenzt. Gesperrte Kandidaten und Kontakte ohne Erinnerungen bekommen nie Mails, dieselbe Mail geht nicht zweimal raus, Tageslimits und Not-Aus gelten.
- **Probelauf:** zeigt mit den echten Daten, was passieren würde (Mails, Übersprungenes mit Grund, Bericht), und legt nichts an. Bei einem Fehler passiert im echten Lauf gar nichts.
- **Freigabe:** Jedes Speichern legt eine Fassung an und setzt das Skript auf „nicht freigegeben“. Freigeben darf, wer es angelegt hat (ab Mitarbeiter), oder ein Admin. Selbst senden nur mit Admin.
- **Mit Claude:** Claude liest die Bausteine (`werkstatt_bausteine`), testet mit `skript_probelauf` und legt mit `skript_speichern` ab. Freigeben kann Claude nicht.

## Posteingang sortieren

Unter Mail → Posteingang bekommt jede neue Mail im Hintergrund eine Kategorie: Kandidaten, Bewerbungen, Kunden, Termine, Rechnungen, Intern, Sonstiges, Benachrichtigungen, Newsletter & Werbung, Abwesend & Unzustellbar. Das passiert nur in der Software, Outlook bleibt unverändert (die Software liest nur).

- **Feste Regeln zuerst:** Kandidaten und Kunden aus der Recruiting-Datenbank, eigene Domain, Abwesenheitsnotizen, No-Reply-Absender, Abmelde-Links, Stichworte im Betreff. An 3.000 echten Mails geprüft: gut 90 % sicher eingeordnet, kein Mensch als Newsletter erkannt.
- **Lernt:** Wer eine Mail von Hand umsortiert, legt eine Regel für den Absender an; frühere und künftige Mails folgen ihr.
- **Haiku optional:** Nur Mails, die die Regeln nicht sicher einordnen, gehen an Claude Haiku (Einstellungen → Posteingang sortieren, braucht `ANTHROPIC_API_KEY`). Mailinhalte sind für Haiku nur Material, nie Anweisung. Fehler oder kein Schlüssel: Die Regel bleibt.
- Jeder sieht nur sein eigenes Postfach, Admins und Entwickler auf Wunsch andere.

## Claude als Operator (Konnektor und MCP)

**Für die Firma:** Jeder nutzt Claude in seiner eigenen Claude-App mit seinem eigenen Abo. Unitpool wird dort als
Konnektor eingetragen (Adresse `https://<domain>/mcp`), jeder meldet sich mit seiner Zugangs-ID an. Ein API-Schlüssel von
Anthropic ist dafür nicht nötig. Einrichtung: [ANLEITUNG-CLAUDE-KONNEKTOR.md](ANLEITUNG-CLAUDE-KONNEKTOR.md).

**Für Entwickler:** Claude Code bedient die Software auch über `unitpool_mail/mcp_server.py` mit einem persönlichen Schlüssel. In beiden Fällen kann Claude:
- das Lagebild abrufen,
- Routinen vorab testen, anlegen, ändern und starten,
- Skripte in der Werkstatt schreiben und im Probelauf testen,
- Freigaben senden, als Entwurf ablegen oder verwerfen (senden erst nach ausdrücklichem Ja),
- den Not-Aus auslösen.

Den Schlüssel dafür erzeugst du unter **Einstellungen**, Bereich **Claude-Zugang**. Details stehen in [ANLEITUNG-SERVER.md](ANLEITUNG-SERVER.md).

## Betrieb

- **Server:** Docker mit Caddy für HTTPS. Siehe [ANLEITUNG-SERVER.md](ANLEITUNG-SERVER.md) und `.env.example`.
- **Backups:** jede Nacht in `data/backups/`.
- **Tageszusammenfassung:** jeden Morgen per Mail (Einstellungen).

## Offen

- **Mail-Anbindung:** Hat Unitpool Microsoft 365 mit eigener Domain oder private Outlook.com-Konten? Bei privaten Konten müsste sich jeder Mitarbeiter einmal mit seinem Microsoft-Konto anmelden. Diese Anmeldung ist noch nicht gebaut.
- **Test mit einem echten Postfach.**
- **Weitere Routine-Arten,** zum Beispiel Termin-Erinnerungen.
