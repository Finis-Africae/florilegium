# Florilegium

Doomscroll arXiv. A personalized, endless feed of new papers and classics, with offline reading, reviews, and conversations.

Two things are running side by side. **Milestone 0** tests whether our ranking beats a plain newest-first list, on a small page where people rate a blind mix of both. **Milestone 1** is the app, with the same ranking behind an endless feed.

- [PROGRESS.md](PROGRESS.md): where we are, what comes next, and every decision so far. **Start here**
- [DESIGN.md](DESIGN.md): the original plan

**Rating papers?** You need nothing from this page. Open the invite link you were sent, on a computer or phone. It takes about ten minutes. If you stop, come back in the same browser. When you finish, your own feed opens in the app.

## How it fits together

```
arXiv (papers) ──────┐
                     ├──> jobs/ (Python) ──> Supabase ──┬──> web/ (rating page)
OpenAlex (citations) ┘                    papers, ranking, └──> apps/mobile/ (the app)
                                          and people
```

| What | Where it is | On GitHub? |
|---|---|---|
| Code | This repository | Yes |
| The rating page | [GitHub Pages](https://finis-africae.github.io/florilegium/), copied from `web/` | Yes |
| The app, web version | [GitHub Pages](https://finis-africae.github.io/florilegium/app/), built from `apps/mobile/` | Yes |
| Papers and ratings | Our Supabase project | **No** |
| Your development copy | Docker on your computer | **No** |

Pushing or pulling code never moves papers or ratings. Commands print which database they use: `Supabase (shared)` if you have a `jobs/.env` file, or `this computer` if you do not.

## Docker in two minutes

For working on the code without touching the shared database. We need Postgres with specific extensions. Docker runs one in a sealed box, so nobody has to install Postgres and everyone gets the same version.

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

## Set up a development copy

Without a `jobs/.env` file, everything runs on your own computer. You need:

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

## Run the app

You need [Node](https://nodejs.org) 22 or later. Docker is not needed: the app talks to the shared Supabase project, so ask the owner for an invite link.

```
cd apps/mobile
npm install
npx expo start
```

- **In a browser:** press `w`, then add `#invite=YOUR-CODE` to the address.
- **On your phone:** install Expo Go, scan the code in the terminal, and paste the invite when asked. Not tried on a real phone yet, so please report what breaks.

On a computer, `J` and `K` move between papers, `L` likes, `S` saves, and `Enter` opens.

## Run a rating round

For the owner of the Supabase project. `jobs/.env` holds the owner's connection line, so these commands act on the **shared** database. Run them from `jobs/`.

1. **Update the papers** before the round, not during it: `uv run florilegium daily`
2. **Create a link:** `uv run florilegium invite`. It works for 20 people and 30 days; change that with `--people` and `--days`. It prints two links, only once: one starts with the ratings, the other goes straight to the app. For a rating round, send the first.
3. **Send it** to your friends. Anyone with the link can join, so do not post it publicly.
4. **See the results** when everyone has finished: `uv run florilegium report`
5. **Close the round:** `uv run florilegium invite --close`. Nobody new can join, and ratings are kept.

The ranking passes if, among people who finished:

- more than half gave our ranking **at least 4 more** "would open" marks out of 20 than the newest-first list, and
- everyone gave our ranking **at least 8 of 20**.

**Back up the ratings** when the round ends (needs Docker). Keep the file private; this repository is public.

```
docker run --rm --env-file .env supabase/postgres:17.12.0.013 sh -c 'pg_dump "$DATABASE_URL" -n local' > data/ratings.sql
```

## Work on the code

| Path | What it holds |
|---|---|
| `supabase/migrations/0004_ranking.sql` | **The ranking:** interests, scoring, and choosing 20 cards. Later files replace some of its functions |
| `supabase/migrations/0005_public_blind_test.sql` | The functions the page may call |
| `supabase/migrations/0007_stay_in_memory.sql` | Newer versions of some ranking functions, made for the free plan |
| `supabase/migrations/0008_app.sql` | **The app's side of the database:** people, likes, saves, and the feed |
| `supabase/migrations/0009_one_pass.sql` | **The newest version of the ranking's search** and choosing 20 cards |
| `supabase/migrations/` (the rest) | Tables, indexes, and permissions |
| `supabase/functions/add-starts/` | Turns typed topics and arXiv links into starting points |
| `jobs/florilegium/ingest.py`, `arxiv.py` | Daily job and the arXiv request limit |
| `jobs/florilegium/classics.py`, `openalex.py` | Choosing classics |
| `jobs/florilegium/embed.py` | Turning text into vectors, so similar papers can be found |
| `web/` | The rating page: plain files, no build step |
| `apps/mobile/src/app/` | The app's screens. Each file is one screen |
| `apps/mobile/src/components/Feed.tsx`, `PaperCard.tsx` | **Scrolling** and the paper card |
| `apps/mobile/src/data/` | Talking to Supabase, shared state, and the queue of likes waiting to be sent |
| `apps/mobile/src/math/` | LaTeX as ordinary text for the feed, exact math for the paper page |
| `apps/mobile/src/flower/` | The flower each paper gets |

Run the tests from `jobs/`, with Docker running. They use a temporary database on your computer, never Supabase. The second line needs [Node](https://nodejs.org) 22 or later.

```
uv run pytest
node --test tests/*.test.js
uvx ruff check florilegium tests
```

And from `apps/mobile/`: `npm test` and `npm run typecheck`.

**To change the database,** add a new numbered file in `supabase/migrations/` and run `uv run florilegium migrate`. Never edit a file that has already run. The owner applies it to Supabase the same way.

**To change the page,** edit `web/` and open it with `python3 -m http.server 8030 -d ../web`. It talks to the real Supabase project, so join with a test name and tell the owner to remove it.

**To publish** the page and the app together: `sh web/publish.sh` from the main folder. If the app needs a new migration or function, the owner applies that first.

**To change the topic function,** edit it and run `npx supabase functions deploy add-starts --remote=jowlyzcfmfkrtmipsurf --use-api` from the main folder. Needs `npx supabase login` and access to the project.

1. Make a branch, change one thing, and run the tests.
2. If you change a decision or finish a step, update PROGRESS.md in the same branch.
3. Open a pull request.

Four rules to keep:

- **All arXiv requests go through `arxiv.py`.** arXiv allows one request every three seconds, and it can block us.
- **Watch the size.** The free database holds 500 MB. Run `florilegium size` after changing what we store.
- **Never commit** the database password, ratings, or database files. The key in `web/api.js` and `apps/mobile/src/data/api.ts` is the exception: it is meant to be public.
- **New tables start closed.** Grant only what the page or app needs, and add a test for what must stay private.

## If something goes wrong

| You see | Do this |
|---|---|
| The page says the invite link is not valid | It expired, is full, or was closed. Create a new one with `florilegium invite` |
| The app says how many papers are left to rate | That person is in the middle of the blind test. The feed opens when they finish |
| The page says "Anonymous sign-ins are disabled" | Turn them on in Supabase: Authentication, Sign In / Providers |
| `password authentication failed` | The password in `jobs/.env` is wrong. The owner can reset it in Supabase's database settings |
| `Cannot connect to the Docker daemon` | Open Docker Desktop and wait until it says it is running |
| `connection refused` on port 54329 | `docker compose up -d`, then wait for `healthy` |
| `relation "papers" does not exist` | `uv run florilegium migrate` |
| `duplicate key` while loading `papers.dump` | The tables already have papers, so you can skip this step |
| `STOPPED: OpenAlex's free daily budget is used up` | Wait for the time shown and run it again. Finished pages are saved |
| `ALERT: No new papers since...` | Normal around holidays. Otherwise check [arXiv's status](https://status.arxiv.org) |

To look inside the database: `docker exec -it florilegium-db psql -U postgres`

## Credits

Thank you to arXiv for use of its open access interoperability. This project is not endorsed by arXiv. Citation counts come from [OpenAlex](https://openalex.org). Code is under the [MIT license](LICENSE). The app's reading font combines [STIX Two Text and STIX Two Math](https://github.com/stipub/stixfonts), under the [SIL Open Font License](apps/mobile/assets/fonts/LICENSE.txt).
