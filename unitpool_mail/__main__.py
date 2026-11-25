"""Start: python -m unitpool_mail"""
import sys

from . import VERSION, auth, compose, config, db, engine, providers, web


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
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


if __name__ == "__main__":
    main()
