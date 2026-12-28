"""The daily job (DESIGN.md section 6.1). Safe to run twice: the second run changes nothing."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from psycopg.types.json import Jsonb

from . import db
from .arxiv import Client, Paper

WINDOW_DAYS = 60
MIN_WINDOW_DAYS = 30
SIZE_LIMIT_MB = 400  # Supabase stops accepting writes at 500
QUIET_DAYS = 3


@dataclass
class Result:
    seen: int = 0
    added: int = 0
    updated: int = 0
    expired: int = 0
    embedded: int = 0
    size_mb: float = 0
    window: int = WINDOW_DAYS
    alerts: list[str] = field(default_factory=list)


def get_state(conn, name: str) -> dict:
    row = conn.execute("select value from job_state where name = %s", (name,)).fetchone()
    return row[0] if row else {}


def set_state(conn, name: str, value: dict) -> None:
    conn.execute(
        "insert into job_state (name, value) values (%s, %s)"
        " on conflict (name) do update set value = excluded.value, updated_at = now()",
        (name, Jsonb(value)),
    )


def save_papers(
    conn, papers: list[Paper], *, layer: str | None, cutoff: date | None = None,
    influence: dict[str, float] | None = None,
) -> tuple[int, int]:
    """Update stored papers that changed; add new ones to `layer`. Returns (added, updated).

    Every row is written once and unchanged rows not at all: Postgres keeps the old copy of a
    rewritten row, and the file never shrinks back by itself.
    """
    conn.execute(
        "create temp table if not exists incoming (arxiv_id text primary key, version int,"
        " published_at date, title text, abstract text, authors text[], author_count int,"
        " categories text[], license text, withdrawn bool, influence real) on commit delete rows"
    )
    conn.execute("truncate incoming")
    unique = {p.arxiv_id: p for p in papers}.values()
    with conn.cursor().copy("copy incoming from stdin") as copy:
        for p in unique:
            copy.write_row(
                (p.arxiv_id, p.version, p.published_at, p.title, p.abstract, p.authors,
                 p.author_count, p.categories, p.license, p.withdrawn,
                 (influence or {}).get(p.arxiv_id))
            )
    # A changed title or abstract needs a new embedding; the embed step fills whatever is missing.
    conn.execute(
        "delete from embeddings e using papers p, incoming i where e.paper_id = p.id"
        " and p.arxiv_id = i.arxiv_id and (p.title, p.abstract) is distinct from (i.title, i.abstract)"
    )
    updated = conn.execute(
        "update papers p set version = i.version, title = i.title, abstract = i.abstract,"
        " categories = i.categories, license = coalesce(i.license, p.license),"
        " withdrawn = i.withdrawn from incoming i where p.arxiv_id = i.arxiv_id and"
        " (p.version, p.title, p.abstract, p.categories, p.license, p.withdrawn) is distinct from"
        " (i.version, i.title, i.abstract, i.categories, coalesce(i.license, p.license), i.withdrawn)"
    ).rowcount
    added = 0
    if layer:
        added = conn.execute(
            "insert into papers (arxiv_id, version, published_at, title, abstract, authors,"
            " author_count, categories, license, influence, layer)"
            " select arxiv_id, version, published_at, title, abstract, authors, author_count,"
            " categories, license, influence, %s from incoming i where not withdrawn"
            " and (%s::date is null or published_at >= %s::date)"
            " and not exists (select 1 from papers p where p.arxiv_id = i.arxiv_id)"
            " order by published_at, arxiv_id",
            (layer, cutoff, cutoff),
        ).rowcount
    return added, updated


def let_go(conn, leaving: str, params: tuple) -> int:
    """Remove papers matching `leaving`. Those someone liked or saved move to `kept` (DESIGN.md section 5)."""
    conn.execute(
        f"update papers p set layer = 'kept' where {leaving} and (exists (select 1 from saves s where s.paper_id = p.id)"
        " or exists (select 1 from reactions r where r.paper_id = p.id and r.kind = 'like'))", params)
    return conn.execute(f"delete from papers p where {leaving}", params).rowcount


def expire(conn, cutoff: date) -> int:
    return let_go(conn, "p.layer = 'recent' and p.published_at < %s", (cutoff,))


def run_daily(conn, client: Client, embed=None, today: date | None = None, log=print) -> Result:
    """`embed(conn)` computes missing embeddings and returns how many it added."""
    today = today or datetime.now(UTC).date()
    state = get_state(conn, "daily")
    result = Result(window=state.get("window", WINDOW_DAYS))
    cutoff = today - timedelta(days=result.window)
    # One day of overlap: arXiv dates its records by day, and a day can still be filling up.
    last = state.get("last_success")
    start = max(date.fromisoformat(last) - timedelta(days=1), cutoff) if last else cutoff

    for page, (papers, deleted) in enumerate(client.changed_since(start), 1):
        added, updated = save_papers(conn, papers, layer="recent", cutoff=cutoff)
        if deleted:
            conn.execute(
                "update papers set withdrawn = true where arxiv_id = any(%s) and not withdrawn",
                (deleted,),
            )
        conn.commit()  # pages are independent; only the saved position waits for full success
        result.seen += len(papers)
        result.added += added
        result.updated += updated
        if page % 10 == 0:
            log(f"  page {page}: {result.seen:,} records, {result.added:,} added")

    result.expired = expire(conn, cutoff)
    conn.commit()
    if embed:
        result.embedded = embed(conn)

    last_new = today.isoformat() if result.added else state.get("last_new", today.isoformat())
    if (today - date.fromisoformat(last_new)).days >= QUIET_DAYS:
        result.alerts.append(f"No new papers since {last_new}.")

    result.size_mb = db.total_bytes(conn) / 1e6
    if result.size_mb > SIZE_LIMIT_MB:
        # Deleting does not shrink the files, but the freed space is reused, so growth stops.
        result.window = max(MIN_WINDOW_DAYS, result.window - 5)
        result.expired += expire(conn, today - timedelta(days=result.window))
        result.alerts.append(
            f"Database is {result.size_mb:.0f} MB, over {SIZE_LIMIT_MB} MB."
            f" Recent window is now {result.window} days."
        )
    set_state(
        conn, "daily",
        {"last_success": today.isoformat(), "last_new": last_new, "window": result.window},
    )
    conn.commit()
    return result


def backfill_licenses(conn, client: Client, limit: int, log=print) -> int:
    """Classics arrive without a license. Fetch full records one by one, most cited first."""
    ids = [r[0] for r in conn.execute(
        "select arxiv_id from papers where license is null and not withdrawn"
        " order by influence desc nulls last, id limit %s", (limit,))]
    done = 0
    for arxiv_id in ids:
        paper = client.record(arxiv_id)
        if paper:
            conn.execute(
                "update papers set license = %s, withdrawn = %s where arxiv_id = %s",
                (paper.license or "none", paper.withdrawn, arxiv_id),
            )
            conn.commit()
            done += 1
        if done and done % 200 == 0:
            log(f"  {done:,} of {len(ids):,} licenses")
    return done
