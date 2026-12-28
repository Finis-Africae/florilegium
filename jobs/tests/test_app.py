"""The app's public functions: joining, choosing, the feed, and what people may never do."""

from datetime import timedelta

import pytest
from fake import SUBJECTS, TODAY, background, library
from people import invite, new_user, refused, signed_in
from pgvector import HalfVector
from psycopg.types.json import Jsonb

from florilegium import classics, ingest


@pytest.fixture
def app(conn):
    library(conn)
    for n, v in enumerate(background(), 1):   # the sample, shaped like all of arXiv
        conn.execute("insert into ranking.sample_vectors values (%s, %s)", (-n, HalfVector(v)))
    invite(conn, "code")
    return conn


class Person:
    """One person using the app."""

    def __init__(self, conn, subjects=("quant-ph",), taps=3, name="Ana", level=2):
        self.conn, self.user = conn, new_user(conn)
        self.call("join_app('code', %s)", name)
        self.change(categories=list(subjects), classic_level=level, ready=True, add_papers=[
            r[0] for s in subjects for r in conn.execute(
                "select id from papers where categories[1] = %s and layer = 'classic' order by id limit %s", (s, taps))])

    def call(self, what, *args):
        with signed_in(self.conn, self.user) as q:
            return q(f"select {what}", *args)[0][0]

    def change(self, **changes):
        return self.call("change_profile(%s)", Jsonb(changes))

    def feed(self, loaded=()):
        return self.call("feed(%s)", list(loaded))

    def did(self, kind, *papers, on=True):
        self.call("record_actions(%s)", Jsonb([{"kind": kind, "paper": p, "on": on} for p in papers]))

    def interests(self):
        return [(m, round(w, 3)) for m, w in self.conn.execute(
            "select i.members, i.weight from (select array_agg(key order by key) k, array_agg(vector order by key) v,"
            " array_agg(weight order by key) w, array_agg(0::float8 order by key) a from app.signals(%s)) s,"
            " unnest(ranking.build_interests(k, v, w, a, ranking.sample())) i", (self.user,))]


def subjects(conn, cards):
    return [conn.execute("select categories[1] from papers where id = %s", (c["id"],)).fetchone()[0] for c in cards]


def test_joining_then_choosing_gives_a_feed(app):
    p = Person(app)
    me = p.call("my_profile()")
    assert me["name"] == "Ana" and me["ready"] and len(me["starts"]) == 3 and me["starts"][0]["label"].startswith("Title")
    cards = p.feed()
    assert len({c["id"] for c in cards}) == 20
    assert subjects(app, cards).count("quant-ph") >= 17
    assert sum(c["layer"] == "classic" for c in cards) == 5  # "lean new"
    assert not {c["id"] for c in cards} & {int(s["value"]) for s in me["starts"]}


def test_a_card_has_everything_the_app_draws(app):
    card = Person(app).feed()[0]
    assert set(card) == {"id", "arxiv_id", "version", "title", "authors", "author_count", "categories", "published",
                         "layer", "withdrawn", "blocks", "reason", "liked", "saved"}
    assert card["blocks"] == [{"type": "abstract", "text": "An abstract."}]


def test_reasons_are_true(app):
    p = Person(app, taps=1)
    p.did("like", p.feed()[0]["id"])
    cards = p.feed()
    kinds = [c["reason"]["type"] for c in cards]
    assert kinds.count("edge") == 2 and kinds.count("field") == 1 and set(kinds) <= {"edge", "field", "paper", "like"}
    for c in cards:
        if c["reason"]["type"] == "field":
            assert subjects(app, [c]) != ["quant-ph"]
        elif c["reason"]["type"] == "paper":
            assert c["reason"]["text"] == p.call("my_profile()")["starts"][0]["label"]


def test_the_slider_changes_the_next_batch(app):
    p = Person(app)
    for level, classic in ((1, 2), (3, 8), (5, 17)):
        p.change(classic_level=level)
        assert sum(c["layer"] == "classic" for c in p.feed()) == classic


def test_scrolling_on_never_repeats_a_paper(app):
    p, shown = Person(app), []
    for _ in range(4):
        cards = [c["id"] for c in p.feed()]
        p.did("seen", *cards[:12])
        more = [c["id"] for c in p.feed(loaded=cards[12:])]
        p.did("seen", *cards[12:], *more)
        shown += cards + more
    assert len(shown) == len(set(shown)) == 160


def test_two_distant_interests_are_both_in_every_batch(app):
    p = Person(app, ("quant-ph", "math.CO"))
    for _ in range(3):
        cards = p.feed()
        found = subjects(app, cards)
        assert found.count("quant-ph") >= 5 and found.count("math.CO") >= 5
        p.did("seen", *[c["id"] for c in cards])


def test_likes_change_the_next_batch_and_unliking_undoes_it(app):
    p = Person(app)
    before = p.interests()
    others = [r[0] for r in app.execute("select id from papers where categories[1] = 'econ.TH' and layer = 'recent' order by id limit 3")]
    p.did("like", *others)
    assert subjects(app, p.feed()).count("econ.TH") >= 4
    p.did("save", others[0])
    p.did("like", *others, on=False)
    p.did("save", others[0], on=False)
    assert p.interests() == before


def test_a_paper_counts_once_by_its_strongest_action(app):
    p = Person(app, taps=0)
    paper = p.feed()[0]["id"]
    for kind in ("expand", "open", "like", "save"):
        p.did(kind, paper)
    assert p.interests() == [([f"save:{paper}"], 3)]


def test_not_interested_acts_at_once(app):
    p = Person(app)
    paper = p.feed()[0]["id"]
    p.did("open", paper)
    p.did("like", paper)
    p.did("not_interested", paper)
    assert not any(str(paper) in " ".join(m) for m, _ in p.interests())   # no longer something they like
    assert paper not in [c["id"] for c in p.feed()]
    p.did("like", paper)   # changed their mind
    assert app.execute("select array_agg(kind) from reactions").fetchone()[0] == ["like"]


def test_an_already_known_classic_never_returns_but_still_teaches(app):
    p = Person(app, taps=0, level=5)
    paper = p.feed()[0]["id"]
    p.did("known", paper)
    assert p.interests() == [([f"known:{paper}"], 1)] and paper not in [c["id"] for c in p.feed()]


def test_sending_the_same_actions_twice_changes_nothing(app):
    p = Person(app)
    a, b = (c["id"] for c in p.feed()[:2])
    batch = Jsonb([{"kind": "seen", "paper": a}, {"kind": "like", "paper": a}, {"kind": "save", "paper": b},
                   {"kind": "save", "paper": b, "on": False}, {"kind": "made up later", "paper": a}, {"kind": "like", "paper": 10**8}])
    counts = "select (select count(*) from events), (select count(*) from reactions), (select count(*) from saves)"
    for _ in range(2):
        p.call("record_actions(%s)", batch)
        assert app.execute(counts).fetchone() == (1, 1, 0)
    assert "at most 200" in refused(app, p.user, "select record_actions(%s)", Jsonb([{}] * 201))
    assert "at most 200" in refused(app, p.user, "select record_actions(%s)", Jsonb({"kind": "seen"}))


@pytest.mark.parametrize("fields", [["math.CO"], []])
def test_choosing_almost_nothing_still_gives_a_feed(app, fields):
    p = Person(app, fields, taps=0)
    assert len(p.feed()) == 20


def test_the_feed_goes_on_when_everything_close_was_seen(app):
    p = Person(app)
    app.execute("insert into events select %s, id, 'seen' from papers where categories[1] = 'quant-ph'", (p.user,))
    assert len(p.feed()) == 20


def test_picks_vary_and_do_not_repeat(app):
    p = Person(app, SUBJECTS, taps=0)
    first = p.call("app_picks(0, '{}')")
    second = p.call("app_picks(1, %s)", [c["id"] for c in first])
    assert len(first) == len(second) == 12 and not {c["id"] for c in first} & {c["id"] for c in second}
    assert len(set(subjects(app, first))) == 5


def test_starting_points_can_be_removed_and_are_capped(app):
    p = Person(app, taps=2)
    add = "select app.add_start(%s, 'topic', %s, %s, (select vector from embeddings limit 1))"   # as the Edge Function does
    app.execute(add, (p.user, "epigenetic memory", "epigenetic memory"))
    me = p.change(remove_starts=[{"kind": "topic", "value": "epigenetic memory"}])
    assert [s["kind"] for s in me["starts"]] == ["paper", "paper"]
    for n in range(58):
        app.execute(add, (p.user, f"t{n}", f"t{n}"))
    app.commit()
    with pytest.raises(Exception, match="the most we can keep"):
        app.execute(add, (p.user, "one more", "one more"))
    app.rollback()


def test_liked_and_saved_papers_are_listed(app):
    p = Person(app)
    a, b, c = (x["id"] for x in p.feed()[:3])
    p.did("save", a)
    p.did("save", b)
    p.did("like", c)
    assert [x["id"] for x in p.call("my_papers('saved')")] == [b, a]
    liked = p.call("my_papers('liked')")
    assert [x["id"] for x in liked] == [c] and liked[0]["liked"] and not liked[0]["saved"]
    assert p.call("my_papers('saved', %s)", p.call("my_papers('saved')")[0]["at"])[0]["id"] == a


def finish_test(app, answers=None):
    """Someone who took the blind test; `answers` limits how many papers they rated."""
    user = new_user(app)
    with signed_in(app, user) as q:
        q("select join_test('code', 'Bo', '{math.CO}')")
        q("select build_test(%s, 4)", [r[0] for r in q("select id from test_picks(0, '{}')")][:3])
        for card, *_ in q("select card from test_cards()")[:answers]:
            q("select rate_card(%s, %s, %s)", card, card % 2 == 0, card == 5)
    return user


def test_finishing_the_blind_test_opens_a_calibrated_feed(app):
    user = finish_test(app)
    uses = app.execute("select uses_left from local.invites").fetchone()
    with signed_in(app, user) as q:
        assert q("select my_profile()")[0][0] == {"ratings_left": 0}
        me = q("select join_app()")[0][0]
        cards = q("select feed()")[0][0]
    assert me["name"] == "Bo" and me["ready"] and me["classic_level"] == 4 and len(me["starts"]) == 3
    rated = {r[0] for r in app.execute("select paper_id from local.ratings")}
    assert not rated & {c["id"] for c in cards}
    counts = dict(app.execute("select kind, count(*) from events group by 1").fetchall())
    assert counts["seen"] == len(rated) and 0 < counts["open"] < len(rated)
    assert app.execute("select count(*) from reactions where kind = 'known'").fetchone()[0] == 1
    assert app.execute("select uses_left from local.invites").fetchone() == uses   # the invite was already spent


@pytest.mark.parametrize("answers", [0, 7])
def test_an_unfinished_blind_test_comes_first(app, answers):
    """Seeing its papers in the feed would spoil the ratings."""
    user = finish_test(app, answers)
    with signed_in(app, user) as q:
        assert q("select my_profile()")[0][0]["ratings_left"] > 10
    assert "Finish rating" in refused(app, user, "select join_app('code', 'Bo')")


def test_joining_needs_a_working_invite(app):
    invite(app, "one use", uses=1)
    invite(app, "old", days=-1)
    for code in ("wrong", "", None, "old"):
        assert "not valid" in refused(app, new_user(app), "select join_app(%s, 'Cy')", code)
    assert "Enter a name" in refused(app, new_user(app), "select join_app('one use', '  ')")
    first = new_user(app)
    for _ in range(2):   # a second click changes nothing
        with signed_in(app, first) as q:
            q("select join_app('one use', 'Cy')")
    assert "not valid" in refused(app, new_user(app), "select join_app('one use', 'Di')")


FUNCTIONS = ["my_profile()", "join_app('code', 'x')", "app_picks()", "change_profile('{}')", "feed()", "record_actions('[]')",
             "my_papers('saved')", "paper('x')", "warm_up()"]


def test_signing_in_is_required(conn):
    for call in FUNCTIONS:
        assert "permission denied" in refused(conn, None, f"select {call}", role="anon")


def test_someone_without_an_invite_gets_nothing(conn):
    for call in FUNCTIONS[2:]:
        assert "invite link" in refused(conn, new_user(conn), f"select {call}"), call


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_the_tables_stay_closed(conn, role):
    attempts = [f"{verb} {table}{rest}" for table in ("profiles", "starts", "saves", "reactions", "events")
                for verb, rest in (("select * from", ""), ("delete from", " where true"), ("truncate", ""))]
    attempts += ["select app.me()", "select app.signals(null)", "select app.add_start(null, 'topic', 'x', 'x', null)",
                 "select ranking.varied('{}', '{}', 'x')", "update profiles set ready = true where true"]
    for attempt in attempts:
        assert "permission denied" in refused(conn, new_user(conn), attempt, role=role), attempt


def test_one_person_cannot_see_or_change_anothers_things(app):
    ana, bo = Person(app, name="Ana"), Person(app, name="Bo", subjects=("math.CO",))
    paper = ana.feed()[0]["id"]
    ana.did("save", paper)
    ana.did("like", paper)
    before = ana.call("my_profile()"), ana.call("my_papers('saved')")
    bo.did("save", paper, on=False)
    bo.did("like", paper, on=False)
    bo.change(remove_starts=before[0]["starts"], user_id=str(ana.user), name="Bo 2")
    assert bo.call("my_papers('saved')") == [] and bo.call("my_papers('liked')") == []
    card = bo.call("paper(%s)", before[1][0]["arxiv_id"])
    assert not card["saved"] and not card["liked"]
    assert (ana.call("my_profile()"), ana.call("my_papers('saved')")) == before


def test_leaving_removes_everything_about_a_person(app):
    p = Person(app)
    a, b = (c["id"] for c in p.feed()[:2])
    p.did("save", a)
    p.did("like", b)
    p.did("seen", a, b)
    app.execute("delete from auth.users where id = %s", (p.user,))
    for table in ("profiles", "starts", "saves", "reactions", "events"):
        assert app.execute(f"select count(*) from {table}").fetchone()[0] == 0


def test_used_papers_are_kept_when_the_rest_expire(app):
    p = Person(app)
    old = [r[0] for r in app.execute("select id from papers where layer = 'recent' order by published_at, id limit 4")]
    saved, liked, seen, disliked = old
    p.did("save", saved)
    p.did("like", liked)
    p.did("seen", seen)
    p.did("not_interested", disliked)
    ingest.expire(app, TODAY + timedelta(days=1))
    left = dict(app.execute("select id, layer from papers where layer <> 'classic'").fetchall())
    assert left == {saved: "kept", liked: "kept"}
    assert p.call("my_papers('saved')")[0]["id"] == saved and len(p.feed()) == 20


def test_used_classics_are_kept_when_the_list_changes(app):
    p = Person(app, level=5)
    paper = next(c for c in p.feed() if c["layer"] == "classic")
    p.did("save", paper["id"])
    app.commit()
    classics.save(app, [], {})
    assert app.execute("select id, layer from papers where layer <> 'recent'").fetchall() == [(paper["id"], "kept")]
    classics.save(app, [], {paper["arxiv_id"]: 0.9})   # back on the list three months later
    assert app.execute("select layer from papers where id = %s", (paper["id"],)).fetchone()[0] == "classic"


def test_every_category_is_explained(conn):
    rows = conn.execute("select code, friendly, plain, question from categories").fetchall()
    assert len(rows) == 155 and all(f and p and q.endswith("?") for _, f, p, q in rows)
    assert not [c for c, *text in rows if c in " ".join(text)]
    assert len({f for c, f, *_ in rows if conn.execute("select code = canonical from categories where code = %s", (c,)).fetchone()[0]}) == 149
