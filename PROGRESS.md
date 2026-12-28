# Progress

What we have built, what comes next, and every change from [DESIGN.md](DESIGN.md) with its reason. Setup and commands are in [README.md](README.md). Last updated December 27, 2026.

## Right now

**Two things run side by side: friends rate papers, and we build the app.** The design puts the app after the ratings. We overlap them because the app uses the same ranking and calibration, so a change to the ranking reaches both.

- **Rating page:** live at https://finis-africae.github.io/florilegium/ with an invite link. Two people have finished
- **App:** the scrolling feed is live at https://finis-africae.github.io/florilegium/app/ with the same invite link. Finishing the ratings opens it, already set up

Next, in this order:

1. [ ] Try it on a real iPhone and a real Android phone, in the browser and with Expo Go
2. [ ] Google and GitHub sign-in, so an account survives a lost phone or a cleared browser
3. [ ] Run the daily job on GitHub Actions, so the feed has new papers without anyone running a command
4. [ ] Collect ratings, then apply the rule in section 7.5: keep the ranking, or tune it

## Roadmap

### Milestone 0: feed test (collecting ratings)

Done:

- [x] Recent papers: 85,685 from the last 60 days, straight from arXiv in 5.5 minutes and 103 requests
- [x] Classics: 18,383. 129 of 149 categories have all 130; the rest are small fields such as `cs.GL` (18)
- [x] Embeddings for every paper, matching Supabase's own model
- [x] Daily job, safe to repeat: re-reading 16,182 real records changed nothing
- [x] Ranking (section 7), in the database
- [x] Shared Supabase project: 352 MB of the free 500
- [x] Blind rating page on GitHub Pages, no installation needed
- [x] Papers as a [download](https://github.com/Finis-Africae/florilegium/releases/tag/papers-2026-12-27) for developers
- [x] Tests

To do: collect ratings and decide, then clean up:

- [ ] Close the invites (`florilegium invite --close`) and back up the ratings
- [ ] New migration that drops the test's tables and functions. First move `local.invites`, which the app also uses, and take the blind test out of `join_app`, `my_profile`, and `warm_up`
- [ ] Remove the rating page from `web/` and move the app to the main address

### Milestone 1: scroll (now)

Done:

- [x] Expo app in `apps/mobile`. The web version is tested; the iPhone and Android versions build but have not run on a phone
- [x] Setup: fields, papers to tap, topics, slider. Every step is saved, and all but the first can be skipped
- [x] Endless feed that asks for more papers eight cards before the end
- [x] Slider, "Not interested", "I already know this one", and a reason on every card
- [x] `feed` and tables for likes, saves, and seen papers
- [x] Plain-language descriptions for all 149 categories. **Each one still needs a check by someone who knows the field**
- [x] LaTeX as ordinary text in the feed, exact math on the paper page
- [x] Finishing the ratings opens a feed that is already calibrated

To do:

- [ ] **Run the daily job on GitHub Actions.** Until then someone runs `florilegium daily` by hand. It also stops Supabase from pausing the project after a week without activity. The database password goes in GitHub's secret storage
- [ ] Run the tests on GitHub for every pull request
- [ ] Google and GitHub sign-in, linked to the anonymous account people already have
- [ ] Single-use invites (section 10)
- [ ] Smooth on a real iPhone and a real Android phone
- [ ] A non-scientist finishes setup without help

### Milestone 2: keep and read

- [x] Likes, saves, and sharing. The Library lists saved and liked papers
- [x] Likes and saves made offline are sent later, and papers already loaded can be read offline
- [ ] Library: reading status and filters
- [ ] Downloads and offline PDFs
- [ ] Search. The word index exists. Search by meaning needs the model in an Edge Function, as in `add-starts`
- [ ] "Search all of arXiv" and importing a paper, through the shared request lock. `add-starts` already does both steps for one paper
- [x] Never delete a paper someone liked or saved: the daily job and the classics refresh move it to the `kept` layer

### Milestone 3: talk

- [ ] Profiles, posts, reposts, Activity, reports, blocking, account deletion, and privacy tests with two accounts

### Milestone 4: friends beta

- [ ] Shared builds, web version, weekly private backups, and alerts
- [ ] Refresh classics every three months (`florilegium classics`)

### Any time

- [ ] Licenses for classics: `florilegium daily --licenses N`, about 1,100 an hour. Needed before using figures or full text
- [ ] Try a science-specific embedding model if ratings are poor (section 14)

## What happened, in order

All on December 27, 2026.

1. **Reviewed the design** against the live services and found seven problems, fixed below.
2. **Loaded recent papers.** Planned to take classics from a Kaggle file, then found arXiv returns 1,000 papers per request by POST and dropped Kaggle.
3. **Embedded the recent papers** in 24 minutes. The newest PyTorch does not run on macOS 14, so we use Apple's MLX there and Supabase's own file elsewhere.
4. **Loaded classics.** The first attempt used up OpenAlex's free day without saving anything. Runs now stay under the limit and save every page.
5. **Cut storage** from a projected 407 MB to 356 MB on a laptop.
6. **Built a local rating page.** The first person rated 40 papers: ours 16 of 20, newest-first 19 of 20.
7. **Moved to Supabase**, because testers are not in one place. At first friends ran the page themselves with a limited database password.
8. **Replaced that with a public page**, because asking people to install tools costs ratings, and it is how the app will work anyway. The ranking moved from Python into the database. Both versions gave the same 20 cards in the same order for 120 of 120 simulated people before the Python one was removed.
9. **Tested it live and fixed the speed.** Choosing cards went from 48 seconds to 3 (see Speed).
10. **Made the rating page light only,** and fixed author names that showed raw LaTeX accents.
11. **Started the app while ratings come in:** database functions, setup, feed, paper page, and library.
12. **Put the app live and fixed the feed's speed there.** For someone with months of use, a batch went from 20 to 50 seconds down to 3 (see Speed).

## How it works

```
arXiv, OpenAlex --> jobs/ (Python) --> Supabase: papers, embeddings
                                          |  ranking.* functions choose the cards
                                          |  public functions (0005 test, 0008 app) are the only way in
                                          v
                    web/ (ratings) and apps/mobile (the app) --> the person's device
```

**How the feed learns.** Each request rebuilds the person's interests from their current likes, saves, and starting points, then calls `ranking.batch`, the same function the blind test uses. The app collects actions (seen, liked, saved, and so on), keeps them on the device, and sends them in batches, always before asking for more papers. Sending the same batch twice changes nothing.

**Who can do what.** The key in `web/api.js` and `apps/mobile/src/data/api.ts` is public on purpose. What protects the data:

- With the key alone, anyone can read the category list. Nothing else.
- With the key and an anonymous sign-in, a person can call the functions listed in migrations 0005 and 0008, which only touch their own rows. Without an invite they get an error.
- `local` (ratings), `ranking`, and `app` (internal helpers) cannot be reached through the public API.
- Every table in `public` has row-level security **and** no permissions unless a migration grants them.
- Invite codes are stored only as hashes. Each one limits how many people can join, and until when.
- Nothing sent to the page says which list a paper came from.
- The owner's database password is only in `jobs/.env`, which Git ignores.

**Checked on December 27, 2026.** Acting as a stranger inside the database, 76 of 76 attempts to read, change, delete, or skip the invite were blocked. So were all attempts through the public API with a real anonymous account. Supabase's own check (`npx supabase db advisors --remote=<project>`) shows no errors. Its warnings say that signed-in people can call our test and app functions, which is intended. The app's functions and tables passed the same live check, and `jobs/tests/test_app.py` repeats it for every change.

## Storage

Measured on our Supabase project, December 27, 2026. Its own files count toward the free 500 MB, which the design did not include.

| | MB |
|---|---|
| 104,068 papers with search and embeddings | 324 |
| Supabase itself | 28 |
| **Total** | **352** |
| Wear from daily adding and removing (5% after 60 simulated days) | +15 |
| **Expected in steady use** | **about 367** |

- People's activity adds about 0.2 MB for every 1,000 papers scrolled past. For new papers it disappears when they expire after 60 days; for classics it stays.
- Our limit is 400. At 500 Supabase stops accepting writes.
- Above 400, the daily job shortens the recent window by 5 days per run (never below 30) and fails on purpose, so GitHub emails us.
- A 45-day window would free about 60 MB.
- **Never run `VACUUM FULL papers` on the hosted project.** Its temporary copy took us to 561 MB locally. Plain `VACUUM` is safe.

## Speed

Measured through the live page on the free plan:

| Step | Time |
|---|---|
| Papers to tap | 0.5 s |
| Adding a topic or an arXiv link | about 1 s |
| Choosing 40 cards | 2 to 3 s; 10 s when three people start together; up to 20 s after a quiet period |
| Saving a rating | 0.2 s |

**The free plan has 500 MB of memory, and that is the limit that matters.** The papers table (160 MB) does not fit, and reading it made the first live test take 48 seconds and the second one fail. Migration 0007 fixed that:

- The ranking reads only `embeddings` and small indexes. A test fails if it ever goes back to the papers table.
- The fixed sample of 2,000 papers is stored, not rebuilt for each person.
- The page calls `warm_up` while people tap papers.
- If a connection drops, the database keeps working and the page picks up the result.

**The app's feed**, measured on Supabase with real accounts:

| Situation | Before | Now |
|---|---|---|
| Next 20 papers, new person | 3.7 s | 1.4 s |
| Three new people at once | 10.5 s | 2 s |
| Someone with 5,000 seen papers and 300 likes | 30 to 49 s | 3 s |
| First request after a quiet period | 6 s | 2 to 6 s |

The app asks eight cards before the end, so people do not see these waits. Migrations 0008 and 0009 did it, with identical results for 60 of 60 simulated people:

- Seen papers are looked up in a hash table, not compared one by one.
- One pass over all papers serves every interest. Before, it took up to 24.
- The sample of 2,000 papers is read from its table. Passing it to a function costs 35 ms on Supabase and 2 ms on a laptop, and it happened for every like.

If many more people join: prepare the next batch in advance.

## Changes from the design

| Section | Design | Now | Why |
|---|---|---|---|
| 5 | About 80,000 recent papers | 85,685 | arXiv is growing |
| 6.1 | "First announced" date | First submission date | arXiv does not publish the announcement date |
| 6.1 | Withdrawn status, no method given | The latest version has no files | Authors also write "withdrawn" about single claims |
| 6.1 | License stored from day one | Yes for new papers; classics get it later, with `daily --licenses N` | arXiv's bulk lookup by ID omits licenses. One at a time, 20,000 take 17 hours |
| 6.2 | Subjects from OpenAlex | OpenAlex over-collects, then we balance by arXiv category | Their subjects do not match arXiv's categories |
| 6.2 | "Period" undefined | To 1999, then five-year blocks; classics are at least 2 years old | |
| 6.3 | English word search | Same, without bare numbers and links | 27% smaller index |
| 7.1 | Learns from likes and saves | Every positive action in 7.2 | The two sections disagreed |
| 7.1 | "Close enough" undefined | Closer than 99% of a fixed sample of 2,000 papers | Adapts to each field; a fixed cutoff would not |
| 7.1 | A 13th interest, undefined | The two most similar merge | |
| 7.2 | "Not interested" weighs -3 | Feeds only the rejection penalty | It counted twice, and negative weights break an average |
| 7.3 | Rejection penalty by rank | By real similarity, against the same sample | By rank, some paper always got the full penalty |
| 7.3 | Candidates per interest, undefined | 200 recent, 100 classics | |
| 7.3 | "Near-duplicate" undefined | Similarity of 0.95 or more | Closer than 99% of papers are to their nearest neighbor |
| 7.3 | Each interest's share | At least one card per batch | Keeps small interests visible |
| 3.5 | Classics per 20 | Includes the "something different" cards | Otherwise the totals pass 20 |
| 7.2 | Weights add up | A paper counts once, by the strongest action, and only the 150 strongest papers count | Otherwise one liked, saved, and opened paper outweighs three liked ones, and long-time users would wait longer |
| 7.5 | "Clearly more" | At least 4 more of 20, for over half of testers | Set before anyone rated |
| 7.5 | Two answers | Adds "I already know this one" | A known classic is not a bad pick |
| 7, 11 | Ranking in a server function | In the database, as SQL functions | Next to the data, so nothing large travels, and there is only one copy of the rules |
| 7.5 | Each friend gets a list | A public page with an invite link | Testers are not in one place |
| 10, 11 | Likes and saves go straight to the tables; `redeem-invite`, `update-interests` | Everything goes through functions: `join_app`, `change_profile`, `record_actions`, `feed` | One place to check permissions, and one request for many actions |
| 10 | `events` has a row per event, reduced after 90 days | One row per person, paper, and kind | Small from the start, so nothing to clean up |
| 10 | An `interests` table | Calculated for each batch | It takes half a second at most and can never be out of date |
| 9 | Unicode text in the feed | Also real italics, and raised and lowered text on the web | Easier to read. Phones cannot shift text inside a paragraph, so they use Unicode's small characters |
| 3.1 | Five tabs | Three: Feed, Library, You | Search and Activity come with their milestones |
| 3.2 | Sign in with Google or GitHub | Anonymous account with an invite, for now | Same as the rating page. Real sign-in can be linked to it later |
| 10 | Row-level security on every table | Also no permissions by default | Supabase opens new tables to the public API; now one mistake is not enough to expose data |
| 10 | Full author list | First 10, plus the total | Some papers have hundreds |
| 10 | Model name on every embedding | A number | Fits ten rows per page instead of nine |

## Decisions

- **arXiv is the only source of papers.** Its limit is one request every three seconds for all our machines together, so speed comes from bigger requests: 1,300 changed records each, or 1,000 papers by ID when sent by POST. Every request takes a lock stored in the database.
- **OpenAlex only supplies citation counts.** Without a key it allows 1,000 requests a day, shared by everyone on the same network. A run uses about 880. Do not run it twice in a day from an empty cache.
- **The ranking exists once**, in `supabase/migrations/0004_ranking.sql`, with some functions replaced in `0007`, `0008`, and `0009`. To change it, add a migration that replaces the function. Its random choices come from a seed, so any batch can be reproduced.
- **No PyTorch.** Apple computers use MLX (59 papers a second on an M1); everything else uses Supabase's model file (about 10 a second).
- **The local database is Supabase's own Postgres image**, so sizes and behavior match.
- **`jobs/.env` decides the database.** With it, commands use Supabase; without it, Docker. Tests always use Docker.
- **Applied migrations are never edited.** They are recorded where Supabase's command line looks, so it can take over.
- **People take the test without an account.** An anonymous sign-in lives in their browser, so they must return in the same one.
- **An invite code is required**, because the repository and the page are public. Otherwise strangers could skew the results or fill the database.
- **The rating page is static files with no build step.** `web/publish.sh` copies them to the `gh-pages` branch, next to a fresh build of the app.
- **The feed is one continuous list, not one paper per screen.** Abstracts are long, and expanding one inside a fixed page would need a second scroll inside the first.
- **One light look, no dark mode.** Ink on white; color comes only from the eight subject groups.
- **Every paper gets a flower,** drawn from its ID: color is the subject group, form is the category, and a second ring of petals means a classic. No image files and no AI.
- **The blind test comes before the feed** for anyone who started it. Seeing its papers in the feed would spoil the ratings.
- **The blind test keeps arXiv's own category names,** so nothing changes for people in the middle of it. The app uses the plain ones.
- **No Supabase library in the app.** Seventy lines of our own share the session with the rating page. Google and GitHub sign-in may change this.
- **Our own font files:** STIX Two Text with the math signs it lacks taken from STIX Two Math, 100 KB each. `assets/fonts/build.py` makes them.
- **Ready-made papers are a GitHub Release, not Git LFS.** Releases have no download limit; free LFS would stop at about 48 downloads a month.
- **The decision rule was set before anyone rated.** We considered asking people to be choosier after the first result and left the page as it is.

## Known weaknesses

- **An account lives only in one browser.** Clearing its data loses it, and Safari on iPhones may do that after a week without a visit. Adding the page to the home screen starts a separate, empty account. Real sign-in fixes all of this.
- Someone who opens the app first and rates papers later may meet papers they have already seen. For the rating round, send the rating link.
- About 1 formula in 100 appears as LaTeX source in the feed. The paper page draws most of those.
- On phones, a raised character with no small form in Unicode appears after a `^`.
- The "at least 4 more of 20" rule cannot be met by someone who would open 17 or more of the newest-first papers. The first tester did. Read the results with that in mind.
- The first tester used the earlier ranking code, with different random choices for 3 of the 20 cards. The rules were the same.
- Short typed topics are matched loosely. "Epigenetic memory" found a good paper on transcriptional memory, but also one about photo memories.
- About 1 in 20 unrelated papers loses a little score when something is rejected, because the penalty starts at the closest 5%.
- OpenAlex sometimes credits citations to the wrong paper, so a few classics may look odd.
- Old classics may show their age in the text, which weakens the blind test slightly.

## Traps we already fell into

- Never run `supabase config push`. It would replace the hosted settings with defaults.
- Expo Router rewrites the address as soon as it starts, so read an invite from the link before that (`src/data/invite.ts`).
- Browsers forget the scroll position of a hidden screen. On the web, covered screens stay laid out underneath (`src/components/Screen.tsx`).
- Expo does not carry fonts named inside CSS files, so KaTeX's are copied to `public/katex/`.
- `<> all (array)` compares every row with the whole list. Use `not in (select unnest(...))` for long lists.
- Passing a large array to a Postgres function is slow on Supabase. Read it from a table inside the function.
- To time a change on Supabase without keeping it, create the functions in a transaction and roll it back.
- Time things on Supabase, not on a laptop. The same search took 0.1 seconds here and 48 there.
- Supabase gives the public API full permissions on new tables. Migration 0006 turned that off; keep it off.
- Logins in Postgres belong to the whole server, not one database. Tests that change them must take turns.
- Rewriting rows leaves dead space that never shrinks by itself. Write each row once.
- "Withdrawn" in a comment does not mean the paper is withdrawn. A last version with no files does.
