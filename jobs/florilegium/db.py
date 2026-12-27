"""Database connection, migrations, and size.

Which database: DATABASE_URL if set, then the same line in jobs/.env, then Docker on this computer.
"""

import os
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

LOCAL_URL = "postgresql://postgres:postgres@127.0.0.1:54329/postgres"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def url() -> str:
    if value := os.environ.get("DATABASE_URL"):
        return value
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "DATABASE_URL" and value.strip():
                return value.strip().strip("\"'")
    return LOCAL_URL


def is_hosted(dsn: str | None = None) -> bool:
    host = psycopg.conninfo.conninfo_to_dict(dsn or url()).get("host", "")
    return host.endswith((".supabase.com", ".supabase.co"))


def where() -> str:
    """For people to read. Never includes the address, which holds a password."""
    return "Supabase (shared)" if is_hosted() else "this computer"


def configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
    if not conn.autocommit:
        conn.commit()


def connect(dsn: str | None = None, *, vectors: bool = True, **options) -> psycopg.Connection:
    conn = psycopg.connect(dsn or url(), connect_timeout=20, **options)
    conn.execute("set search_path = public, extensions")  # poolers ignore startup options
    if not conn.autocommit:
        conn.commit()
    if vectors:
        configure(conn)
    return conn


def migrate(dsn: str | None = None) -> list[str]:
    """Apply migrations that have not run yet. Returns the names applied.

    Recorded where Supabase's own command line looks, so it can take over later.
    """
    applied = []
    with connect(dsn, vectors=False) as conn:
        conn.execute("create schema if not exists supabase_migrations")
        conn.execute("create table if not exists supabase_migrations.schema_migrations"
                     " (version text primary key, statements text[], name text)")
        done = {r[0] for r in conn.execute("select version from supabase_migrations.schema_migrations")}
        if conn.execute("select to_regclass('local.migrations')").fetchone()[0]:  # databases from before
            done |= {r[0].split("_")[0] for r in conn.execute("select name from local.migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            version, name = f.stem.split("_", 1)
            if version not in done:
                conn.execute(f.read_text())
                conn.execute("insert into supabase_migrations.schema_migrations values (%s, %s, %s)",
                             (version, [f.read_text()], name))
                applied.append(f.name)
    return applied


def total_bytes(conn) -> int:
    """What Supabase counts against 500 MB: every database, including their own."""
    return conn.execute("select sum(pg_database_size(oid))::bigint from pg_database").fetchone()[0]


def friends_login(conn, password: str | None) -> None:
    """Give the limited login a password, or switch it off with None."""
    from psycopg import sql

    if password is None:
        conn.execute("alter role tester nologin password null")
    else:  # send only the hash, so the password never appears in the server's logs
        hashed = conn.pgconn.encrypt_password(password.encode(), b"tester", b"scram-sha-256").decode()
        conn.execute(sql.SQL("alter role tester login password {}").format(sql.Literal(hashed)))
    conn.commit()
