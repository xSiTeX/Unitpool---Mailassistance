# Unitpool-Mailassistant

Interne Software von Unitpool für Routine-Mails. Claude legt Routinen an, feste Skripte führen sie schnell und zuverlässig aus. Alles ist in einer übersichtlichen Weboberfläche: Routinen, Läufe, Freigaben, Vorlagen, Kontakte, Team und Protokoll.

Version 0.1: Erinnerungs-Routinen ("keine Antwort seit X Tagen") laufen komplett. Die Anbindung an Microsoft 365 ist eingebaut, aber noch nicht mit einem echten Postfach getestet.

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
2. **Routine:** Legt fest, was erledigt wird, zum Beispiel: "21 Tage keine Antwort, Mo–Fr um 9:00 Uhr, zur Freigabe, höchstens 20 pro Tag". Anlegen kannst du sie per Formular oder mit einem Satz an Claude.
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

Neue Mitarbeiter bekommen einen Zugangscode aus dem Bereich **Team**. Jeder Code gilt einmal und 7 Tage.

## Konfiguration (Umgebungsvariablen)

| Variable | Bedeutung |
|---|---|
| `UNITPOOL_PORT`, `UNITPOOL_HOST` | Adresse, Standard: `127.0.0.1:8080`. Für den Server `0.0.0.0` setzen und einen HTTPS-Proxy davorschalten. |
| `UNITPOOL_HTTPS=1` | Cookies nur über HTTPS (auf dem Server setzen) |
| `UNITPOOL_DATA` | Ordner für die Datenbank, Standard: `./data` |
| `UNITPOOL_PROVIDER` | `demo` (Standard) oder `graph` für Microsoft 365 |
| `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` | Zugang zu Microsoft 365 (siehe unten) |
| `ANTHROPIC_API_KEY` | Zugang für den Claude-Assistenten, dazu `pip install anthropic` |
| `UNITPOOL_CLAUDE_MODEL` | Standard: `claude-opus-5-5` |

Geheimnisse stehen nur in diesen Variablen, nie in der Datenbank und nie im Repo.

## Microsoft 365 anbinden

1. Im Entra Admin Center unter **App-Registrierungen** eine neue App anlegen, zum Beispiel "Unitpool-Mailassistant".
2. Unter **API-Berechtigungen** "Microsoft Graph" wählen, dann **Anwendungsberechtigungen**: `Mail.ReadWrite` und `Mail.Send`. Danach die **Administratorzustimmung** erteilen.
3. Unter **Zertifikate & Geheimnisse** einen geheimen Clientschlüssel anlegen. Mandanten-ID, Anwendungs-ID und den Schlüssel als Umgebungsvariablen setzen und `UNITPOOL_PROVIDER=graph` setzen.
4. **Wichtig:** Ohne Einschränkung dürfte die App alle Postfächer der Firma lesen. Deshalb mit einer [Application Access Policy](https://learn.microsoft.com/graph/auth-limit-mailbox-access) (Exchange Online) auf die Postfächer der Mitarbeiter begrenzen.
5. In der Software unter **Team** jedem Konto sein Postfach zuordnen. Unter **Einstellungen** die interne Domain eintragen, zum Beispiel `unitpool.de`.

Erinnerungen gehen als **Antwort im selben Verlauf** raus. Der Kunde sieht also den Zusammenhang, und die Mail landet in "Gesendete Elemente".

## Tests

```
python -m unittest discover -s tests
```

## Nächste Schritte

- Test mit einem echten Microsoft-365-Postfach.
- MCP-Schnittstelle, damit Claude Code und Claude Desktop die Software direkt bedienen können.
- Weitere Routine-Arten, zum Beispiel Termin-Erinnerungen oder Nachfassen nach Angeboten mit Frist.
- Docker-Paket und Anleitung für den Server.
