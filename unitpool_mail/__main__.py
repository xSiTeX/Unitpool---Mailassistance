"""Start: python -m unitpool_mail
Prüfen der Microsoft-365-Anbindung (nur lesend): python -m unitpool_mail pruefen postfach@firma.de
Entwickler-Zugang (Dev-ID) anlegen oder erneuern: python -m unitpool_mail dev-id "Name" email@firma.de [--datei pfad]
Persönliches Outlook-Postfach zum Testen anmelden: python -m unitpool_mail outlook-anmelden
Vorführ-Version mit Beispieldaten (sendet nichts): python -m unitpool_mail demo [--neu] [--kein-browser]"""
import sys

from . import VERSION, auth, compose, config, db, engine, providers, web


def utf8():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass


def check(mailboxes):
    """Prüft Zugangsdaten und Lesezugriff je Postfach. Verschickt nichts, ändert nichts."""
    print("Prüfe Microsoft-365-Anbindung (nur lesend) ...")
    missing = [k for k in ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET") if not getattr(config, k)]
    if missing:
        print("  FEHLT: %s (Umgebungsvariable oder .env-Datei)" % ", ".join(missing))
        return 1
    p = providers.GraphProvider()
    ok, info = p.check()
    print("  Anmeldung: %s" % ("OK" if ok else "FEHLER – " + info))
    if not ok:
        return 1
    if not mailboxes:
        print("  Tipp: Postfächer angeben, z. B. python -m unitpool_mail pruefen anna@unitpool.de")
    bad = 0
    for mb in mailboxes:
        try:
            last = p.probe(mb)
            print("  %s: OK, Lesezugriff auf Gesendete Elemente%s" % (
                mb, " (letzte Mail: %s)" % (last.get("sentDateTime") or "")[:10] if last else " (Ordner leer)"))
        except providers.ProviderError as e:
            bad += 1
            print("  %s: FEHLER – %s" % (mb, e))
    if config.PROVIDER != "graph":
        print("  Hinweis: UNITPOOL_PROVIDER=graph setzen, sonst läuft die Software weiter mit Demo-Daten.")
    return 1 if bad else 0


def dev_id(args):
    """Entwickler-Zugang anlegen oder erneuern. Nur auf dem Server möglich, nicht über die Oberfläche.
    python -m unitpool_mail dev-id "Name" email@firma.de [--datei pfad]"""
    out = None
    if "--datei" in args:
        i = args.index("--datei")
        out = args[i + 1] if i + 1 < len(args) else None
        args = args[:i] + args[i + 2:]
    if len(args) < 2:
        print('Aufruf: python -m unitpool_mail dev-id "Name" email@firma.de [--datei pfad]')
        return 1
    if db.PATH is None:   # nur einmal öffnen; Tests haben ihre eigene Datenbank schon geöffnet
        db.init()
    name, email = args[0], args[1].strip().lower()
    u = db.one("SELECT * FROM users WHERE email=?", (email,))
    if u:
        db.x("UPDATE users SET role='dev', active=1 WHERE id=?", (u["id"],))
        db.audit(None, "Entwickler-Zugang erneuert (Server)", u["name"])
        aid = auth.issue_access_id(u["id"], None)
    else:
        _, aid = auth.create_member(name, email, "dev", None)
    text = "Unitpool-Entwickler-Zugang\nName: %s\nE-Mail: %s\nRolle: Entwickler\nZugangs-ID: %s\n" % (u["name"] if u else name, email, aid)
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("\n" + text)
        print("Entwickler-Zugang gespeichert in %s" % out)
    else:
        print(text)
    return 0


def outlook_login():
    """Einmal anmelden (Gerätecode). Danach UNITPOOL_PROVIDER=outlook setzen und den Server neu starten."""
    p = providers.OutlookProvider()
    print("Anmeldung am persönlichen Outlook-Postfach (Datenordner: %s)" % config.DATA_DIR)
    try:
        account = p.device_login()
    except providers.ProviderError as e:
        print("  FEHLER – %s" % e)
        return 1
    print("  Angemeldet: %s" % (account or "Konto"))
    print("  Das Erneuerungs-Token liegt in %s (gehört nie ins Repo)." % p.path)
    if config.PROVIDER != "outlook":
        print("  Jetzt UNITPOOL_PROVIDER=outlook in die .env schreiben und den Server neu starten.")
    return 0


def demo_cmd(args):
    """Vorführ-Version: eigene Datenbank mit Beispieldaten, simuliertes Postfach, öffnet den Browser."""
    import os
    import threading
    import webbrowser
    from . import demo
    print("Unitpool – Vorführ-Version (nur Beispieldaten, es wird nichts verschickt)")
    if "--neu" in args:
        print("  Beispieldaten werden frisch angelegt ...")
    try:                                   # erst den Port prüfen: ein zweiter Start darf die Daten und IDs nicht anfassen
        srv = web.make_server()
    except OSError:
        print("\nPort %d ist schon belegt: Die Vorführung (oder ein anderer Unitpool) läuft wohl schon in einem anderen Fenster."
              "\nDieses Fenster schließen und im offenen Browser mit der Dev-ID anmelden, oder das andere Fenster vorher beenden." % config.PORT)
        return 1
    path = demo.open_db("--neu" in args)
    aid = demo.login_id()
    url = "http://localhost:%d" % config.PORT
    print("  Dev-ID (gilt immer):  %s" % demo.DEV_ID)
    print("  Admin-ID (Mehdi):     %s" % aid)
    print("  (steht auch in %s)" % os.path.join(path, "ANMELDUNG.txt"))
    if "--kein-browser" not in args:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    return serve(srv)


def serve(srv=None):
    if srv is None:
        db.init()
        compose.seed_templates()
        srv = web.make_server()
    sched = engine.Scheduler()
    sched.start()
    host, port = srv.server_address[:2]
    print("Unitpool-Mailassistant %s" % VERSION)
    print("  Adresse:      http://%s:%d" % ("localhost" if host in ("127.0.0.1", "0.0.0.0") else host, port))
    print("  Daten:        %s" % db.PATH)
    print("  Mail:         %s" % providers.get().label)
    if config.ENV_FILE:
        print("  Einstellungen aus: %s" % config.ENV_FILE)
    if auth.needs_setup():
        print("  Einrichtung:  Code für das erste Admin-Konto: %s" % web.SETUP_TOKEN)
    print("Beenden mit Strg+C.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sched.stop_event.set()
        srv.server_close()
    return 0


def main(argv=None):
    utf8()
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("pruefen", "prüfen", "check"):
        return check(args[1:])
    if args and args[0] in ("outlook-anmelden", "outlook-login"):
        return outlook_login()
    if args and args[0] in ("dev-id", "entwickler"):
        return dev_id(args[1:])
    if args and args[0] in ("demo", "vorfuehrung"):
        return demo_cmd(args[1:])
    if args and args[0] in ("-h", "--help", "hilfe"):
        print(__doc__)
        return 0
    return serve()


if __name__ == "__main__":
    sys.exit(main())
