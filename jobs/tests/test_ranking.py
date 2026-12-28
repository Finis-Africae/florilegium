"""The ranking lives in supabase/migrations (0004, with parts replaced in 0007 to 0009). These tests call it there."""

from collections import Counter
from types import SimpleNamespace

import numpy as np
import psycopg
import pytest
from fake import TODAY, background, library, subject_vectors
from pgvector import HalfVector

CLASSICS_PER_BATCH = {1: 2, 2: 5, 3: 8, 4: 12, 5: 17}
SAMPLE = [HalfVector(v) for v in background()]


@pytest.fixture
def db_(conn):
    conn.execute("create temp table sample_ as select %s::halfvec[] as v", (SAMPLE,))
    return conn


def likes(code, n, start=0, weight=2.0):
    v = subject_vectors(code, 30, 5)
    return [(f"{code}-{k}", v[k], weight, 30 - k) for k in range(start, start + n)]


def interests(conn, signals, sample=None):
    keys, vectors, weights, ages = zip(*signals)
    return conn.execute(
        "select i.members, i.weight, i.total from unnest(ranking.build_interests(%s::text[], %s::halfvec[],"
        " %s::float8[], %s::float8[], coalesce(%s::halfvec[], (select v from sample_)))) i",
        (list(keys), [HalfVector(v) for v in vectors], list(map(float, weights)), list(map(float, ages)), sample)).fetchall()


def plain(found):
    return [(m, w, t.to_list()) for m, w, t in found]


def test_unliking_restores_the_previous_interests(db_):
    mine = likes("quant-ph", 4) + likes("q-bio.MN", 2)
    before = plain(interests(db_, mine))
    after = plain(interests(db_, mine + likes("quant-ph", 1, start=10) + likes("econ.TH", 1)))
    undone = plain(interests(db_, mine[::-1]))  # any order
    assert before != after and before == undone


def test_similar_papers_share_an_interest_and_distant_ones_do_not(db_):
    found = interests(db_, likes("quant-ph", 5) + likes("q-bio.MN", 5))
    assert all(len({m.rsplit("-", 1)[0] for m in members}) == 1 for members, *_ in found) and len(found) < 10


def test_never_more_than_twelve_interests(db_):
    unrelated = np.eye(384, dtype=np.float32)[:30]
    found = interests(db_, [(str(k), v, 1, 0) for k, v in enumerate(unrelated)], [HalfVector(v) for v in unrelated])
    assert len(found) == 12 and sum(len(m) for m, *_ in found) == 30


def test_old_signals_count_half_after_60_days(db_):
    assert interests(db_, [("a", background()[0], 2, 60)])[0][1] == pytest.approx(1)


@pytest.mark.parametrize("weights, minimum, expected", [([10, 1], 1, [15, 2]), ([1, 1], 0, [9, 8])])
def test_places_are_shared_exactly(conn, weights, minimum, expected):
    assert conn.execute("select ranking.share(17, %s::float8[], %s)", (weights, minimum)).fetchone()[0] == expected


def test_twelve_interests_always_get_a_place_each(conn):
    places = conn.execute("select ranking.share(17, %s::float8[], 1)", ([100.0] + [0.1] * 11,)).fetchone()[0]
    assert sum(places) == 17 and min(places) == 1


@pytest.fixture
def feed(db_):
    library(db_)
    return db_


def batch(conn, weights=(2, 2), slider=2, exclude=(), rejected=(), seed=""):
    """Twenty cards for someone interested in quantum physics and gene networks."""
    a, b = (HalfVector(subject_vectors(code, 1, 5)[0]) for code in ("quant-ph", "q-bio.MN"))
    rows = conn.execute(
        "select b.paper_id, b.layer, b.slot, b.interest, b.score, p.categories[1], e.vector from ranking.batch("
        " array[row(ranking.scale(%s, %s), %s, '{a}')::ranking.interest, row(ranking.scale(%s, %s), %s, '{b}')::ranking.interest],"
        " %s, %s::int[], %s::halfvec[], '{Physics}', %s, %s, (select v from sample_)) b"
        " join papers p on p.id = b.paper_id join embeddings e on e.paper_id = b.paper_id order by b.ord",
        (a, weights[0], weights[0], b, weights[1], weights[1], slider, list(exclude), list(rejected), TODAY, seed)).fetchall()
    return [SimpleNamespace(**dict(zip(("id", "layer", "slot", "interest", "score", "subject", "vector"), r))) for r in rows]


@pytest.mark.parametrize("slider", CLASSICS_PER_BATCH)
def test_two_distant_interests_are_both_in_every_batch(feed, slider):
    for weights in ((2, 2), (200, 1), (1, 200)):
        seen = []
        for n in range(3):
            cards = batch(feed, weights, slider, seen, seed=str(n))
            subjects = Counter(c.subject for c in cards if c.slot == "interest")
            assert subjects["quant-ph"] and subjects["q-bio.MN"], (weights, subjects)
            seen += [c.id for c in cards]
        assert len(set(seen)) == 60


@pytest.mark.parametrize("slider, classics", CLASSICS_PER_BATCH.items())
def test_slider_counts_every_classic_in_the_batch(feed, slider, classics):
    for seed in "abcdef":
        cards = batch(feed, slider=slider, seed=seed)
        assert len(cards) == 20 and sum(c.layer == "classic" for c in cards) == classics
        assert Counter(c.slot for c in cards) == {"interest": 17, "edge": 2, "field": 1}
        assert [n for n, c in enumerate(cards) if c.slot != "interest"] == [5, 10, 15]


def test_the_feed_never_ends(feed):
    everything = [r[0] for r in feed.execute("select id from papers order by id")]
    assert len({c.id for c in batch(feed, exclude=everything[:-60])}) == 20


def test_withdrawn_and_seen_papers_never_appear(feed):
    gone, seen = (c.id for c in batch(feed)[:2])
    feed.execute("update papers set withdrawn = true where id = %s", (gone,))
    assert not {gone, seen} & {c.id for c in batch(feed, exclude=[seen])}


def test_not_interested_pushes_similar_papers_down(feed):
    feed.execute("update sample_ set v = ranking.sample()")  # a crowded subject, so some papers are closer than others
    first = batch(feed)
    disliked = next(c for c in first if c.slot == "interest" and c.layer == "recent")
    again = batch(feed, rejected=[disliked.vector], exclude=[disliked.id])
    v = disliked.vector.to_numpy().astype(float)
    near = lambda cards: np.mean([c.vector.to_numpy().astype(float) @ v for c in cards if c.interest == disliked.interest and c.id != disliked.id])
    assert near(again) < near(first)


def test_rejecting_an_unrelated_paper_costs_almost_nothing(feed):
    """By rank, the nearest candidate would always lose the full 0.5."""
    scores = lambda rejected: dict(feed.execute(
        "select c.paper_id, c.score from unnest(ranking.candidates(%s, 1, 'recent', '{}', %s::halfvec[],"
        " (select v from sample_), %s, 200)) c where c.score is not null",
        (HalfVector(subject_vectors("quant-ph", 1, 5)[0]), rejected, TODAY)).fetchall())
    before = scores([])
    unrelated, related = (scores([HalfVector(subject_vectors(code, 1, 3)[0])]) for code in ("econ.TH", "quant-ph"))
    lost = lambda after: np.mean([before[k] - after[k] for k in before])
    assert lost(unrelated) < 0.02 and lost(related) > 0.2


def test_the_same_seed_gives_the_same_batch(feed):
    ids = lambda seed: [c.id for c in batch(feed, seed=seed)]
    assert ids("x") == ids("x") != ids("y")


def test_the_stored_sample_is_the_same_as_the_computed_one(feed):
    computed = feed.execute("select ranking.sample()::text").fetchone()[0]
    feed.execute("select ranking.refresh_sample()")
    assert feed.execute("select count(*) from ranking.sample_vectors").fetchone()[0] == 2000
    assert feed.execute("select ranking.sample()::text").fetchone()[0] == computed


def test_a_small_library_stores_no_sample(conn):
    conn.execute("select ranking.refresh_sample()")
    assert conn.execute("select count(*) from ranking.sample_vectors").fetchone()[0] == 0


def test_one_pass_gives_the_same_batch(feed):
    """ranking.search serves every interest together. ranking.candidates, one interest and layer at a time, is the reference."""
    subjects = ["quant-ph", "q-bio.MN", "math.CO"]
    directions = [HalfVector(subject_vectors(s, 1, 5)[0]) for s in subjects]
    near = [r[0] for r in feed.execute("select paper_id from embeddings order by vector <#> %s limit 380", (directions[0],))]
    rejected = [HalfVector(subject_vectors("quant-ph", 2, 6)[1])]
    for exclude, no in (([], []), (near, rejected)):   # with 380 near ones seen, the first guess is too strict
        one_pass = feed.execute(
            "select c.interest, c.layer, c.k, c.paper_id, c.score from unnest(ranking.search(%s, %s::int[], %s::halfvec[],"
            " (select v from sample_), %s)) c order by 1, 2, 3", (directions, exclude, no, TODAY)).fetchall()
        apart = [row for i, v in enumerate(directions, 1) for layer, cut in (("classic", 100), ("recent", 200)) for row in feed.execute(
            "select c.interest, c.layer, c.k, c.paper_id, c.score from unnest(ranking.candidates(%s, %s, %s, %s::int[],"
            " %s::halfvec[], (select v from sample_), %s, %s)) c order by 3", (v, i, layer, exclude, no, TODAY, cut)).fetchall()]
        assert len(one_pass) == 3 * 900 and one_pass == apart


def test_no_sample_means_the_stored_one(feed):
    """Passing the sample costs 35 ms a time on Supabase, so the feed passes null instead."""
    for n, v in enumerate(SAMPLE, 1):
        feed.execute("insert into ranking.sample_vectors values (%s, %s)", (n, v))
    v = HalfVector(subject_vectors("math.CO", 1, 5)[0])
    query = "select ranking.threshold(%s, {0}, 0.99), array_agg((c.paper_id, c.score)::text) from unnest(ranking.search(array[%s], '{{}}', array[%s], {0}, %s)) c"
    given, stored = (feed.execute(query.format(x), (v, v, v, TODAY)).fetchone() for x in ("(select v from sample_)", "null"))
    assert given == stored and len(given[1]) == 900


@pytest.mark.parametrize("layers", ["p.layer = 'recent'", "p.layer in ('recent', 'classic')"])
def test_the_search_never_reads_the_papers_table(feed, layers):
    """On the free plan that table does not fit in memory, and reading it took the page past its time limit."""
    feed.commit()
    with psycopg.connect(feed.info.dsn, password="postgres", autocommit=True) as c:
        c.execute("vacuum (analyze) papers")
    query = f"""explain select e.paper_id, p.published_at, p.influence, e.vector <#> %s from embeddings e join papers p
        on p.id = e.paper_id where {layers} and not p.withdrawn order by 4 limit 600"""
    plan = "\n".join(r[0] for r in feed.execute(query, (HalfVector(subject_vectors("quant-ph", 1, 5)[0]),)))
    assert "Index Only Scan using papers_layer" in plan, plan
