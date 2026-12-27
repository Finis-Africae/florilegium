"""Small stand-ins for arXiv and for a set of papers with known subjects."""

from datetime import date, timedelta
from xml.sax.saxutils import escape

import numpy as np
from pgvector import HalfVector

TODAY = date(2026, 12, 27)


def record(arxiv_id, day, *, title="A title", abstract="An abstract.", versions=1, withdrawn=False, cats="cs.LG"):
    sizes = ["10kb"] * versions
    if withdrawn:
        sizes[-1] = "0kb"
    vs = "".join(f'<version version="v{n}"><date>{day:%a, %d %b %Y} 10:00:00 GMT</date><size>{s}</size></version>'
                 for n, s in enumerate(sizes, 1))
    return (f"<record><header><identifier>oai:arXiv.org:{arxiv_id}</identifier></header><metadata>"
            f'<arXivRaw xmlns="http://arxiv.org/OAI/arXivRaw/"><id>{arxiv_id}</id>{vs}<title>{escape(title)}</title>'
            f"<authors>A. One, B. Two (MIT) and C. Three</authors><categories>{cats}</categories>"
            f"<license>http://creativecommons.org/licenses/by/4.0/</license><abstract>{escape(abstract)}</abstract>"
            f"</arXivRaw></metadata></record>")


def oai(records, token=None):
    end = f"<resumptionToken>{token}</resumptionToken>" if token else ""
    return (f'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords>{"".join(records)}{end}'
            f"</ListRecords></OAI-PMH>").encode()


def fake_embed(conn):
    ids = [r[0] for r in conn.execute("select p.id from papers p where not p.withdrawn and not exists"
                                      " (select 1 from embeddings e where e.paper_id = p.id) order by id")]
    for i in ids:
        conn.execute("insert into embeddings values (%s, 1, %s)", (i, HalfVector([1.0] * 384)))
    conn.commit()
    return len(ids)


SUBJECTS = {"quant-ph": 0, "q-bio.MN": 1, "math.CO": 2, "econ.TH": 3, "astro-ph.CO": 4}


def subject_vectors(code, n, seed):
    """Unit vectors that bunch together like gte-small's: every pair is similar, a subject more so."""
    rng = np.random.default_rng([SUBJECTS[code], seed])
    shared = np.random.default_rng(99).normal(size=384)
    subject = np.random.default_rng([7, SUBJECTS[code]]).normal(size=384)
    v = 1.6 * shared + 0.7 * subject + 0.6 * rng.normal(size=(n, 384))
    return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)


def background(subjects=100, each=20):
    """A sample shaped like arXiv, where any one subject is about 1% of all papers."""
    shared = np.random.default_rng(99).normal(size=384)
    rows = []
    for s in range(subjects):
        subject = np.random.default_rng([7, s]).normal(size=384)
        rows.append(1.6 * shared + 0.7 * subject + 0.6 * np.random.default_rng([8, s]).normal(size=(each, 384)))
    v = np.vstack(rows)
    return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)


def library(conn, recent=400, classic=150):
    """Papers in five distant subjects, new and classic."""
    papers, vectors = [], []
    for code in SUBJECTS:
        for layer, n, seed in (("recent", recent, 1), ("classic", classic, 2)):
            for k, v in enumerate(subject_vectors(code, n, seed)):
                day = TODAY - timedelta(days=k % 60) if layer == "recent" else date(2010, 1, 1)
                papers.append((day, None if layer == "recent" else 1 - k / n, 1, 1, layer,
                               f"{code}/{layer}/{k}", f"Title {len(papers)}", "An abstract.", ["X"], [code]))
                vectors.append(HalfVector(v))
    with conn.cursor() as cur:
        with cur.copy("copy papers (published_at, influence, version, author_count, layer, arxiv_id, title,"
                      " abstract, authors, categories) from stdin") as copy:
            for row in papers:
                copy.write_row(row)
        ids = [r[0] for r in cur.execute("select id from papers order by id")]
        with cur.copy("copy embeddings from stdin") as copy:
            for pid, v in zip(ids, vectors):
                copy.write_row((pid, 1, v))
    conn.commit()
