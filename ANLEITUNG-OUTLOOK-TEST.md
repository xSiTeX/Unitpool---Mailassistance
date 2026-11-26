# Mit dem eigenen Outlook-Postfach testen

Damit testest du den Mailassistant mit einem **persönlichen** Microsoft-Konto (zum Beispiel `@outlook.de`, `@outlook.com`, `@hotmail.de`). Die Software liest und sendet über dieselbe Microsoft-Graph-Schnittstelle wie später bei Unitpool (Microsoft 365), nur angemeldet als du selbst.

**Dauer:** etwa 10 Minuten. **Kosten:** keine. App-Registrierungen gehören zur kostenlosen Stufe von Microsoft Entra.

> **Für Claude:** Frag nie nach Passwörtern oder Codes aus der Microsoft-Anmeldung. Die Client-ID ist kein Geheimnis, die Anmeldung macht der Nutzer selbst im Browser.

## 1. App registrieren (Azure-Portal)

1. Öffne portal.azure.com und suche oben nach **App-Registrierungen**. Wähle **Neue Registrierung**.
   - Name: `Unitpool-Mailassistant Test`
   - Unterstützte Kontotypen: **Nur persönliche Microsoft-Konten**
   - Umleitungs-URI: leer lassen. Dann **Registrieren**.
2. Auf der Übersichtsseite die **Anwendungs-ID (Client)** kopieren. Das ist `OUTLOOK_CLIENT_ID`.
3. Links **Authentifizierung** öffnen. Ganz unten **Öffentliche Clientflows zulassen** auf **Ja** stellen und **Speichern**.
   - Ohne diesen Schalter lehnt Microsoft die Anmeldung mit Code ab.
4. **Kein** geheimer Clientschlüssel nötig. Unter **API-Berechtigungen** musst du nichts hinzufügen: Die Software fragt beim Anmelden selbst nach „Mails lesen und schreiben“ und „Mails senden“, und du stimmst einmal zu.

## 2. In die `.env` eintragen

Im Ordner der Software die Datei `.env` öffnen (oder aus `.env.example` kopieren) und eintragen:

```
UNITPOOL_PROVIDER=outlook
OUTLOOK_CLIENT_ID=<Anwendungs-ID aus Schritt 1.2>
```

## 3. Einmal anmelden

```powershell
python -m unitpool_mail outlook-anmelden
```

Es erscheint ein Code und die Adresse `https://www.microsoft.com/link`. Dort den Code eingeben, mit deinem Outlook-Konto anmelden und zustimmen. Danach meldet der Befehl `Angemeldet: deine@outlook.de`.

- Microsoft gibt ein **Erneuerungs-Token** aus. Es liegt in `outlook-anmeldung.json` im Datenordner, nie im Repo und nie in der Datenbank. Wer die Datei hat, kann dein Postfach lesen: nicht weitergeben.
- Zugriff wieder entziehen: account.microsoft.com → **Datenschutz** → **Apps und Dienste** → App entfernen, und die Datei löschen.
- Nutzt du einen eigenen Datenordner (`UNITPOOL_DATA`), muss er beim Anmelden und beim Server-Start derselbe sein.

## 4. Testmail-Routine anlegen

1. Server starten (`python -m unitpool_mail`). Oben in der Konsole muss stehen: `Mail: Outlook.com (persönliches Postfach, Test)`.
2. **Verwaltung → Einstellungen:** Testadresse eintragen (deine zweite Adresse). Testmodus anlassen.
3. **Mail → Routinen → Neue Routine**, Art **Testmail**.
   - Postfach: deine Outlook-Adresse.
   - Alle 5 Minuten, Stopp nach 12 Mails (1 Stunde).
   - **Vorschau der Testmail** zeigt die Mail, bevor etwas rausgeht.
4. Speichern. Die erste Mail geht innerhalb von 20 Sekunden raus, danach alle 5 Minuten. Nach 12 Mails pausiert die Routine von selbst. **Fortsetzen** startet einen neuen Durchgang.

**Was geschützt ist:**
- Testmails gehen **nur** an die Testadresse, egal was in der Vorlage steht.
- Der **Not-Aus** stoppt sie sofort.
- Das Tageslimit gilt auch hier.
- Schneller als alle 5 Minuten geht nicht. Microsoft sperrt private Konten, die zu viele gleiche Mails schicken.

## Fehler

| Meldung | Was tun |
|---|---|
| `OUTLOOK_CLIENT_ID fehlt` | Schritt 2, dann Server neu starten |
| `Noch nicht angemeldet` | Schritt 3 |
| `Microsoft lehnt die Anmeldung ab: unauthorized_client` | Schritt 1.3: öffentliche Clientflows zulassen |
| `Anmeldung abgelaufen oder widerrufen` | Schritt 3 wiederholen |
| `Microsoft Graph 403` | Bei der Anmeldung nicht allen Rechten zugestimmt: Schritt 3 wiederholen |
