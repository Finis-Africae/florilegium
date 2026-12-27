# Florilegium

Doomscroll arXiv. A personalized, endless feed of new papers and classics, with offline reading, reviews, and conversations.

There is no app yet. We are at **milestone 0**: testing whether our ranking beats a plain newest-first list. This repository loads papers, ranks them, and serves a small web page where people rate a blind mix of both.

- [DESIGN.md](DESIGN.md): the full plan
- [PROGRESS.md](PROGRESS.md): where we are, and every change from the plan

**Only rating papers?** You need nothing from this page. Open the link the host sends you.

## How it fits together

```
arXiv (papers) ──────┐
                     ├──> Python jobs ──> Postgres in Docker ──> rating page ──> your browser
OpenAlex (citations) ┘                          ^                     │
                                                └────── ratings ──────┘
```

| What | Where it is saved | On GitHub? |
|---|---|---|
| Code | This repository | Yes |
| Papers and **ratings** | A database inside Docker, on the computer running the page | **No** |
| Downloaded citation pages | `jobs/data/` | No, ignored by Git |

Every computer has its own separate database. Pushing or pulling code never moves papers or ratings.

## Docker in two minutes

We need a Postgres database with specific extensions. Docker runs one in a sealed box, so nobody has to install Postgres and everyone gets the same version.

| Word | Meaning | Ours |
|---|---|---|
| Image | A read-only template, downloaded once | `supabase/postgres`, the same one Supabase uses |
| Container | A running copy of the image. Safe to delete and recreate | `florilegium-db` |
| Volume | A disk that outlives the container. **Our data is here** | `florilegium-db` |
| Port | The door into the container | `54329`, reachable only from your own computer |
| Compose file | The recipe that ties these together | [`jobs/compose.yaml`](jobs/compose.yaml) |

Run these from `jobs/`:

| Command | What it does |
|---|---|
| `docker compose up -d` | Start the database. Do this again after restarting your computer |
| `docker compose ps` | Check it. Wait for `healthy` |
| `docker compose logs` | See what went wrong |
| `docker compose down` | Stop it. Your data stays |
| `docker compose down -v` | **Delete everything, including ratings.** There is no undo |

## Set up

You need:

- A Mac with an Apple chip and macOS 14 or later, Linux, or 64-bit Windows. Intel Macs do not work. So far we have only tested on an M1 Mac.
- [Docker Desktop](https://www.docker.com/products/docker-desktop/), open and running
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs the right Python and libraries for you
- About 5 GB of free disk space

```
git clone https://github.com/Finis-Africae/florilegium.git
cd florilegium/jobs
docker compose up -d
uv sync
uv run florilegium migrate
```

`migrate` creates the empty tables. Now fill them one of two ways.

### Option A: download our papers (a few minutes)

The [papers release](https://github.com/Finis-Africae/florilegium/releases/tag/papers-2026-12-27) has everything already loaded and embedded (213 MB). From `jobs/`, with empty tables:

```
curl -L --create-dirs -o data/papers.dump https://github.com/Finis-Africae/florilegium/releases/download/papers-2026-12-27/papers.dump
docker cp data/papers.dump florilegium-db:/tmp/papers.dump
docker exec florilegium-db pg_restore -U postgres -d postgres --data-only /tmp/papers.dump
uv run florilegium daily
```

The last line adds papers newer than the file and takes about 6 minutes. In Windows PowerShell, write `curl.exe` instead of `curl`.

<details>
<summary>Publishing a newer file (maintainers)</summary>

The file holds papers only, never ratings. Use the current date in the name, then update the links above.

```
docker exec florilegium-db pg_dump -U postgres -Fc --data-only -t papers -t embeddings -f /tmp/papers.dump postgres
docker cp florilegium-db:/tmp/papers.dump data/papers.dump
gh release create papers-YYYY-MM-DD data/papers.dump --title "Papers, YYYY-MM-DD" --notes "Papers and embeddings for local development."
```

</details>

### Option B: load everything from the source

```
uv run florilegium daily
uv run florilegium classics
```

This takes about 50 minutes on an M1 Mac and around three hours on computers without an Apple chip. It can stop and resume. OpenAlex allows one full `classics` run per day for everyone on the same network; a [free key](https://openalex.org/settings/api) in `OPENALEX_API_KEY` raises that.

### Check that it worked

```
uv run florilegium size
```

You should see about 18,000 classics and 86,000 recent papers.

## Run the first rating round

**Use one computer as the host**, so all ratings land in one database.

1. **Update the papers** first, not during the round: `uv run florilegium daily`.
2. **Start the page:** `uv run florilegium serve --lan`. It prints an address such as `http://192.168.1.20:8017`.
3. **Send that address** to everyone on the same Wi-Fi. Phones work. Keep the host computer awake.
4. **Each person** enters their own name, chooses fields, taps at least three papers, and rates up to 40. It takes about ten minutes. Entering the same name later continues where they stopped.
5. **Do not compare notes** until everyone has finished. The test is blind.
6. **See the results** on the host: `uv run florilegium report`.

We move on to building the app if, among people who finished:

- more than half gave our ranking **at least 4 more** "would open" marks out of 20 than the newest-first list, and
- everyone gave our ranking **at least 8 of 20**.

Good to know:

- The page has no passwords. Anyone on the Wi-Fi with the address can join, so stop it with `Ctrl+C` afterwards.
- University and office Wi-Fi often stops devices from reaching each other. Use a phone hotspot, or take turns on the host computer with plain `serve` at http://127.0.0.1:8017.
- Someone far away can set up their own copy and send you the output of `report`. Apply the two rules by hand.

**Back up the ratings** when the round ends. Keep the file private; this repository is public.

```
docker exec florilegium-db pg_dump -U postgres -n local -f /tmp/ratings.sql postgres
docker cp florilegium-db:/tmp/ratings.sql data/ratings.sql
```

## Work on the code

| Path | What it holds |
|---|---|
| `supabase/migrations/` | Database tables, shared with the future app |
| `jobs/florilegium/ranking.py` | Interests, scoring, and choosing 20 cards |
| `jobs/florilegium/ingest.py`, `arxiv.py` | Daily job and the arXiv request limit |
| `jobs/florilegium/classics.py`, `openalex.py` | Choosing classics |
| `jobs/florilegium/embed.py` | Turning text into vectors, so similar papers can be found |
| `jobs/florilegium/blindtest.py`, `server.py`, `static/` | Rating page, for milestone 0 only |

Run the tests from `jobs/`. They use a temporary database, so your papers and ratings are safe. The second line needs [Node](https://nodejs.org).

```
uv run pytest
node --test tests/math.test.js
uvx ruff check florilegium tests
```

1. Make a branch, change one thing, and run the tests.
2. If you change a decision or finish a step, update PROGRESS.md in the same branch.
3. Open a pull request.

Three rules to keep:

- **All arXiv requests go through `arxiv.py`.** arXiv allows one request every three seconds, and it can block us.
- **Watch the size.** The free database holds 500 MB. Run `florilegium size` after changing what we store.
- **Never commit** keys, ratings, or database files.

## If something goes wrong

| You see | Do this |
|---|---|
| `Cannot connect to the Docker daemon` | Open Docker Desktop and wait until it says it is running |
| `connection refused` on port 54329 | `docker compose up -d`, then wait for `healthy` |
| `relation "papers" does not exist` | `uv run florilegium migrate` |
| `duplicate key` while loading `papers.dump` | The tables already have papers, so you can skip this step |
| `STOPPED: OpenAlex's free daily budget is used up` | Wait for the time shown and run it again. Finished pages are saved |
| `ALERT: No new papers since...` | Normal around holidays. Otherwise check [arXiv's status](https://status.arxiv.org) |
| Friends cannot open the page | Check that you used `--lan`, that you share the same Wi-Fi, and that your firewall allows it |

To look inside the database: `docker exec -it florilegium-db psql -U postgres`

## Credits

Thank you to arXiv for use of its open access interoperability. This project is not endorsed by arXiv. Citation counts come from [OpenAlex](https://openalex.org). Code is under the [MIT license](LICENSE).
