"""Local web page for the blind test. Not part of the app."""

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import blindtest, db
from .categories import CATEGORIES

STATIC = Path(__file__).with_name("static")
app = FastAPI(title="Florilegium blind test", docs_url=None, redoc_url=None, openapi_url=None)


def connection():
    with db.connect() as conn:
        yield conn


def current(token: str, conn=Depends(connection)) -> dict:
    who = blindtest.tester(conn, token)
    if not who:
        raise HTTPException(404, "Unknown tester. Start again from the first page.")
    return who


class NewTester(BaseModel):
    name: str = Field(max_length=80)
    categories: list[str] = Field(default=[], max_length=200)


class Plan(BaseModel):
    paper_ids: list[int] = Field(default=[], max_length=100)
    text: str = Field(default="", max_length=4000)
    slider: int = Field(default=2, ge=1, le=5)


class Rating(BaseModel):
    position: int
    would_open: bool
    known: bool = False


@app.get("/api/categories")
def categories():
    return [{"code": c["code"], "group": c["group"], "name": c["name"], "about": c["description"]}
            for c in CATEGORIES]


@app.post("/api/testers")
def new_tester(body: NewTester, conn=Depends(connection)):
    try:
        return {"token": blindtest.create_tester(conn, body.name, body.categories)}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.get("/api/testers/{token}/picks")
def picks(page: int = 0, shown: str = "", who=Depends(current), conn=Depends(connection)):
    exclude = [int(x) for x in shown.split(",") if x.isdigit()][:500]
    ids = blindtest.varied_papers(conn, who["categories"], exclude, f"{who['id']}:{page}")
    rows = conn.execute("select id, title, abstract from papers where id = any(%s)", (ids,)).fetchall()
    order = {pid: n for n, pid in enumerate(ids)}
    return [{"id": r[0], "title": r[1], "abstract": r[2]} for r in sorted(rows, key=lambda r: order[r[0]])]


@app.post("/api/testers/{token}/test")
def make_test(body: Plan, who=Depends(current), conn=Depends(connection)):
    from .cli import client

    not_found = []
    if not who["slider"]:
        not_found = blindtest.add_starts(conn, who, body.paper_ids, body.text, client())
    return {"cards": blindtest.make_test(conn, who, body.slider), "not_found": not_found}


@app.get("/api/testers/{token}/cards")
def cards(who=Depends(current), conn=Depends(connection)):
    return blindtest.cards(conn, who)


@app.post("/api/testers/{token}/ratings")
def rate(body: Rating, who=Depends(current), conn=Depends(connection)):
    if not blindtest.rate(conn, who, body.position, body.would_open, body.known):
        raise HTTPException(404, "No such card.")
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
