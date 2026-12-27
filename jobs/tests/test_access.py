"""What the friends' login may and may not do, and which database each command uses."""

import psycopg
import pytest
from fake import library
from fastapi.testclient import TestClient
from psycopg.errors import InsufficientPrivilege

from florilegium import blindtest, db, server


@pytest.fixture
def friend(conn, dsn, monkeypatch):
    """The rating page, connected with the limited login instead of the owner's."""
    library(conn)
    db.friends_login(conn, "only-for-this-test")
    limited = dsn.replace("postgres:postgres@", "tester:only-for-this-test@")
    monkeypatch.setattr(db, "url", lambda: limited)
    yield TestClient(server.app), limited
    server.pool(limited).close()
    server.pool.cache_clear()
    db.friends_login(conn, None)


def take_test(web):
    token = web.post("/api/testers", json={"name": "Ana", "categories": ["quant-ph"]}).json()["token"]
    ids = [p["id"] for p in web.get(f"/api/testers/{token}/picks").json()][:3]
    assert web.post(f"/api/testers/{token}/test", json={"paper_ids": ids}).status_code == 200
    cards = web.get(f"/api/testers/{token}/cards").json()
    for c in cards:
        r = web.post(f"/api/testers/{token}/ratings", json={"position": c["position"], "would_open": True})
        assert r.status_code == 200
    return token, cards


def test_a_friend_can_take_the_whole_test(friend, conn):
    web, _ = friend
    _, cards = take_test(web)
    assert blindtest.report(conn)["people"][0]["rated"] == len(cards) >= 20


@pytest.mark.parametrize("attempt", [
    "delete from local.ratings", "delete from local.testers", "delete from papers", "truncate local.ratings",
    "drop table local.ratings", "update papers set title = 'x'", "insert into embeddings values (1, 1, null)",
    "select ours from local.ratings", "select newest from local.ratings", "select * from local.ratings",
    "update local.ratings set ours = 'interest'", "update local.testers set name = 'x'",
    "create table public.mine (id int)", "create table local.mine (id int)", "delete from job_state"])
def test_a_friend_cannot_delete_or_peek(friend, attempt):
    web, limited = friend
    take_test(web)
    with psycopg.connect(limited, options="-c search_path=public,extensions") as c, pytest.raises(InsufficientPrivilege):
        c.execute(attempt)


def test_a_friend_shares_the_arxiv_lock_and_sees_no_other_job_state(friend, conn):
    from florilegium.arxiv import Gate
    from florilegium.ingest import set_state

    set_state(conn, "daily", {"last_success": "2026-12-27"})
    conn.commit()
    _, limited = friend
    assert Gate(limited, interval=0).run(lambda: b"ok") == b"ok"
    with psycopg.connect(limited) as c:
        assert c.execute("select array_agg(name) from job_state").fetchone()[0] == ["arxiv_lock"]
        assert c.execute("update job_state set updated_at = now() where name = 'daily'").rowcount == 0


def test_switching_the_login_off_works(friend, conn):
    _, limited = friend
    db.friends_login(conn, None)
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(limited)


def test_which_database_is_used(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "ENV_FILE", tmp_path / ".env")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.url() == db.LOCAL_URL and db.where() == "this computer"
    (tmp_path / ".env").write_text("# note\nDATABASE_URL = 'postgresql://u:p@x.pooler.supabase.com:5432/postgres'\n")
    assert db.url() == "postgresql://u:p@x.pooler.supabase.com:5432/postgres" and db.is_hosted()
    monkeypatch.setenv("DATABASE_URL", "postgresql://elsewhere/db")
    assert db.url() == "postgresql://elsewhere/db" and not db.is_hosted()


def test_the_tests_never_use_env_files():
    from conftest import DSN
    assert "127.0.0.1:54329/florilegium_test_" in DSN
