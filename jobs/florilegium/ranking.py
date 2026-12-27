"""The recommendation system (DESIGN.md section 7, with the fixes listed in PROGRESS.md).

Pure functions first, then `Feed`, which reads candidates from the database.
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np
from pgvector import HalfVector

BATCH = 20
DIFFERENT = 3  # of the 20: two near the edge of the interests, one from another field
CLASSICS_PER_BATCH = {1: 2, 2: 5, 3: 8, 4: 12, 5: 17}  # slider position -> classics, all included
MAX_INTERESTS = 12
HALF_LIFE_DAYS = 60
FRESH_HALF_LIFE_DAYS = 14
CANDIDATES = {"recent": 200, "classic": 100}  # per interest; closeness is a rank inside this list
EDGE = 3  # the edge of an interest is what follows its candidates, up to this many times as far
JOIN_PERCENTILE = 99.0
REJECT_FLOOR = 95.0  # nearer to a rejected paper than 95% of papers starts to cost
BACKGROUND = 2000

WEIGHTS = {
    "save": 3, "repost": 3, "review": 3,
    "like": 2, "download": 2, "share": 2, "start": 2,
    "open": 1, "known": 1,
    "expand": 0.5,
}  # "not interested" is not here: it feeds the rejection penalty only


@dataclass(frozen=True)
class Signal:
    key: str  # paper ID or topic text; also breaks ties so the order is always the same
    vector: np.ndarray
    weight: float
    at: datetime


@dataclass
class Interest:
    total: np.ndarray  # weighted sum of its papers
    weight: float
    members: tuple[str, ...]

    @property
    def vector(self) -> np.ndarray:
        return self.total / np.linalg.norm(self.total)


@dataclass
class Card:
    paper_id: int
    layer: str
    slot: str  # "interest", "edge", or "field"
    interest: int | None
    score: float
    reason: str
    vector: np.ndarray = field(repr=False)


def threshold(vector: np.ndarray, background: np.ndarray, percentile: float) -> float:
    """The similarity that beats `percentile` percent of a fixed random sample of papers.

    gte-small puts almost every pair between 0.7 and 0.9, so a fixed cutoff would mean something
    different for each subject. This one adapts to how crowded the neighborhood is.
    """
    return float(np.percentile(background @ vector, percentile))


def build_interests(signals: Sequence[Signal], background: np.ndarray, now: datetime) -> list[Interest]:
    """Recalculated from scratch every time, so removing a like removes all of its effect."""
    interests: list[Interest] = []
    for s in sorted(signals, key=lambda s: (s.at, s.key)):
        weight = s.weight * 0.5 ** (max(0.0, (now - s.at).total_seconds()) / 86400 / HALF_LIFE_DAYS)
        if weight <= 0:
            continue
        if interests:
            near = max(interests, key=lambda i: float(i.vector @ s.vector))
            if near.vector @ s.vector >= threshold(near.vector, background, JOIN_PERCENTILE):
                near.total = near.total + weight * s.vector
                near.weight += weight
                near.members += (s.key,)
                continue
        interests.append(Interest(weight * s.vector, weight, (s.key,)))
        if len(interests) > MAX_INTERESTS:
            _merge_closest(interests)
    return interests


def _merge_closest(interests: list[Interest]) -> None:
    v = np.stack([i.vector for i in interests])
    sims = v @ v.T
    np.fill_diagonal(sims, -np.inf)
    a, b = sorted(divmod(int(sims.argmax()), len(interests)))
    gone = interests.pop(b)
    interests[a].total = interests[a].total + gone.total
    interests[a].weight += gone.weight
    interests[a].members += gone.members


def share(total: int, weights: Sequence[float], minimum: int = 0) -> list[int]:
    """Whole places in proportion to weights (largest remainder), at least `minimum` each."""
    if not weights:
        return []
    exact = np.array(weights, float) / sum(weights) * total
    places = np.maximum(np.floor(exact).astype(int), minimum)
    while places.sum() < total:
        places[int(np.argmax(exact - places))] += 1
    while places.sum() > total:  # only when minimums pushed the total over
        over = np.where(places > minimum, places - exact, -np.inf)
        places[int(np.argmax(over))] -= 1
    return places.tolist()


def rejection(vectors: np.ndarray, rejected: np.ndarray, background: np.ndarray) -> np.ndarray:
    """0 to 1 per paper: how close it is to a rejected paper, compared with papers in general.

    Ranking within the candidates instead would always give the nearest one a full penalty, even
    when nothing in the list resembles the rejected paper.
    """
    worst = np.zeros(len(vectors))
    for r in rejected:
        sample = np.sort(background @ r)
        percentile = np.searchsorted(sample, vectors @ r) / len(sample) * 100
        worst = np.maximum(worst, (percentile - REJECT_FLOOR) / (100 - REJECT_FLOOR))
    return np.clip(worst, 0, 1)


def freshness(published: date, today: date) -> float:
    return 0.5 ** (max(0, (today - published).days) / FRESH_HALF_LIFE_DAYS)


@dataclass
class Pool:
    """One interest's candidates from one layer, nearest first, with the edge band after them."""

    ids: list[int]
    vectors: np.ndarray
    bonus: np.ndarray  # freshness or influence, already multiplied by its weight
    cut: int  # candidates before this, edge after

    def scores(self, rejected: np.ndarray, background: np.ndarray) -> np.ndarray:
        n = min(self.cut, len(self.ids))
        closeness = 1 - np.arange(n) / max(1, n - 1)
        return closeness + self.bonus[:n] - 0.5 * rejection(self.vectors[:n], rejected, background)


class Feed:
    def __init__(self, conn):
        self.conn = conn
        # The same sample every time: ordered by a hash of the ID, not by chance.
        rows = conn.execute(
            "select e.vector from (select paper_id from embeddings order by md5(paper_id::text) limit %s) s"
            " join embeddings e using (paper_id) order by paper_id", (BACKGROUND,), binary=True).fetchall()
        self.background = np.stack([r[0].to_numpy() for r in rows]).astype(np.float32)

    def pool(self, vector: np.ndarray, layer: str, exclude: list[int], today: date, widen: int = 1) -> Pool:
        cut = CANDIDATES[layer] * widen
        rows = self.conn.execute(
            "with near as materialized (select e.paper_id, e.vector, e.vector <#> %(v)s as distance"
            "  from embeddings e join papers p on p.id = e.paper_id"
            "  where p.layer = %(layer)s and not p.withdrawn and p.id <> all(%(exclude)s)"
            "  order by e.vector <#> %(v)s limit %(limit)s)"
            " select n.paper_id, n.vector, p.published_at, p.influence"
            " from near n join papers p on p.id = n.paper_id order by n.distance, n.paper_id",
            {"v": HalfVector(vector), "layer": layer, "exclude": exclude, "limit": cut * EDGE},
            binary=True,  # a fifth of the size of text
        ).fetchall()
        if layer == "recent":
            bonus = [0.3 * freshness(r[2], today) for r in rows]
        else:
            bonus = [0.2 * (r[3] or 0) for r in rows]
        vectors = np.stack([r[1].to_numpy() for r in rows]) if rows else np.empty((0, 384))
        return Pool([r[0] for r in rows], vectors.astype(np.float32), np.array(bonus), cut)

    def another_field(self, groups: set[str], layer: str, exclude: list[int], rng: random.Random):
        """A paper from a subject group the person has not touched. Classics: only well-known ones."""
        from .categories import GROUP_OF, codes_in

        others = sorted(set(GROUP_OF.values()) - groups) or sorted(set(GROUP_OF.values()))
        rng.shuffle(others)
        for group in others:
            rows = self.conn.execute(
                "select p.id, e.vector from papers p join embeddings e on e.paper_id = p.id"
                " where p.layer = %s and not p.withdrawn and p.categories[1] = any(%s)"
                " and coalesce(p.influence, 1) >= 0.7 and p.id <> all(%s)"
                " order by md5(p.arxiv_id || %s) limit 1",
                (layer, codes_in(group), exclude, str(rng.random())),
            ).fetchall()
            if rows:
                return rows[0][0], rows[0][1].to_numpy()
        return None

    def batch(self, interests: list[Interest], *, slider: int = 2, exclude: Sequence[int] = (),
              rejected: np.ndarray | None = None, groups: set[str] = frozenset(),
              today: date, seed: str = "") -> list[Card]:
        """The next 20 cards. `exclude` holds seen, known, and already loaded papers."""
        if not interests:
            raise ValueError("a person needs at least one interest")
        rng = random.Random(seed)
        rejected = np.empty((0, 384)) if rejected is None else rejected
        exclude = list(exclude)
        chosen: list[Card] = []
        pools: dict[tuple[int, str, int], Pool] = {}

        def pool(i: int, layer: str, widen: int = 1) -> Pool:
            key = (i, layer, widen)
            if key not in pools:
                pools[key] = self.pool(interests[i].vector, layer, exclude, today, widen)
            return pools[key]

        def fresh(paper_id: int, vector: np.ndarray, check: bool = True) -> bool:
            if any(c.paper_id == paper_id for c in chosen):
                return False
            return not check or all(float(vector @ c.vector) < NEAR_DUPLICATE for c in chosen)

        def take(i: int, layer: str, count: int, widen: int = 1) -> int:
            p = pool(i, layer, widen)
            scores = p.scores(rejected, self.background)
            for k in np.argsort(-scores, kind="stable"):
                if count == 0:
                    break
                if fresh(p.ids[k], p.vectors[k]):
                    why = "similar" if layer == "recent" else "classic"
                    chosen.append(Card(p.ids[k], layer, "interest", i, float(scores[k]), why, p.vectors[k]))
                    count -= 1
            return count

        # Which of the three "different" places are classics. The slider's count includes them.
        classics = CLASSICS_PER_BATCH[slider]
        field_layer = "classic" if rng.random() < 0.75 else "recent"
        edge_layer = "classic" if classics > BATCH / 2 else "recent"
        main = BATCH - DIFFERENT
        main_classics = classics - (field_layer == "classic") - 2 * (edge_layer == "classic")

        places = share(main, [i.weight**0.5 for i in interests], minimum=1)
        classic_places = share(main_classics, places)
        missing = 0
        for i, (n, c) in enumerate(zip(places, classic_places)):
            short = take(i, "classic", c)
            short = take(i, "recent", n - c + short)  # no classics near this interest: use new ones
            missing += take(i, "classic", short)

        for _ in range(DIFFERENT - 1):
            i = rng.choices(range(len(interests)), [x.weight**0.5 for x in interests])[0]
            for layer in (edge_layer, "recent", "classic"):
                p = pool(i, layer)
                band = [k for k in range(p.cut, len(p.ids)) if fresh(p.ids[k], p.vectors[k])]
                if band:
                    k = rng.choice(band)
                    chosen.append(Card(p.ids[k], layer, "edge", i, 0.0, "different", p.vectors[k]))
                    break
            else:
                missing += 1

        taken = exclude + [c.paper_id for c in chosen]
        found = self.another_field(set(groups), field_layer, taken, rng) or self.another_field(
            set(groups), "recent", taken, rng)
        if found:
            layer = self.conn.execute("select layer from papers where id = %s", (found[0],)).fetchone()[0]
            chosen.append(Card(found[0], layer, "field", None, 0.0, "different", found[1]))
        else:
            missing += 1

        widen = 2
        while missing and widen <= 64:  # the feed never ends: look further out until it is full
            for i in range(len(interests)):
                for layer in ("classic", "recent"):
                    missing = take(i, layer, missing, widen) if missing else 0
            widen *= 2
        return arrange(chosen)


NEAR_DUPLICATE = 0.95  # closer than 99% of papers are to their own nearest neighbor


def arrange(cards: list[Card]) -> list[Card]:
    """Alternate between interests, best first, with the "different" cards spread through."""
    queues: dict[int, list[Card]] = {}
    for c in sorted((c for c in cards if c.slot == "interest"), key=lambda c: -c.score):
        queues.setdefault(c.interest, []).append(c)
    out: list[Card] = []
    while any(queues.values()):
        out += [q.pop(0) for q in queues.values() if q]
    different = [c for c in cards if c.slot != "interest"]
    for n, c in enumerate(different, 1):
        out.insert(min(len(out), n * BATCH // (len(different) + 1)), c)
    return out
