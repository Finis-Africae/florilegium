import http.client
import io
import json
from collections import Counter
from datetime import date

import pytest

from florilegium import classics, openalex
from florilegium.arxiv import Paper

TODAY = date(2026, 12, 27)


def paper(i, year, cats, **kw):
    return Paper(**{"arxiv_id": i, "version": 1, "published_at": date(year, 6, 1), "title": "T", "abstract": "A", "authors": ["X"],
                    "author_count": 1, "categories": cats, "license": None, "withdrawn": False} | kw)


def test_places_are_balanced_across_categories_and_periods():
    papers = [paper(f"ml{k}", 2016 + k % 9, ["cs.LG"]) for k in range(900)]
    papers += [paper(f"co{k}", 1995 + k % 30, ["math.CO"]) for k in range(300)]
    papers += [paper(f"small{k}", 2021, ["econ.TH"]) for k in range(9)]
    cites = {p.arxiv_id: (10_000 if p.arxiv_id.startswith("ml") else 10) for p in papers}
    kept = classics.choose(papers, cites, TODAY)
    assert Counter(i.rstrip("0123456789") for i in kept) == {"ml": 130, "co": 130, "small": 9}


def test_influence_is_the_rank_within_category_and_period():
    papers = [paper("a", 2012, ["cs.LG"]), paper("b", 2012, ["cs.LG"]), paper("c", 2012, ["math.CO"])]
    assert classics.choose(papers, {"a": 5000, "b": 900, "c": 3}, TODAY) == {"a": 1, "b": 0.5, "c": 1}


def test_two_names_for_one_subject_share_its_places():
    papers = [paper(f"x{k}", 2012, [["cs.IT"], ["math.IT"]][k % 2]) for k in range(400)]
    assert len(classics.choose(papers, {}, TODAY)) == 130


def test_recent_and_withdrawn_papers_are_not_classics():
    assert not classics.choose([paper("a", 2026, ["cs.LG"]), paper("b", 2012, ["cs.LG"], withdrawn=True)], {}, TODAY)


def test_saving_again_changes_nothing_and_dropped_classics_leave(conn):
    papers = [paper(f"1206.0000{k}", 2012, ["cs.LG"]) for k in range(4)]
    chosen = classics.choose(papers, {}, TODAY)
    assert classics.save(conn, papers, chosen)["added"] == 4
    before = conn.execute("select ctid::text, t.* from papers t order by id").fetchall()
    assert [row[0] for row in before] == ["(0,1)", "(0,2)", "(0,3)", "(0,4)"]  # written once, no dead space
    assert classics.save(conn, papers, chosen) == {"added": 0, "updated": 0, "removed": 0}
    assert conn.execute("select ctid::text, t.* from papers t order by id").fetchall() == before
    assert classics.save(conn, papers[:3], classics.choose(papers[:3], {}, TODAY))["removed"] == 1


def test_plan_fits_the_free_budget_and_covers_every_subject():
    counts = {(2020, 2024, str(s)): n for s, n in enumerate([130_000, 70_000, 5_000] + [300] * 200 + [10] * 50)}
    jobs = classics.plan(counts, 500)
    assert len(jobs) <= 500 and len({j[2] for j in jobs}) == 203


@pytest.mark.parametrize("where, expected", [
    ({"id": "pmh:oai:arXiv.org:cond-mat/0410550"}, "cond-mat/0410550"),
    ({"doi": "https://doi.org/10.48550/arxiv.1412.6980"}, "1412.6980"),
    ({"landing_page_url": "https://arxiv.org/abs/math.GT/0309136v2"}, "math/0309136"),
    ({"landing_page_url": "https://doi.org/10.1126/science.1102896"}, None)])
def test_arxiv_ids_are_found_in_openalex_records(where, expected):
    assert openalex.arxiv_id({"locations": [where]}) == expected


def test_a_stopped_run_does_not_pay_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(openalex, "CACHE", tmp_path)
    calls = []

    def most_cited(*job):
        calls.append(job)
        if job[3] == 3 and len(calls) < 4:
            raise openalex.BudgetSpent("spent")
        return {f"2001.0000{job[3]}": job[3]}

    monkeypatch.setattr(openalex, "most_cited", most_cited)
    jobs = [(2020, 2024, "1", page) for page in (1, 2, 3)]
    with pytest.raises(openalex.BudgetSpent):
        openalex.fetch_all("run", jobs, workers=1)
    assert len(openalex.fetch_all("run", jobs, workers=1)) == 3 and len(calls) == 4
    assert not list(tmp_path.rglob("*.part")) and json.loads((tmp_path / "run/2020-2024-1-1.json").read_text())


def test_a_download_cut_off_midway_is_tried_again(monkeypatch):
    answers = [http.client.IncompleteRead(b"{"), io.BytesIO(b'{"results": []}')]

    def urlopen(*_, **__):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(openalex.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(openalex.time, "sleep", lambda _: None)
    assert openalex.most_cited(2020, 2024, "1", 1) == {} and not answers
