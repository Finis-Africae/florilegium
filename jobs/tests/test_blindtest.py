"""Taking the test through the public functions, exactly as the page does, and what they must refuse."""

import hashlib
import json
from contextlib import contextmanager
from uuid import uuid4

import psycopg
import pytest
from fake import library
from florilegium import report


@pytest.fixture
def test(conn):
    library(conn)
    invite(conn, "code")
    return conn


def invite(conn, code, uses=20, days=1):
    conn.execute("insert into local.invites (code_hash, expires_at, uses_left) values (%s, now() + make_interval(days => %s), %s)",
                 (hashlib.sha256(code.encode()).digest(), days, uses))
    conn.commit()


@contextmanager
def signed_in(conn, user, role="authenticated"):
    """What Supabase's API does for each request: switch role and say who is calling."""
    with conn.transaction():
        conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": str(user)} if user else {}),))
        conn.execute(f"set local role {role}")
        yield lambda q, *a: conn.execute(q, a).fetchall()
        conn.execute("reset role")


def take_test(conn, name="Ana", categories=("quant-ph",), rate=0):
    user = uuid4()
    with signed_in(conn, user) as q:
        q("select join_test('code', %s, %s)", name, list(categories))
        ids = [r[0] for r in q("select id from test_picks(0, '{}')")]
        q("select build_test(%s, 2)", ids[:3])
        cards = q("select * from test_cards()")
        for c in cards[:rate]:
            q("select rate_card(%s, true, false)", c[0])
    return user, ids[:3], cards


def refused(conn, user, query, *args, role="authenticated"):
    with pytest.raises(psycopg.Error) as e, signed_in(conn, user, role) as q:
        q(query, *args)
    return str(e.value)


def test_two_lists_of_twenty_are_mixed_and_stored(test):
    _, tapped, cards = take_test(test)
    rows = test.execute("select paper_id, ours, newest from local.ratings order by position").fetchall()
    assert sum(bool(r[1]) for r in rows) == 20 and sum(r[2] for r in rows) == 20
    assert len({r[0] for r in rows}) == len(rows) == len(cards) and not {r[0] for r in rows} & set(tapped)
    first_half = [bool(r[1]) for r in rows[: len(rows) // 2]]
    assert 0 < sum(first_half) < len(first_half)  # shuffled, not one list after the other


def test_nothing_sent_to_the_page_reveals_the_list(test):
    user, *_ = take_test(test)
    with signed_in(test, user) as q:
        cards = [r[0] for r in q("select to_jsonb(c) from test_cards() c")]
        picks = [r[0] for r in q("select to_jsonb(p) from test_picks(1, '{}') p")]
    assert set(cards[0]) == {"card", "title", "abstract", "authors", "more_authors", "category", "would_open", "known"}
    assert set(picks[0]) == {"id", "title", "abstract"}
    assert not any(word in json.dumps(cards) for word in ("recent", "classic", "newest", "ours", "2026", "published"))


def test_ratings_are_saved_and_can_be_changed(test):
    user, *_ = take_test(test)
    with signed_in(test, user) as q:
        for answer in (True, False):
            q("select rate_card(3, %s, true)", answer)
    assert test.execute("select would_open, known from local.ratings where position = 3").fetchone() == (False, True)
    assert "No such card" in refused(test, user, "select rate_card(99, true, false)")


def test_coming_back_continues_with_the_same_cards(test):
    user, _, cards = take_test(test)
    with signed_in(test, user) as q:
        q("select join_test('code', 'Someone else', '{}')")
        assert q("select build_test('{}', 5)")[0][0] == len(cards)
        assert q("select * from test_cards()") == cards
        assert q("select test_status()")[0][0] == {"name": "Ana", "cards": len(cards)}
    assert test.execute("select uses_left from local.invites").fetchone()[0] == 19


@pytest.mark.parametrize("categories", [["math.CO"], [], ["not-a-category"]])
def test_tapping_nothing_still_gives_a_test(test, categories):
    user = uuid4()
    with signed_in(test, user) as q:
        q("select join_test('code', 'Bo', %s)", categories)
        assert q("select build_test()")[0][0] >= 20


def test_a_second_page_of_picks_shows_other_papers(test):
    user = uuid4()
    with signed_in(test, user) as q:
        q("select join_test('code', 'Bo', '{}')")
        first = [r[0] for r in q("select id from test_picks(0, '{}')")]
        second = [r[0] for r in q("select id from test_picks(1, %s)", first)]
    assert len(first) == len(second) == 12 and not set(first) & set(second)


def test_invites_are_needed_run_out_and_expire(test):
    invite(test, "one use", uses=1)
    invite(test, "old", days=-1)
    for code in ("wrong", "", None, "old"):
        assert "not valid" in refused(test, uuid4(), "select join_test(%s, 'Cy', '{}')", code)
    with signed_in(test, uuid4()) as q:
        q("select join_test('one use', 'Cy', '{}')")
    assert "not valid" in refused(test, uuid4(), "select join_test('one use', 'Di', '{}')")


def test_a_taken_name_does_not_use_up_the_invite(test):
    take_test(test)
    assert "already using that name" in refused(test, uuid4(), "select join_test('code', ' ANA ', '{}')")
    assert test.execute("select uses_left from local.invites").fetchone()[0] == 19


def test_one_person_cannot_touch_anothers_ratings(test):
    take_test(test, "Ana", rate=5)
    bo, _, _ = take_test(test, "Bo")
    with signed_in(test, bo) as q:
        q("select rate_card(0, false, true)")
        assert [c[6] for c in q("select * from test_cards()")].count(None) == len(q("select * from test_cards()")) - 1
    ana = test.execute("select count(*) from local.ratings r join local.testers t on t.id = r.tester_id"
                       " where t.name = 'Ana' and would_open").fetchone()[0]
    assert ana == 5


@pytest.mark.parametrize("role", ["anon", "authenticated"])
@pytest.mark.parametrize("attempt", [
    "select * from local.ratings", "select * from local.testers", "select * from local.invites", "delete from local.ratings",
    "select local.add_start(1, 'topic', 'x', null)", "select ranking.sample()", "select * from papers", "select * from embeddings", "select * from job_state", "truncate papers", "update categories set name = 'x' where true", "delete from papers", "update papers set title = 'x' where true",
    "insert into categories values ('x', 'x', 'x', 'x', 'x')", "delete from job_state where true", "create table public.mine (id int)"])
def test_the_public_key_opens_nothing_else(test, role, attempt):
    assert "permission denied" in refused(test, uuid4(), attempt, role=role)


def test_row_level_security_is_on_for_every_table(conn):
    """The second guard, in case a permission is ever granted by mistake."""
    assert conn.execute("select array_agg(relname) from pg_class where relnamespace = 'public'::regnamespace"
                        " and relkind = 'r' and not relrowsecurity").fetchone()[0] is None


def test_a_new_table_starts_closed(conn):
    with conn.transaction(force_rollback=True):
        conn.execute("create table public.made_later (id int)")
        assert not conn.execute("select has_table_privilege('anon', 'made_later', 'select, insert, update, delete')").fetchone()[0]


@pytest.mark.parametrize("call", ["test_status()", "test_picks(0, '{}')", "build_test('{}', 2)", "test_cards()",
                                  "join_test('code', 'x', '{}')", "rate_card(0, true, false)", "warm_up()"])
def test_signing_in_is_required(test, call):
    assert "permission denied" in refused(test, None, f"select {call}", role="anon")


def test_someone_who_has_not_joined_gets_nothing(test):
    take_test(test)
    for call in ("test_picks(0, '{}')", "build_test('{}', 2)", "test_cards()", "rate_card(0, true, false)", "warm_up()"):
        assert "invite link" in refused(test, uuid4(), f"select {call}")


def test_topics_join_the_starting_points_and_are_capped(test):
    user = uuid4()
    with signed_in(test, user) as q:
        q("select join_test('code', 'Bo', '{}')")
    who = test.execute("select id from local.testers").fetchone()[0]
    for n in range(70):  # what the Edge Function does, with the owner's connection
        test.execute("select local.add_start(%s, 'topic', %s, (select vector from embeddings limit 1))", (who, f"t{n}"))
    assert test.execute("select count(*) from local.starts").fetchone()[0] == 60


def fill(conn, name, ours, newest, finished=True):
    tid = conn.execute("insert into local.testers (name, categories, slider) values (%s, '{}', 2) returning id", (name,)).fetchone()[0]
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
    assert report.results(conn)["go"] is go


def test_which_database_is_used(tmp_path, monkeypatch):
    from florilegium import db
    monkeypatch.setattr(db, "ENV_FILE", tmp_path / ".env")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.url() == db.LOCAL_URL and db.where() == "this computer"
    (tmp_path / ".env").write_text("# note\nDATABASE_URL = 'postgresql://u:p@x.pooler.supabase.com:5432/postgres'\n")
    assert db.url() == "postgresql://u:p@x.pooler.supabase.com:5432/postgres" and db.is_hosted()
