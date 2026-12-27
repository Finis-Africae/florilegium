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
            c.execute("create schema extensions")  # Supabase creates this in its main database
        db.migrate(DSN)
        yield DSN
        admin.execute(f"drop database if exists {NAME} with (force)")


@pytest.fixture
def conn(dsn, monkeypatch):
    monkeypatch.setattr(db, "total_bytes", lambda _: 100e6)  # the real one counts every local database
    with db.connect(dsn) as c:
        c.execute("truncate papers, embeddings, local.testers restart identity cascade")
        c.execute("delete from job_state where name <> 'arxiv_lock'")
        c.execute("update job_state set updated_at = 'epoch'")
        c.commit()
        yield c
        c.rollback()
