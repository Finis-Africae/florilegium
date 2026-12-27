from collections import Counter
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fake import TODAY, background, library, subject_vectors

from florilegium.ranking import (
    BATCH,
    CLASSICS_PER_BATCH,
    MAX_INTERESTS,
    Feed,
    Interest,
    Signal,
    build_interests,
    freshness,
    rejection,
    share,
)

NOW = datetime(2026, 12, 27, tzinfo=UTC)
BACKGROUND = background()


def likes(code, n, start=0, weight=2.0):
    v = subject_vectors(code, 30, 5)
    return [Signal(f"{code}-{k}", v[k], weight, NOW - timedelta(days=30 - k)) for k in range(start, start + n)]


def same(a, b):
    return [i.members for i in a] == [i.members for i in b] and all(
        np.array_equal(x.vector, y.vector) and x.weight == y.weight for x, y in zip(a, b))


def test_unliking_restores_the_previous_interests():
    before = build_interests(likes("quant-ph", 4) + likes("q-bio.MN", 2), BACKGROUND, NOW)
    extra = likes("quant-ph", 1, start=10) + likes("econ.TH", 1)
    after = build_interests(likes("quant-ph", 4) + likes("q-bio.MN", 2) + extra, BACKGROUND, NOW)
    undone = build_interests(likes("q-bio.MN", 2) + likes("quant-ph", 4), BACKGROUND, NOW)  # any order
    assert not same(before, after) and same(before, undone)


def test_similar_papers_share_an_interest_and_distant_ones_do_not():
    interests = build_interests(likes("quant-ph", 5) + likes("q-bio.MN", 5), BACKGROUND, NOW)
    subjects = [{m.rsplit("-", 1)[0] for m in i.members} for i in interests]
    assert all(len(s) == 1 for s in subjects) and len(interests) < 10


def test_never_more_than_twelve_interests():
    unrelated = np.eye(384, dtype=np.float32)[:30]
    signals = [Signal(str(k), v, 1, NOW) for k, v in enumerate(unrelated)]
    interests = build_interests(signals, unrelated, NOW)
    assert len(interests) == MAX_INTERESTS and sum(len(i.members) for i in interests) == 30


def test_old_signals_count_half_after_60_days():
    s = Signal("a", BACKGROUND[0], 2, NOW - timedelta(days=60))
    assert build_interests([s], BACKGROUND, NOW)[0].weight == pytest.approx(1)


def test_freshness_halves_every_14_days():
    assert freshness(TODAY - timedelta(days=14), TODAY) == pytest.approx(0.5)


def test_rejecting_an_unrelated_paper_costs_nothing():
    quantum = subject_vectors("quant-ph", 50, 3)
    assert rejection(quantum, subject_vectors("econ.TH", 1, 3), BACKGROUND).max() == 0
    assert rejection(quantum, quantum[:1], BACKGROUND)[0] == 1


def test_places_are_shared_exactly():
    assert share(17, [10, 1], minimum=1) == [15, 2]
    assert sum(share(17, [100] + [0.1] * 11, minimum=1)) == 17 and min(share(17, [100] + [0.1] * 11, minimum=1)) == 1


@pytest.fixture
def feed(conn):
    library(conn)
    return Feed(conn)


def batch(feed, interests, **kw):
    cards = feed.batch(interests, today=TODAY, **kw)
    info = dict(feed.conn.execute("select id, categories[1] from papers").fetchall())
    return cards, Counter(info[c.paper_id] for c in cards if c.slot == "interest")


def two(weight_a, weight_b):
    make = lambda code, w: Interest(subject_vectors(code, 1, 5)[0] * w, w, (code,))
    return [make("quant-ph", weight_a), make("q-bio.MN", weight_b)]


def test_two_distant_interests_are_both_in_every_batch(feed):
    for slider in CLASSICS_PER_BATCH:
        for weights in ((2, 2), (200, 1), (1, 200)):
            seen = []
            for n in range(3):
                cards, subjects = batch(feed, two(*weights), slider=slider, exclude=seen, seed=str(n))
                assert subjects["quant-ph"] and subjects["q-bio.MN"], (slider, weights, subjects)
                seen += [c.paper_id for c in cards]
            assert len(set(seen)) == 3 * BATCH


def test_slider_counts_every_classic_in_the_batch(feed):
    for slider, classics in CLASSICS_PER_BATCH.items():
        for seed in "abcdef":
            cards, _ = batch(feed, two(2, 2), slider=slider, seed=seed)
            assert len(cards) == BATCH and sum(c.layer == "classic" for c in cards) == classics
            assert Counter(c.slot for c in cards) == {"interest": 17, "edge": 2, "field": 1}


def test_the_feed_never_ends(feed):
    everything = [r[0] for r in feed.conn.execute("select id from papers order by id")]
    cards, _ = batch(feed, two(2, 2), exclude=everything[:-60])
    assert len(cards) == BATCH


def test_withdrawn_and_seen_papers_never_appear(feed):
    first, _ = batch(feed, two(2, 2))
    gone, seen = first[0].paper_id, first[1].paper_id
    feed.conn.execute("update papers set withdrawn = true where id = %s", (gone,))
    again, _ = batch(feed, two(2, 2), exclude=[seen])
    assert not {gone, seen} & {c.paper_id for c in again}


def test_not_interested_pushes_similar_papers_down(feed):
    first, _ = batch(feed, two(2, 2))
    disliked = next(c for c in first if c.slot == "interest" and c.layer == "recent")
    again, _ = batch(feed, two(2, 2), rejected=disliked.vector[None], exclude=[disliked.paper_id])
    near = lambda cards: np.mean([c.vector @ disliked.vector for c in cards if c.interest == disliked.interest and c.paper_id != disliked.paper_id])
    assert near(again) < near(first)
