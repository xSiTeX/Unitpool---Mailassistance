"""Start: python -m unitpool_mail
Prüfen der Microsoft-365-Anbindung (nur lesend): python -m unitpool_mail pruefen postfach@firma.de"""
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


def serve():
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
    if args and args[0] in ("-h", "--help", "hilfe"):
        print(__doc__)
        return 0
    return serve()


if __name__ == "__main__":
    sys.exit(main())
