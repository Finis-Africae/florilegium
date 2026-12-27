"""The blind test (DESIGN.md section 7.5): 20 from our ranking, 20 newest-first, shuffled."""

import random
import re
import secrets
from datetime import UTC, date, datetime

import numpy as np
from pgvector import HalfVector

from . import embed
from .categories import NAME, canonical, group_of, with_aliases
from .ranking import BATCH, WEIGHTS, Feed, Signal, build_interests

PICKS = 12
LEAD = 4  # "clearly more": at least this many extra "would open" marks out of 20
MINIMUM = 8
ARXIV_LINK = re.compile(r"(?:arxiv\.org/(?:abs|pdf|html)/|arxiv:)?((?:\d{4}\.\d{4,5})|(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}))", re.IGNORECASE)


def create_tester(conn, name: str, categories: list[str]) -> str:
    """Returns the tester's private token. The same name continues where it left off."""
    name = " ".join(name.split())[:40]
    if not name:
        raise ValueError("Enter a name.")
    row = conn.execute("select token from local.testers where lower(name) = lower(%s)", (name,)).fetchone()
    if row:
        return row[0]
    token = secrets.token_urlsafe(12)
    known = [c for c in dict.fromkeys(categories) if c in NAME]
    conn.execute("insert into local.testers (token, name, categories) values (%s, %s, %s)",
                 (token, name, known))
    return token


def tester(conn, token: str) -> dict | None:
    row = conn.execute("select id, name, categories, slider from local.testers where token = %s",
                       (token,)).fetchone()
    return dict(zip(("id", "name", "categories", "slider"), row)) if row else None


def varied_papers(conn, categories: list[str], exclude: list[int], seed: str, count: int = PICKS) -> list[int]:
    """Papers as different from each other as possible, two thirds of them classics if we have any."""
    codes = with_aliases(categories)
    out: list[int] = []
    for layer, n in (("classic", count * 2 // 3), ("recent", count)):
        rows = conn.execute(
            "select p.id, e.vector from papers p join embeddings e on e.paper_id = p.id"
            " where p.layer = %s and not p.withdrawn and (%s or p.categories[1] = any(%s))"
            " and p.id <> all(%s) order by md5(p.arxiv_id || %s) limit 400",
            (layer, not codes, codes, exclude, seed), binary=True).fetchall()
        if not rows:
            continue
        v = np.stack([r[1].to_numpy() for r in rows]).astype(np.float32)
        picked, closest = [0], v @ v[0]
        while len(picked) < min(n - (len(out) if layer == "recent" else 0), len(rows)):
            k = int(np.argmin(closest))
            picked.append(k)
            closest = np.maximum(closest, v @ v[k])
        out += [rows[k][0] for k in picked]
    random.Random(seed).shuffle(out)
    return out[:count]


def newest(conn, categories: list[str], exclude: list[int], count: int = BATCH) -> list[int]:
    """The plain list to beat: newest first in the chosen categories. arXiv IDs count upward."""
    codes = with_aliases(categories)
    return [r[0] for r in conn.execute(
        "select id from papers where layer = 'recent' and not withdrawn"
        " and (%s or categories && %s::text[]) and id <> all(%s)"
        " order by published_at desc, arxiv_id desc limit %s",
        (not codes, codes, exclude, count))]


def _add_start(conn, tester_id: int, kind: str, value: str, vector: np.ndarray) -> None:
    conn.execute("insert into local.starts values (%s, %s, %s, %s) on conflict do nothing",
                 (tester_id, kind, value, HalfVector(vector)))


def add_starts(conn, who: dict, paper_ids: list[int], text: str, arxiv=lambda _: []) -> list[str]:
    """Tapped papers, plus one topic or arXiv link per line. Returns links we could not find.

    `arxiv(id)` looks up a paper we do not store and returns a list with it, or an empty one.
    """
    for pid, vector in conn.execute(
            "select paper_id, vector from embeddings where paper_id = any(%s)", (paper_ids,)).fetchall():
        _add_start(conn, who["id"], "paper", str(pid), vector.to_numpy())
    not_found = []
    for line in filter(None, (" ".join(x.split()) for x in text.splitlines()[:12])):
        m = ARXIV_LINK.fullmatch(re.sub(r"^https?://(www\.)?|v\d+(\.pdf)?$|\.pdf$", "", line))
        if not m:
            _add_start(conn, who["id"], "topic", line[:300], embed.encode([line[:300]])[0])
            continue
        row = conn.execute("select p.id, e.vector from papers p join embeddings e on e.paper_id = p.id"
                           " where p.arxiv_id = %s", (m[1],)).fetchone()
        if row:
            _add_start(conn, who["id"], "paper", str(row[0]), row[1].to_numpy())
            continue
        found = arxiv(m[1])
        if found:
            vector = embed.encode([embed.text_for(found[0].title, found[0].abstract)])[0]
            _add_start(conn, who["id"], "link", m[1], vector)
        else:
            not_found.append(line)
    return not_found


def interests_for(conn, who: dict, feed: Feed, now: datetime):
    starts = conn.execute("select kind || ':' || value, vector from local.starts where tester_id = %s"
                          " order by 1", (who["id"],)).fetchall()
    signals = [Signal(k, v.to_numpy().astype(np.float32), WEIGHTS["start"], now) for k, v in starts]
    if not signals:  # tapped nothing: the middle of each chosen category is the best we have
        for code in who["categories"] or ["physics.pop-ph", "math.HO", "q-bio.NC", "cs.CY"]:
            row = conn.execute(
                "select avg(vector)::halfvec(384) from (select e.vector from papers p"
                " join embeddings e on e.paper_id = p.id where p.categories[1] = any(%s)"
                " order by md5(p.arxiv_id) limit 500) x", (with_aliases([code]),)).fetchone()
            if row[0] is not None:
                v = row[0].to_numpy().astype(np.float32)
                signals.append(Signal(f"category:{code}", v / np.linalg.norm(v), 1, now))
    return build_interests(signals, feed.background, now)


def make_test(conn, who: dict, slider: int, today: date | None = None) -> int:
    """Store the shuffled cards and return how many there are. A paper in both lists shows once."""
    existing = conn.execute("select count(*) from local.ratings where tester_id = %s", (who["id"],)).fetchone()[0]
    if existing:
        return existing
    today = today or datetime.now(UTC).date()
    now = datetime.now(UTC)
    feed = Feed(conn)
    start_ids = [int(r[0]) for r in conn.execute(
        "select value from local.starts where tester_id = %s and kind = 'paper'", (who["id"],))]
    groups = {group_of(c) for c in who["categories"]} | {
        group_of(r[0]) for r in conn.execute("select categories[1] from papers where id = any(%s)", (start_ids,))}
    seed = f"{who['name']}:{who['id']}"
    ours = {c.paper_id: c.slot for c in feed.batch(
        interests_for(conn, who, feed, now), slider=slider, exclude=start_ids,
        groups=groups - {None}, today=today, seed=seed)}
    plain = set(newest(conn, who["categories"], start_ids))
    cards = sorted(set(ours) | plain)
    random.Random(seed).shuffle(cards)
    info = {r[0]: r[1:] for r in conn.execute("select id, arxiv_id, layer from papers where id = any(%s)", (cards,))}
    with conn.transaction(), conn.cursor() as cur:  # all the cards or none
        cur.executemany(
            "insert into local.ratings (tester_id, position, paper_id, arxiv_id, layer, ours, newest)"
            " values (%s, %s, %s, %s, %s, %s, %s)",
            [(who["id"], n, pid, *info[pid], ours.get(pid), pid in plain) for n, pid in enumerate(cards)])
        cur.execute("update local.testers set slider = %s where id = %s", (slider, who["id"]))
    return len(cards)


def cards(conn, who: dict) -> list[dict]:
    """What the page may show. No date, arXiv ID, reason, or list name: each would give it away."""
    rows = conn.execute(
        "select r.position, p.title, p.abstract, p.authors, p.author_count, p.categories[1],"
        " r.would_open, r.known from local.ratings r join papers p on p.id = r.paper_id"
        " where r.tester_id = %s order by r.position", (who["id"],)).fetchall()
    return [{"position": r[0], "title": r[1], "abstract": r[2], "authors": r[3][:3],
             "more_authors": max(0, r[4] - 3), "category": NAME.get(canonical(r[5]), r[5]),
             "would_open": r[6], "known": r[7]} for r in rows]


def rate(conn, token: str, position: int, would_open: bool, known: bool) -> bool:
    """One statement, so one trip to a database that may be far away."""
    return conn.execute(
        "update local.ratings r set would_open = %s, known = %s, rated_at = now() from local.testers t"
        " where t.id = r.tester_id and t.token = %s and r.position = %s",
        (would_open, known, token, position)).rowcount == 1


def report(conn) -> dict:
    """Per tester and overall. Only finished testers count toward the decision."""
    people = []
    for tid, name, slider in conn.execute("select id, name, slider from local.testers order by id").fetchall():
        rows = conn.execute("select layer, ours, newest, would_open, known from local.ratings"
                            " where tester_id = %s", (tid,)).fetchall()
        if not rows:
            continue

        def tally(keep, rows=rows) -> tuple[int, int]:
            chosen = [r for r in rows if keep(r)]
            return sum(bool(r[3]) for r in chosen), len(chosen)

        ours, plain = tally(lambda r: r[1]), tally(lambda r: r[2])
        person = {
            "name": name, "slider": slider, "cards": len(rows),
            "rated": sum(r[3] is not None for r in rows), "known": sum(r[4] for r in rows),
            "ours": ours, "newest": plain,
            "ours_new_only": tally(lambda r: r[1] and r[0] == "recent"),
            "ours_classics": tally(lambda r: r[1] and r[0] == "classic"),
            "ours_different": tally(lambda r: r[1] in ("edge", "field")),
            "in_both": tally(lambda r: r[1] and r[2])[1],
        }
        person["finished"] = person["rated"] == person["cards"]
        person["clear_win"] = ours[0] - plain[0] >= LEAD
        person["enough"] = ours[0] >= MINIMUM
        people.append(person)
    done = [p for p in people if p["finished"]]
    wins = sum(p["clear_win"] for p in done)
    return {"people": people, "finished": len(done), "clear_wins": wins,
            "go": (wins * 2 > len(done) and all(p["enough"] for p in done)) if done else None}
