# Microsoft 365 anbinden

Diese Anleitung verbindet den Unitpool-Mailassistant mit den Postfächern der Mitarbeiter. Danach sieht die Software die gesendeten Mails dieser Postfächer und kann Erinnerungen als Antwort im selben Verlauf verschicken.

**Dauer:** etwa 30 Minuten, dazu bis zu 2 Stunden Wartezeit, bis Microsoft die Rechte freigibt.

**Du brauchst:**
- ein Konto mit den Rollen **Globaler Administrator** oder **Anwendungsadministrator** und **Exchange-Administrator**,
- einen Windows-PC mit PowerShell.

> **Für Claude:** Hilf Schritt für Schritt, aber frag nie nach dem geheimen Schlüssel oder nach Passwörtern. Der Admin trägt den Schlüssel selbst in die `.env`-Datei ein. Microsoft-Rechte vergibt nur der Admin.

## Warum der Weg über Exchange?

Wenn man der App die Mail-Rechte direkt in Entra gibt, darf sie **alle Postfächer der Firma** lesen, auch die der Geschäftsführung.

Microsoft bietet dafür eine bessere Lösung: „RBAC für Applications“ in Exchange Online. Damit gelten die Rechte **nur für die Postfächer einer Gruppe**.

Diese Rechte addieren sich mit Entra-Rechten. Deshalb gilt:

> **Gib der App in Entra KEINE Mail-Berechtigungen** (kein `Mail.ReadWrite`, kein `Mail.Send` und keine Administratorzustimmung dafür).

## 1. App registrieren (Entra Admin Center)

1. Gehe auf entra.microsoft.com und öffne **Identität**, dann **Anwendungen**, dann **App-Registrierungen**. Wähle **Neue Registrierung**.
   - Name: `Unitpool-Mailassistant`
   - Kontotypen: **Nur Konten in diesem Organisationsverzeichnis**
   - Umleitungs-URI: leer lassen. Dann **Registrieren**.
2. Auf der Übersichtsseite zwei Werte notieren:
   - **Anwendungs-ID (Client)**: das ist `GRAPH_CLIENT_ID`.
   - **Verzeichnis-ID (Mandant)**: das ist `GRAPH_TENANT_ID`.
3. Öffne **Zertifikate & Geheimnisse** und wähle **Neuer geheimer Clientschlüssel**.
   - Beschreibung: `Server`
   - Ablauf: 24 Monate
   - Den **Wert** sofort kopieren, er erscheint nur einmal. Das ist `GRAPH_CLIENT_SECRET`.
   - Trag dir das Ablaufdatum in den Kalender ein, einen Monat vorher erneuern.
4. **API-Berechtigungen:** nichts für Mail hinzufügen (siehe oben). `User.Read` (delegiert) darf stehen bleiben.
5. Öffne **Unternehmensanwendungen** und dort `Unitpool-Mailassistant`. Notiere die **Objekt-ID** von dieser Seite.
   - Achtung: Das ist **nicht** die ID aus „App-Registrierungen“.
   - Unten heißt sie `<OBJEKT-ID>`.

## 2. Gruppe für die Postfächer anlegen (Exchange Admin Center)

1. Gehe auf admin.exchange.microsoft.com, dann **Empfänger**, dann **Gruppen**. Wähle **E-Mail-aktivierte Sicherheitsgruppe** und dann **Gruppe hinzufügen**.
   - Name: `Unitpool Mailassistant`
   - Adresse zum Beispiel `mailassistant-postfaecher@unitpool.de`
2. Als **direkte Mitglieder** die Postfächer eintragen, aus denen Erinnerungen gehen sollen, zum Beispiel deins und die der 4 Mitarbeiter.
   - Verschachtelte Gruppen zählen nicht.
   - Neue Mitarbeiter später einfach hier hinzufügen.

## 3. Rechte zuweisen (Exchange Online PowerShell)

PowerShell öffnen und einmalig das Modul installieren:

```powershell
Install-Module ExchangeOnlineManagement -Scope CurrentUser
```

Anmelden (es öffnet sich ein Microsoft-Fenster):

```powershell
Connect-ExchangeOnline
```

Danach diese Befehle ausführen. Die Platzhalter `<CLIENT-ID>` und `<OBJEKT-ID>` ersetzt du durch die Werte aus Schritt 1:

```powershell
New-ServicePrincipal -AppId "<CLIENT-ID>" -ObjectId "<OBJEKT-ID>" -DisplayName "Unitpool-Mailassistant"

$dn = (Get-Group "Unitpool Mailassistant").DistinguishedName
New-ManagementScope -Name "Unitpool Mailassistant Postfaecher" -RecipientRestrictionFilter "MemberOfGroup -eq '$dn'"

New-ManagementRoleAssignment -App "<OBJEKT-ID>" -Role "Application Mail.ReadWrite" -CustomResourceScope "Unitpool Mailassistant Postfaecher"
New-ManagementRoleAssignment -App "<OBJEKT-ID>" -Role "Application Mail.Send" -CustomResourceScope "Unitpool Mailassistant Postfaecher"
```

Kontrolle, die sofort wirkt:

```powershell
Test-ServicePrincipalAuthorization -Identity "<OBJEKT-ID>" -Resource "mitarbeiter@unitpool.de" | Format-Table
Test-ServicePrincipalAuthorization -Identity "<OBJEKT-ID>" -Resource "jemand-anderes@unitpool.de" | Format-Table
```

- Beim Mitglied der Gruppe muss bei beiden Rollen `InScope` auf **True** stehen.
- Beim Nicht-Mitglied muss es **False** sein. Genau das ist der Schutz.

**Wichtig:** Im echten Betrieb wirken neue Zuweisungen erst nach **30 Minuten bis 2 Stunden**.

## 4. Zugangsdaten auf dem Server eintragen

Im Ordner, aus dem die Software startet, eine Datei `.env` anlegen. Sie steht in `.gitignore` und gehört nie ins Repo:

```
UNITPOOL_PROVIDER=graph
GRAPH_TENANT_ID=<Verzeichnis-ID>
GRAPH_CLIENT_ID=<Anwendungs-ID>
GRAPH_CLIENT_SECRET=<geheimer Wert>
```

Die Datei sollte nur der Admin lesen können. Unter Windows: Rechtsklick, **Eigenschaften**, **Sicherheit**.

## 5. Verbindung prüfen

Dieser Befehl liest nur und verschickt nichts:

```powershell
python -m unitpool_mail pruefen mitarbeiter@unitpool.de jemand-anderes@unitpool.de
```

- Bei Mitgliedern der Gruppe muss **OK** stehen.
- Bei allen anderen muss **FEHLER 403** stehen. Das ist richtig so.
- Steht bei einem Mitglied noch 403, sind die 2 Stunden aus Schritt 3 noch nicht um.

## 6. In der Software einrichten

1. Starte die Software mit `python -m unitpool_mail` und melde dich als Admin an.
2. Unter **Einstellungen**:
   - Interne Domain: `unitpool.de`
   - Testadresse: deine eigene Adresse
   - **Testmodus an lassen**
3. Unter **Team**: Jedem Konto sein Postfach zuordnen. Mitarbeiter bekommen ihre Zugangscodes hier.
4. Eine Routine im Modus **Zur Freigabe** anlegen, die **Vorschau** prüfen, dann **Jetzt ausführen** und ein paar Mails freigeben. Im Testmodus landen sie bei dir.
5. Passt alles: Testmodus aus. Ab jetzt gehen Erinnerungen als Antwort im ursprünglichen Verlauf an die Kunden.

## Fehlerhilfe

- **„Anmeldung abgelehnt“ (401):** Mandanten-ID, Client-ID oder Schlüssel stimmen nicht, oder der Schlüssel ist abgelaufen.
- **„Kein Zugriff“ (403):** Das Postfach ist nicht in der Gruppe, oder die Wartezeit läuft noch. `Test-ServicePrincipalAuthorization` zeigt den echten Stand.
- **Die App sieht doch alle Postfächer:** Dann sind in Entra noch Mail-Rechte eingetragen. Entferne sie unter App-Registrierungen, API-Berechtigungen, und widerrufe die Administratorzustimmung.

Quelle: [Microsoft Learn – Role Based Access Control for Applications in Exchange Online](https://learn.microsoft.com/exchange/permissions-exo/application-rbac)
