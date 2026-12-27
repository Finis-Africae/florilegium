"""arXiv client. Every request goes through one lock row in the database.

arXiv allows one request every three seconds and one connection at a time, across all our
machines. The speed we do control is how much each request returns:
  - changed records:  1,300 per request (OAI-PMH, includes the license)
  - records by ID:    1,000 per request (search API by POST; GET fails above ~200)
"""

import http.client
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime

import psycopg

OAI = "https://oaipmh.arxiv.org/oai"
SEARCH = "https://export.arxiv.org/api/query"
MIN_INTERVAL = 3.2  # seconds between request starts; arXiv's limit is 3
IDS_PER_REQUEST = 1000
MAX_AUTHORS = 10
USER_AGENT = "florilegium/0.1 (paper discovery; open source)"

RAW = "{http://arxiv.org/OAI/arXivRaw/}"
O = "{http://www.openarchives.org/OAI/2.0/}"
ATOM = "{http://www.w3.org/2005/Atom}"
AX = "{http://arxiv.org/schemas/atom}"


@dataclass(frozen=True)
class Paper:
    arxiv_id: str
    version: int
    published_at: date
    title: str
    abstract: str
    authors: list[str]
    author_count: int
    categories: list[str]
    license: str | None
    withdrawn: bool


class Gate:
    """Holds the shared lock row for the whole request, then stamps when it started."""

    def __init__(self, dsn: str, interval: float = MIN_INTERVAL):
        self.dsn = dsn
        self.interval = interval
        self.conn: psycopg.Connection | None = None

    def run(self, fn: Callable[[], bytes]) -> bytes:
        if self.conn is None or self.conn.closed:
            self.conn = psycopg.connect(self.dsn, connect_timeout=20)
        with self.conn.transaction():
            # Lock first, then read the clock: we may have waited for another machine's request.
            self.conn.execute("select 1 from job_state where name = 'arxiv_lock' for update")
            wait = self.conn.execute(
                "select extract(epoch from updated_at + make_interval(secs => %s) - clock_timestamp())"
                " from job_state where name = 'arxiv_lock'",
                (self.interval,),
            ).fetchone()[0]
            if wait > 0:
                time.sleep(float(wait))
            self.conn.execute(
                "update job_state set updated_at = clock_timestamp() where name = 'arxiv_lock'"
            )
            return fn()


    def close(self) -> None:
        if self.conn:
            self.conn.close()


class Client:
    def __init__(self, gate: Gate, fetch: Callable[[str, bytes | None], bytes] | None = None):
        self.gate = gate
        self.fetch = fetch or _fetch
        self.requests = 0

    def _get(self, url: str, data: bytes | None = None) -> bytes:
        for attempt in range(5):
            self.requests += 1
            try:
                return self.gate.run(lambda: self.fetch(url, data))
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt == 4:
                    raise
                pause = int(e.headers.get("Retry-After") or 0) or 10 * 2**attempt
            except (OSError, http.client.HTTPException):  # includes downloads cut off midway
                if attempt == 4:
                    raise
                pause = 10 * 2**attempt
            time.sleep(min(pause, 300))
        raise AssertionError("unreachable")

    def changed_since(self, start: date) -> Iterator[tuple[list[Paper], list[str]]]:
        """Pages of (papers, deleted IDs) whose arXiv record changed on or after `start`."""
        query = {"verb": "ListRecords", "metadataPrefix": "arXivRaw", "from": start.isoformat()}
        while True:
            papers, deleted, token = parse_oai(self._get(f"{OAI}?{urllib.parse.urlencode(query)}"))
            yield papers, deleted
            if not token:
                return
            query = {"verb": "ListRecords", "resumptionToken": token}

    def by_ids(self, ids: list[str]) -> Iterator[list[Paper]]:
        """Papers by ID. No license: the search API does not return one."""
        for i in range(0, len(ids), IDS_PER_REQUEST):
            chunk = ids[i : i + IDS_PER_REQUEST]
            form = {"id_list": ",".join(chunk), "max_results": len(chunk)}
            yield parse_atom(self._get(SEARCH, urllib.parse.urlencode(form).encode()))

    def record(self, arxiv_id: str) -> Paper | None:
        """One full record, including the license."""
        query = {
            "verb": "GetRecord",
            "metadataPrefix": "arXivRaw",
            "identifier": f"oai:arXiv.org:{arxiv_id}",
        }
        papers, _, _ = parse_oai(self._get(f"{OAI}?{urllib.parse.urlencode(query)}"))
        return papers[0] if papers else None


def _fetch(url: str, data: bytes | None) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def squash(text: str | None) -> str:
    """arXiv wraps lines differently in each API; one spacing avoids false 'text changed'."""
    return " ".join((text or "").split())


def short_license(url: str | None) -> str | None:
    """'http://creativecommons.org/licenses/by/4.0/' -> 'by/4.0'. arXiv's default -> 'arxiv/1.0'."""
    if not url:
        return None
    code = re.sub(r"^https?://(arxiv\.org|creativecommons\.org)/(licenses/)?", "", url.strip()).strip("/")
    return code.replace("nonexclusive-distrib", "arxiv").replace("publicdomain/zero", "cc0")


def split_authors(text: str) -> list[str]:
    """'A. One, B. Two (MIT) and C. Three' -> three names."""
    previous = None
    while previous != text:  # affiliations can nest
        previous, text = text, re.sub(r"\([^()]*\)", "", text)
    names = re.split(r",\s*(?:and\s+)?|\s+and\s+|;\s*", squash(text))
    out: list[str] = []
    for name in (n.strip() for n in names):
        if out and re.fullmatch(r"(Jr|Sr)\.?|I{2,3}|IV", name):
            out[-1] += f", {name}"
        elif name:
            out.append(name)
    return out


def parse_oai(xml: bytes) -> tuple[list[Paper], list[str], str | None]:
    root = ET.fromstring(xml)
    error = root.find(f"{O}error")
    if error is not None:
        if error.get("code") in ("noRecordsMatch", "idDoesNotExist"):
            return [], [], None
        raise RuntimeError(f"arXiv OAI error {error.get('code')}: {error.text}")
    papers, deleted = [], []
    for rec in root.iter(f"{O}record"):
        header = rec.find(f"{O}header")
        if header.get("status") == "deleted":
            deleted.append(header.findtext(f"{O}identifier").removeprefix("oai:arXiv.org:"))
            continue
        raw = rec.find(f"{O}metadata/{RAW}arXivRaw")
        versions = raw.findall(f"{RAW}version")
        last = versions[-1]
        authors = split_authors(raw.findtext(f"{RAW}authors") or "")
        papers.append(
            Paper(
                arxiv_id=raw.findtext(f"{RAW}id").strip(),
                version=int(last.get("version").removeprefix("v")),
                published_at=parsedate_to_datetime(versions[0].findtext(f"{RAW}date")).date(),
                title=squash(raw.findtext(f"{RAW}title")),
                abstract=squash(raw.findtext(f"{RAW}abstract")),
                authors=authors[:MAX_AUTHORS],
                author_count=len(authors),
                categories=(raw.findtext(f"{RAW}categories") or "").split(),
                license=short_license(raw.findtext(f"{RAW}license")),
                # A withdrawn version has no files. The word "withdrawn" alone is not reliable:
                # authors also use it for claims dropped from a paper that is still up.
                withdrawn=last.findtext(f"{RAW}source_type") == "I"
                or last.findtext(f"{RAW}size") == "0kb",
            )
        )
    token = root.find(f".//{O}resumptionToken")
    return papers, deleted, (token.text or None) if token is not None else None


def parse_atom(xml: bytes) -> list[Paper]:
    papers = []
    for e in ET.fromstring(xml).iter(f"{ATOM}entry"):
        m = re.search(r"/abs/(.+?)v(\d+)$", e.findtext(f"{ATOM}id") or "")
        if not m or not e.findtext(f"{ATOM}published"):
            continue  # arXiv returns a stub entry for unknown IDs
        authors = [squash(a.findtext(f"{ATOM}name")) for a in e.findall(f"{ATOM}author")]
        primary = e.find(f"{AX}primary_category")
        cats = [c.get("term") for c in e.findall(f"{ATOM}category")]
        cats = [c for c in cats if re.fullmatch(r"[a-z-]+(\.[A-Za-z-]+)?", c)]  # drop MSC/ACM codes
        if primary is not None:
            cats = [primary.get("term")] + [c for c in cats if c != primary.get("term")]
        comment = squash(e.findtext(f"{AX}comment")).lower()
        papers.append(
            Paper(
                arxiv_id=m[1],
                version=int(m[2]),
                published_at=datetime.fromisoformat(e.findtext(f"{ATOM}published")).date(),
                title=squash(e.findtext(f"{ATOM}title")),
                abstract=squash(e.findtext(f"{ATOM}summary")),
                authors=authors[:MAX_AUTHORS],
                author_count=len(authors),
                categories=cats,
                license=None,
                withdrawn=bool(
                    re.match(r"(this|the) \w+ (has been|is|was) withdrawn|withdrawn", comment)
                ),
            )
        )
    return papers
