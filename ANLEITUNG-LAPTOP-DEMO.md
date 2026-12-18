# Vorführ-Version auf einem Laptop einrichten

Die Vorführ-Version läuft ganz auf dem Laptop, mit Beispieldaten aus dem Recruiting: Mails, Kandidaten, Kunden, Aufträge,
Termine und Chat. Das Postfach ist simuliert, es geht **nie** eine Mail raus und kein echtes Postfach wird angefasst.
Nach der Einrichtung braucht sie kein Internet.

## Kurz (von Hand, etwa 10 Minuten)

1. **Python installieren:** https://www.python.org/downloads/ → Installer starten → unten **„Add python.exe to PATH“ anhaken** → Install.
2. **Code holen:** Das Repo ist privat. Im Browser bei github.com anmelden, `xSiTeX/Unitpool---Mailassistance` öffnen →
   **Code → Download ZIP** → ZIP entpacken (z. B. nach `Dokumente\Unitpool`).
3. Im entpackten Ordner **`Demo-starten.bat`** doppelklicken. Der Browser öffnet sich mit http://localhost:8080.
4. Anmelden mit der **Dev-ID**, die im schwarzen Fenster steht (auch in `demo-daten\ANMELDUNG.txt`). Sie ist fest und gilt
   immer, auch nach dem Zurücksetzen und nach Fehlversuchen, aber nur in der Vorführ-Version. Daneben steht Mehdis Admin-ID,
   die bei jedem Start neu ist.
   Meldet das Fenster „Port 8080 ist schon belegt“, läuft die Vorführung schon: dieses Fenster schließen und im offenen Browser anmelden.
5. Das schwarze Fenster offen lassen, solange du vorführst. Beenden mit Strg+C oder Fenster schließen.

Termine und „Heute für dich“ hängen am Tag, an dem die Beispieldaten angelegt wurden. Am Vorführtag einmal
**`Demo-zuruecksetzen.bat`** starten, dann passt alles zum heutigen Datum.

## Mit Claude auf dem Laptop (Claude Code)

Sag Claude: *„Richte die Unitpool-Vorführ-Version nach ANLEITUNG-LAPTOP-DEMO.md aus dem Repo xSiTeX/Unitpool---Mailassistance ein.“*

Schritte für Claude (Windows, PowerShell). Anmeldungen macht immer der Mensch selbst, Claude gibt nie Passwörter ein:

```powershell
winget install -e --id Python.Python.3.13
winget install -e --id Git.Git
winget install -e --id GitHub.cli
```
Danach ein neues Terminal öffnen (damit `python`, `git` und `gh` gefunden werden), dann:
```powershell
gh auth login
```
Den Anmeldeschritt im Browser erledigt der Mensch. Danach:
```powershell
cd $HOME\Documents
gh repo clone xSiTeX/Unitpool---Mailassistance Unitpool
cd Unitpool
python -m unittest discover -s tests
python -m unitpool_mail demo --neu
```
- Die Tests müssen alle „OK“ melden. Wenn nicht: nicht weitermachen, Fehlermeldung zeigen.
- `demo --neu` legt die Beispieldaten an, zeigt die Zugangs-ID und öffnet den Browser. Später reicht `Demo-starten.bat`.
- **Keine `.env` anlegen** und keine Zugangsdaten eintragen: Die Vorführ-Version braucht keine und nutzt immer das simulierte Postfach.
- Port 8080 belegt? Mit `$env:UNITPOOL_PORT=8090; python -m unitpool_mail demo` auf einem anderen Port starten.
- Code, Oberfläche und Design ändert nur der Entwickler Amir (siehe CLAUDE.md). Auf dem Laptop wird nur installiert und gestartet.

## Was man zeigen kann

- **Start → „Heute für dich“:** Freigaben, eine Antwort, die auf Claude wartet, eine Mail, die Lena zugewiesen hat, ungelesene Mails, ein Kandidat mit fälligem Update.
- **Posteingang** (Knopf oben rechts): wie Outlook mit Ordnern, „Relevant“ und „Sonstige“. In einer Mail: Antworten, Nachverfolgen, Zuweisen, Datenbank (Kandidat anlegen oder verknüpfen), Notizen.
- **Datenbank:** Kandidaten, Aufträge mit Pipeline, Kunden. Im Kandidatenprofil stehen seine Mails.
- **Routinen:** Mail → Routinen → Neue Routine, z. B. „Sofort bei einem Ereignis“: Kandidat kommt ins Interview → Mail zur Freigabe.
- **Kalender** und **Chat** mit Beispielterminen und -nachrichten.
- **Klick auf den eigenen Namen unten links:** Konto, Mail-Formate (Calibri 11 / Arial 10), Darstellung hell/dunkel.

Nicht in der Vorführ-Version: der Claude-Chat in der Software (braucht einen API-Schlüssel) und der Konnektor für die
Claude-App (braucht einen Server mit HTTPS). Beides läuft später auf dem echten Server.
