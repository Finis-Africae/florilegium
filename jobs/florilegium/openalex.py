"""Citation counts from OpenAlex.

Free use is 1,000 requests a day without a key (shared by everyone on the same network) or 10,000
with a free one in OPENALEX_API_KEY. A full run stays under 900, and every page is saved as it
arrives, so an interrupted run continues instead of paying twice.
"""

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ARXIV_SOURCE = "S4306400194"
PER_PAGE = 200
MAX_REQUESTS = 900
CACHE = Path(__file__).resolve().parents[1] / "data" / "openalex"
ID = r"(\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})"
PATTERNS = [re.compile(p + ID, re.IGNORECASE) for p in (r"oai:arxiv\.org:", r"arxiv\.org/(?:abs|pdf)/", r"10\.48550/arxiv\.")]


class BudgetSpent(RuntimeError):
    pass


def _get(params: dict) -> dict:
    if key := os.environ.get("OPENALEX_API_KEY"):
        params = params | {"api_key": key}
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params, safe=":,|")
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "florilegium/0.1"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After") or 0)
            if e.code == 429 and wait > 600:
                raise BudgetSpent(
                    f"OpenAlex's free daily budget is used up; it resets in {wait / 3600:.1f} hours."
                    " A free key (openalex.org/settings/api) in OPENALEX_API_KEY has its own budget."
                    " Pages fetched so far are saved."
                ) from e
            if e.code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise
        except (OSError, http.client.HTTPException):  # includes downloads cut off midway
            if attempt == 4:
                raise
        time.sleep(2 * 2**attempt)
    raise AssertionError("unreachable")


def arxiv_id(work: dict) -> str | None:
    text = json.dumps([[loc.get("id"), loc.get("doi"), loc.get("landing_page_url")]
                       for loc in work.get("locations") or []])
    for pattern in PATTERNS:
        if m := pattern.search(text):
            # Old math papers appear as math.GT/0309136; arXiv's own ID drops the subclass.
            return re.sub(r"\.[a-z]{2}/", "/", m[1].lower())
    return None


def subfields(first: int, last: int) -> dict[str, int]:
    """How many works with an arXiv copy each OpenAlex subject has in these years."""
    d = _get({"filter": f"locations.source.id:{ARXIV_SOURCE},publication_year:{first}-{last}",
              "group_by": "primary_topic.subfield.id", "per-page": 200})
    return {g["key"].rsplit("/", 1)[-1]: g["count"] for g in d["group_by"] if g["count"]
            and g["key"].rsplit("/", 1)[-1].isdigit()}


def most_cited(first: int, last: int, subfield: str, page: int) -> dict[str, int]:
    """arXiv ID -> citations for one page of the most cited works."""
    d = _get({"filter": f"locations.source.id:{ARXIV_SOURCE},publication_year:{first}-{last},"
                        f"primary_topic.subfield.id:{subfield}",
              "sort": "cited_by_count:desc", "per-page": PER_PAGE, "page": page,
              "select": "cited_by_count,locations"})
    out: dict[str, int] = {}
    for work in d["results"]:
        if i := arxiv_id(work):
            out[i] = max(out.get(i, 0), work["cited_by_count"])
    return out


def cached(name: str, fetch) -> dict:
    """Citations move slowly, so a page saved during this quarter's run is still good."""
    path = CACHE / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text())
    value = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_text(json.dumps(value))
    partial.rename(path)
    return value


def fetch_all(run: str, jobs: list[tuple[int, int, str, int]], workers: int = 4) -> dict[str, int]:
    def one(job):
        return cached(f"{run}/{'-'.join(map(str, job))}", lambda: most_cited(*job))

    merged: dict[str, int] = {}
    with ThreadPoolExecutor(workers) as pool:
        futures = [pool.submit(one, j) for j in jobs]
        try:
            for f in futures:
                for i, n in f.result().items():
                    merged[i] = max(merged.get(i, 0), n)
        except BudgetSpent:
            pool.shutdown(cancel_futures=True)
            raise
    return merged
