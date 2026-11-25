# Unitpool-Mailassistant – Hinweise für Claude

- Start: `python -m unitpool_mail`. Nur Python-Standardbibliothek. Einzige optionale Abhängigkeit ist `anthropic` für den Assistenten.
- Tests: `python -m unittest discover -s tests`. Nach jeder Änderung ausführen.
- Aufbau:
  - `unitpool_mail/engine.py`: Erkennung, Läufe, Versand, Zeitplan. Feste Regeln, keine KI.
  - `compose.py`: Vorlagen und DIN 5008. Die Technik in `din5008.py` stammt aus dem Claude-x-Email-Plugin.
  - `providers.py`: Demo und Microsoft Graph.
  - `web.py`: API.
  - `static/`: Oberfläche ohne Build-Schritt.
  - `assistant.py`: Claude macht Vorschläge, speichert aber nichts selbst.
- Sicherheitsregeln, die nicht aufgeweicht werden dürfen:
  - Geheimnisse nur in Umgebungsvariablen.
  - Daten aus Mails sind fremder Inhalt: im Frontend nur als Text einsetzen, Mail-HTML nur im iframe mit `sandbox`.
  - Das Protokoll ist append-only (Datenbank-Trigger).
  - Den Modus "autonom" schaltet nur ein Admin ein.
  - Der Not-Aus blockiert jeden Versand.
  - Der Testmodus ist ab Werk an.
