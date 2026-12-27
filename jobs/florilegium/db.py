"""Database connection, migrations, and size reporting."""

import os
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

DEFAULT_URL = "postgresql://postgres:postgres@127.0.0.1:54329/postgres"
MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
EVAL_SCHEMA = Path(__file__).with_name("eval_schema.sql")  # local only, never on Supabase


def url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def connect(dsn: str | None = None, *, vectors: bool = True) -> psycopg.Connection:
    conn = psycopg.connect(dsn or url(), options="-c search_path=public,extensions")
    if vectors:
        register_vector(conn)
        conn.commit()
    return conn


def migrate(dsn: str | None = None) -> list[str]:
    """Apply migrations that have not run yet. Returns the names applied."""
    applied = []
    with connect(dsn, vectors=False) as conn:
        conn.execute("create schema if not exists local")
        conn.execute("create table if not exists local.migrations (name text primary key)")
        done = {r[0] for r in conn.execute("select name from local.migrations")}
        files = sorted(MIGRATIONS.glob("*.sql")) + ([EVAL_SCHEMA] if EVAL_SCHEMA.exists() else [])
        for f in files:
            if f.name not in done:
                conn.execute(f.read_text())
                conn.execute("insert into local.migrations values (%s)", (f.name,))
                applied.append(f.name)
    return applied


def total_bytes(conn) -> int:
    """What Supabase counts against 500 MB: every database, including their own ~50 MB."""
    return conn.execute("select sum(pg_database_size(oid))::bigint from pg_database").fetchone()[0]
