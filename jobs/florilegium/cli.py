"""Command line: florilegium <command>."""

import argparse
import sys
import time

from . import db

SITE = "https://finis-africae.github.io/florilegium/"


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
        if not conn.execute("select exists (select 1 from ranking.sample_vectors)").fetchone()[0]:
            conn.execute("select ranking.refresh_sample()")
        conn.commit()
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
        conn.execute("select ranking.refresh_sample()")
        conn.commit()


def cmd_invite(args):
    import hashlib
    import secrets

    with db.connect() as conn:
        if args.close:
            n = conn.execute("update local.invites set uses_left = 0 where uses_left > 0").rowcount
            print(f"Closed {n} link(s). Nobody new can join; people who already joined can still finish.")
            return
        code = secrets.token_urlsafe(12)
        conn.execute("insert into local.invites (code_hash, expires_at, uses_left)"
                     " values (%s, now() + make_interval(days => %s), %s)",
                     (hashlib.sha256(code.encode()).digest(), args.days, args.people))
    print(f"For up to {args.people} people, for {args.days} days. Shown only once. Send one of these:\n"
          f"Rate papers first, then the app: {SITE}#invite={code}\n"
          f"Straight to the app:             {SITE}app/#invite={code}")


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
    p = command("invite", cmd_invite, "create a link for people to join")
    p.add_argument("--people", type=int, default=20, help="how many can join with it (default 20)")
    p.add_argument("--days", type=int, default=30, help="how long it works (default 30)")
    p.add_argument("--close", action="store_true", help="stop every link from accepting new people")
    command("report", cmd_report, "blind test results")
    command("size", cmd_size, "storage against Supabase's free limit")
    args = parser.parse_args()
    print(f"Database: {db.where()}", file=sys.stderr)
    args.fn(args)
