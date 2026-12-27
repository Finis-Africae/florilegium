import http.client
import threading
import time
from datetime import timedelta
from itertools import pairwise

import pytest
from fake import TODAY, fake_embed, oai, record

from florilegium import ingest
from florilegium.arxiv import Client, Gate, parse_oai

NEW, OLD = TODAY - timedelta(days=5), TODAY - timedelta(days=900)


def run(conn, dsn, pages, today=TODAY):
    """Run the daily job against a fake arXiv. Returns the result and the URLs it asked for."""
    urls = []

    def fetch(url, data):
        urls.append(url)
        page = pages[len(urls) - 1]
        if isinstance(page, Exception):
            raise page
        return page

    client = Client(Gate(dsn, interval=0), fetch)
    return ingest.run_daily(conn, client, fake_embed, today, log=lambda _: None), urls


def snapshot(conn):
    """Every row with its physical position: an unnecessary rewrite would move it."""
    return [conn.execute(f"select ctid::text, t.* from {t} t order by 1").fetchall() for t in ("papers", "embeddings")]


def test_running_twice_changes_nothing(conn, dsn):
    pages = [oai([record("2612.00001", NEW), record("2612.00002", NEW)], "next"), oai([record("2612.00003", NEW)])]
    first, urls = run(conn, dsn, pages)
    before = snapshot(conn)
    second, _ = run(conn, dsn, pages)
    assert (first.added, first.embedded) == (3, 3) and "resumptionToken=next" in urls[1]
    assert (second.added, second.updated, second.expired, second.embedded) == (0, 0, 0, 0)
    assert snapshot(conn) == before


def test_old_paper_with_a_small_edit_is_skipped(conn, dsn):
    result, _ = run(conn, dsn, [oai([record("1307.2207", OLD, versions=2)])])
    assert result.seen == 1 and result.added == 0


def test_only_changed_text_is_embedded_again(conn, dsn):
    run(conn, dsn, [oai([record("2612.00001", NEW), record("2612.00002", NEW)])])
    result, _ = run(conn, dsn, [oai([record("2612.00001", NEW, versions=2), record("2612.00002", NEW, versions=2, abstract="New.")])])
    assert (result.updated, result.embedded) == (2, 1)
    assert conn.execute("select array_agg(version) from papers").fetchone()[0] == [2, 2]


def test_withdrawn_is_flagged_by_missing_files_not_by_the_word(conn, dsn):
    run(conn, dsn, [oai([record("2612.00001", NEW), record("2612.00002", NEW)])])
    run(conn, dsn, [oai([record("2612.00001", NEW, versions=2, withdrawn=True),
                         record("2612.00002", NEW, versions=2, abstract="One claim is withdrawn.")])])
    assert conn.execute("select withdrawn from papers order by arxiv_id").fetchall() == [(True,), (False,)]


def test_papers_leave_after_60_days_but_classics_stay(conn, dsn):
    run(conn, dsn, [oai([record("2612.00001", NEW), record("2612.00002", NEW)])])
    conn.execute("update papers set layer = 'classic' where arxiv_id = '2612.00002'")
    result, _ = run(conn, dsn, [oai([])], today=NEW + timedelta(days=61))
    assert result.expired == 1
    assert conn.execute("select arxiv_id from papers").fetchall() == [("2612.00002",)]


def test_position_advances_only_after_complete_success(conn, dsn):
    run(conn, dsn, [oai([])], today=TODAY - timedelta(days=3))
    with pytest.raises(ValueError):
        run(conn, dsn, [oai([record("2612.00001", NEW)], "next"), ValueError("connection lost")])
    conn.rollback()
    assert ingest.get_state(conn, "daily")["last_success"] == str(TODAY - timedelta(days=3))
    result, urls = run(conn, dsn, [oai([record("2612.00001", NEW), record("2612.00002", NEW)])])
    assert f"from={TODAY - timedelta(days=4)}" in urls[0]  # one day of overlap
    assert result.added == 1


def test_three_quiet_days_raise_an_alert(conn, dsn):
    run(conn, dsn, [oai([record("2612.00001", NEW)])])
    assert not run(conn, dsn, [oai([])], today=TODAY + timedelta(days=2))[0].alerts
    assert "No new papers" in run(conn, dsn, [oai([])], today=TODAY + timedelta(days=3))[0].alerts[0]


def test_too_much_data_shortens_the_window(conn, dsn, monkeypatch):
    monkeypatch.setattr(ingest.db, "total_bytes", lambda _: 401e6)
    result, _ = run(conn, dsn, [oai([record("2612.00001", TODAY - timedelta(days=57))])])
    assert result.window == 55 and result.expired == 1 and "401 MB" in result.alerts[0]


def test_requests_from_two_machines_never_overlap(conn, dsn):
    spans = []

    def slow():
        start = time.monotonic()
        time.sleep(0.05)
        spans.append((start, time.monotonic()))
        return b""

    def machine():
        gate = Gate(dsn, interval=0.2)
        for _ in range(3):
            gate.run(slow)

    threads = [threading.Thread(target=machine) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    spans.sort()
    assert len(spans) == 6
    assert all(b[0] >= a[1] and b[0] - a[0] >= 0.195 for a, b in pairwise(spans))


def test_a_download_cut_off_midway_is_tried_again(conn, dsn, monkeypatch):
    monkeypatch.setattr("florilegium.arxiv.time.sleep", lambda _: None)
    result, urls = run(conn, dsn, [http.client.IncompleteRead(b"<OAI"), oai([record("2612.00001", NEW)])])
    assert result.added == 1 and urls[0] == urls[1]


def test_authors_and_license_are_read():
    paper = parse_oai(oai([record("2612.00001", NEW)]))[0][0]
    assert paper.authors == ["A. One", "B. Two", "C. Three"] and paper.license == "by/4.0"
