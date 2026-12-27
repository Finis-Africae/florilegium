"""Command line: florilegium <command>."""

import argparse
import sys
import time

from . import db


def client():
    from .arxiv import Client, Gate

    return Client(Gate(db.url()))


def cmd_migrate(_):
    print("applied:", ", ".join(db.migrate()) or "nothing new")


def cmd_daily(args):
    from .ingest import backfill_licenses, run_daily

    embed = None
    if not args.no_embed:
        from .embed import embed_missing as embed
    arxiv = client()
    with db.connect() as conn:
        start = time.time()
        r = run_daily(conn, arxiv, embed)
        if args.licenses:
            print(f"licenses added: {backfill_licenses(conn, arxiv, args.licenses):,}")
        print(f"{r} in {time.time() - start:.0f}s, {arxiv.requests} arXiv requests")
    if r.alerts:
        sys.exit("ALERT: " + " ".join(r.alerts))  # a failed run is what emails the owners


def cmd_classics(_):
    from datetime import UTC, datetime

    from .classics import run
    from .embed import embed_missing
    from .openalex import BudgetSpent

    with db.connect() as conn:
        try:
            print(run(conn, client(), datetime.now(UTC).date()))
        except BudgetSpent as e:
            sys.exit(f"STOPPED: {e}")
        print(f"embedded {embed_missing(conn):,}")


def cmd_serve(args):
    import socket

    import uvicorn

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    if args.lan:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 1))  # sends nothing; finds this computer's network address
            print(f"Friends on the same Wi-Fi: http://{s.getsockname()[0]}:{args.port}")
    uvicorn.run("florilegium.server:app", host=host, port=args.port, log_level="warning")


def cmd_size(_):
    from .report import size

    with db.connect() as conn:
        print(size(conn))


def cmd_report(_):
    from .report import ratings

    with db.connect() as conn:
        print(ratings(conn))


def main():
    parser = argparse.ArgumentParser(prog="florilegium")
    sub = parser.add_subparsers(required=True)

    def command(name, fn, text):
        p = sub.add_parser(name, help=text)
        p.set_defaults(fn=fn)
        return p

    command("migrate", cmd_migrate, "create or update tables")
    p = command("daily", cmd_daily, "load papers changed since the last success")
    p.add_argument("--no-embed", action="store_true")
    p.add_argument("--licenses", type=int, default=0, metavar="N", help="also fetch N missing licenses")
    command("classics", cmd_classics, "choose classics again (every three months)")
    p = command("serve", cmd_serve, "open the blind test page")
    p.add_argument("--port", type=int, default=8017)
    p.add_argument("--lan", action="store_true", help="let friends on the same Wi-Fi take the test")
    command("report", cmd_report, "blind test results")
    command("size", cmd_size, "storage against Supabase's free limit")
    args = parser.parse_args()
    args.fn(args)
