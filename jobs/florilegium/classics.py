"""Choosing classics (DESIGN.md section 6.2): OpenAlex says what is cited, arXiv says what it is."""

from collections import Counter, defaultdict
from datetime import date

from . import openalex
from .arxiv import Client, Paper
from .categories import NAME, canonical
from .ingest import save_papers

PER_CATEGORY = 130
MIN_AGE_YEARS = 2
FIRST_YEAR = 1980
MAX_PAGES = 12
MIN_WORKS = 50  # smaller subject-period pairs are strays from neighboring subjects
PERIOD_ENDS = (1999, 2004, 2009, 2014, 2019)  # the last period runs to today minus MIN_AGE_YEARS


def periods(today: date) -> list[tuple[int, int]]:
    ends = [*PERIOD_ENDS, today.year - MIN_AGE_YEARS]
    return list(zip([FIRST_YEAR, *(e + 1 for e in PERIOD_ENDS)], ends))


def period_of(day: date) -> int:
    return sum(day.year > end for end in PERIOD_ENDS)


def plan(counts: dict[tuple[int, int, str], int], budget: int) -> list[tuple[int, int, str, int]]:
    """Which pages to request: the same share of every subject and period, as large as fits."""
    per_page = openalex.PER_PAGE

    def pages(share: float) -> dict:
        return {k: min(MAX_PAGES, -(-n // per_page), max(1, round(n * share / per_page)))
                for k, n in counts.items() if n >= MIN_WORKS}

    share = max((s / 1000 for s in range(5, 505, 5) if sum(pages(s / 1000).values()) <= budget),
                default=0)
    jobs = [(*k, page) for k, n in pages(share).items() for page in range(1, n + 1)]
    return sorted(jobs, key=lambda j: j[3])[:budget]  # everyone's first page comes first


def candidates(today: date, log=print) -> dict[str, int]:
    """arXiv ID -> citations.

    OpenAlex has about 200 subjects where arXiv has 149 different categories, and they do not line
    up, so this over-collects and `choose` does the balancing with arXiv's own categories.
    """
    run = f"{today.year}-Q{(today.month - 1) // 3 + 1}"
    counts = {}
    for first, last in periods(today):
        found = openalex.cached(f"{run}/subjects-{first}-{last}", lambda a=first, b=last: openalex.subfields(a, b))
        counts |= {(first, last, s): n for s, n in found.items()}
    jobs = plan(counts, openalex.MAX_REQUESTS)
    log(f"  {len(jobs)} OpenAlex pages")
    return openalex.fetch_all(run, jobs)


def choose(papers: list[Paper], citations: dict[str, int], today: date,
           per_category: int = PER_CATEGORY) -> dict[str, float]:
    """arXiv ID -> influence (0 to 1) for the papers to keep.

    Each category's places are split evenly across periods. A period without enough papers hands
    its unused places to the others, so a young category still fills up.
    """
    newest = today.replace(year=today.year - MIN_AGE_YEARS, day=min(today.day, 28))
    groups: dict[str, dict[int, list[Paper]]] = defaultdict(lambda: defaultdict(list))
    for p in papers:
        if p.categories and not p.withdrawn and p.published_at <= newest:
            groups[canonical(p.categories[0])][period_of(p.published_at)].append(p)
    influence: dict[str, float] = {}
    for by_period in groups.values():
        for group in by_period.values():
            group.sort(key=lambda p: (-citations.get(p.arxiv_id, 0), p.arxiv_id))
        places = share_places({k: len(v) for k, v in by_period.items()}, per_category)
        for period, n in places.items():
            for rank, p in enumerate(by_period[period][:n]):
                influence[p.arxiv_id] = round(1 - rank / n, 4)
    return influence


def share_places(available: dict[int, int], total: int) -> dict[int, int]:
    """Equal shares, with what one group cannot use passed on to the rest."""
    given = dict.fromkeys(available, 0)
    left = min(total, sum(available.values()))
    while left:
        open_groups = [k for k in sorted(available) if given[k] < available[k]]
        each = max(1, left // len(open_groups))
        for k in open_groups:
            n = min(each, available[k] - given[k], left)
            given[k] += n
            left -= n
    return given


def save(conn, papers: list[Paper], influence: dict[str, float]) -> dict[str, int]:
    """Make the stored classics match the chosen list exactly."""
    chosen = [p for p in papers if p.arxiv_id in influence]
    added, updated = save_papers(conn, chosen, layer="classic", influence=influence)
    ids, scores = list(influence), list(influence.values())
    conn.execute(
        "update papers p set influence = c.score, layer = case p.layer when 'recent' then 'classic'"
        " else p.layer end from unnest(%s::text[], %s::real[]) c(arxiv_id, score)"
        " where p.arxiv_id = c.arxiv_id and p.influence is distinct from c.score",
        (ids, scores),
    )
    removed = conn.execute(
        "delete from papers where layer = 'classic' and not arxiv_id = any(%s)", (ids,)
    ).rowcount
    conn.commit()
    return {"added": added, "updated": updated, "removed": removed}


def run(conn, client: Client, today: date, log=print) -> dict:
    citations = candidates(today, log=log)
    log(f"  {len(citations):,} candidates; asking arXiv for their details")
    papers: list[Paper] = []
    for page in client.by_ids(sorted(citations)):
        papers += page
    influence = choose(papers, citations, today)
    kept = Counter(canonical(p.categories[0]) for p in papers if p.arxiv_id in influence)
    thin = {c: kept[c] for c in NAME if kept[c] < PER_CATEGORY / 2}
    log(f"  {sum(n >= PER_CATEGORY for n in kept.values())} of {len(NAME)} categories are full;"
        f" under half full: {thin or 'none'}")
    return save(conn, papers, influence) | {"candidates": len(citations), "found": len(papers)}
