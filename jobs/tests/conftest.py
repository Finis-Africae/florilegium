import os

import psycopg
import pytest

from florilegium import db

NAME = f"florilegium_test_{os.getpid()}"  # one each, so test files can run side by side
DSN = db.LOCAL_URL.rsplit("/", 1)[0] + "/" + NAME  # never .env, which may point at Supabase


@pytest.fixture(scope="session")
def dsn():
    """A separate database, built from the real migrations. Never touches the loaded papers."""
    with psycopg.connect(db.LOCAL_URL, autocommit=True) as admin:
        admin.execute(f"drop database if exists {NAME} with (force)")
        admin.execute(f"create database {NAME}")
        with psycopg.connect(DSN, autocommit=True) as c:
            # Supabase provides these in its main database.
            c.execute("create schema extensions")
            c.execute("create schema auth")
            c.execute("grant usage on schema auth to anon, authenticated")
            c.execute("create table auth.users (id uuid primary key)")
            c.execute("""create function auth.uid() returns uuid language sql stable as $$
                select (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')::uuid $$""")
            # Supabase opens every new table and function to the public API. Our migrations must close them.
            for kind in ("tables", "functions"):
                c.execute(f"alter default privileges in schema public grant all on {kind} to anon, authenticated")
        # Roles belong to the whole server, so test files running side by side take turns here.
        admin.execute("select pg_advisory_lock(4242)")
        db.migrate(DSN)
        admin.execute("select pg_advisory_unlock(4242)")
        yield DSN
        admin.execute(f"drop database if exists {NAME} with (force)")


@pytest.fixture
def conn(dsn, monkeypatch):
    monkeypatch.setattr(db, "total_bytes", lambda _: 100e6)  # the real one counts every local database
    with db.connect(dsn) as c:
        c.execute("truncate auth.users, papers, embeddings, local.testers, local.invites, ranking.sample_vectors restart identity cascade")
        c.execute("delete from job_state where name <> 'arxiv_lock'")
        c.execute("update job_state set updated_at = 'epoch'")
        c.commit()
        yield c
        c.rollback()
