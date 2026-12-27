import json

import numpy as np
import pytest
from fake import library
from fastapi.testclient import TestClient

from florilegium import blindtest, db, server


@pytest.fixture
def web(conn, dsn, monkeypatch):
    library(conn)
    monkeypatch.setattr(db, "url", lambda: dsn)
    monkeypatch.setattr(blindtest.embed, "encode", lambda texts: np.ones((len(texts), 384), np.float32) / 384**0.5)
    yield TestClient(server.app)
    server.pool(dsn).close()
    server.pool.cache_clear()


def start(web, name="Ana", categories=("quant-ph",)):
    token = web.post("/api/testers", json={"name": name, "categories": list(categories)}).json()["token"]
    picks = web.get(f"/api/testers/{token}/picks").json()
    ids = [p["id"] for p in picks]
    r = web.post(f"/api/testers/{token}/test", json={"paper_ids": ids[:3], "text": "epigenetic memory", "slider": 2})
    assert r.status_code == 200, r.text
    return token, ids[:3]


def test_two_lists_of_twenty_are_mixed_and_stored(web, conn):
    token, tapped = start(web)
    rows = conn.execute("select paper_id, ours, newest, position from local.ratings order by position").fetchall()
    assert sum(bool(r[1]) for r in rows) == 20 and sum(r[2] for r in rows) == 20
    assert len({r[0] for r in rows}) == len(rows) and not {r[0] for r in rows} & set(tapped)
    assert web.get(f"/api/testers/{token}/cards").json()[0]["position"] == 0
    first_half = [bool(r[1]) for r in rows[: len(rows) // 2]]
    assert 0 < sum(first_half) < len(first_half)  # shuffled, not one list after the other


def test_nothing_sent_to_the_page_reveals_the_list(web):
    token, _ = start(web)
    cards = web.get(f"/api/testers/{token}/cards").json()
    assert set(cards[0]) == {"position", "title", "abstract", "authors", "more_authors", "category", "would_open", "known"}
    text = json.dumps(cards)
    assert not any(word in text for word in ("recent", "classic", "newest", "ours", "2026", "published"))


def test_ratings_are_saved_and_can_be_changed(web, conn):
    token, _ = start(web)
    for answer in (True, False):
        web.post(f"/api/testers/{token}/ratings", json={"position": 3, "would_open": answer, "known": True})
    assert conn.execute("select would_open, known from local.ratings where position = 3").fetchone() == (False, True)
    assert web.post(f"/api/testers/{token}/ratings", json={"position": 99, "would_open": True}).status_code == 404


def test_same_name_continues_and_the_test_stays_the_same(web, conn):
    token, _ = start(web)
    before = web.get(f"/api/testers/{token}/cards").json()
    assert web.post("/api/testers", json={"name": " ana "}).json()["token"] == token
    web.post(f"/api/testers/{token}/test", json={"slider": 5})
    assert web.get(f"/api/testers/{token}/cards").json() == before


def test_tapping_nothing_still_gives_a_test(web):
    token = web.post("/api/testers", json={"name": "Bo", "categories": ["math.CO"]}).json()["token"]
    assert web.post(f"/api/testers/{token}/test", json={}).json()["cards"] >= 20


def fill(conn, name, ours, newest, finished=True):
    tid = conn.execute("insert into local.testers (token, name, categories, slider) values (%s, %s, '{}', 2)"
                       " returning id", (name, name)).fetchone()[0]
    for n in range(40):
        mine = n < 20
        opened = n < ours if mine else n - 20 < newest
        conn.execute("insert into local.ratings values (%s, %s, %s, 'x', 'recent', %s, %s, %s)",
                     (tid, n, n, "interest" if mine else None, not mine, opened if finished or n else None))


@pytest.mark.parametrize("people, go", [
    ([(12, 6), (10, 5), (9, 8)], True),    # two of three clearly prefer ours, and everyone has 8
    ([(12, 6), (10, 7), (9, 8)], False),   # only one clear win
    ([(12, 6), (10, 5), (7, 2)], False),   # someone is under 8
    ([], None)])
def test_go_decision(conn, people, go):
    for n, (ours, newest) in enumerate(people):
        fill(conn, str(n), ours, newest)
    fill(conn, "unfinished", 0, 20, finished=False)
    assert blindtest.report(conn)["go"] is go


@pytest.mark.parametrize("line, expected", [
    ("https://arxiv.org/abs/1706.03762v7", "1706.03762"), ("arxiv.org/pdf/1706.03762", "1706.03762"),
    ("arXiv:hep-th/9711200", "hep-th/9711200"), ("epigenetic memory", None), ("1984 and surveillance", None)])
def test_links_and_topics_are_told_apart(line, expected):
    import re
    m = blindtest.ARXIV_LINK.fullmatch(re.sub(r"^https?://(www\.)?|v\d+(\.pdf)?$|\.pdf$", "", line))
    assert (m[1] if m else None) == expected
