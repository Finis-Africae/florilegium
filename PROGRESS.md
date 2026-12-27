# Progress

What we have built, what comes next, and every change from [DESIGN.md](DESIGN.md) with its reason. Setup and commands are in [README.md](README.md). Last updated December 27, 2026.

## Right now

**Milestone 0 is built. We are about to collect ratings.** Papers and ratings live in our Supabase project, and people take the blind test at https://finis-africae.github.io/florilegium/ with an invite link.

Waiting for, in this order:

1. [x] Turn on anonymous sign-ins in Supabase
2. [x] Deploy the topic function (`add-starts`)
3. [x] Take the live test from start to finish, with a topic and an arXiv link
4. [x] Create the invite link: 20 people, until January 26, 2027. Only its hash is stored, so ask the owner for it
5. [ ] Collect ratings. One person has finished
6. [ ] Decide with the rule in section 7.5: go to milestone 1, or tune the ranking and repeat

## Roadmap

### Milestone 0: feed test (now)

Done:

- [x] Recent papers: 85,685 from the last 60 days, straight from arXiv in 5.5 minutes and 103 requests
- [x] Classics: 18,383. 129 of 149 categories have all 130; the rest are small fields such as `cs.GL` (18)
- [x] Embeddings for every paper, matching Supabase's own model
- [x] Daily job, safe to repeat: re-reading 16,182 real records changed nothing
- [x] Ranking (section 7), in the database
- [x] Shared Supabase project: 352 MB of the free 500
- [x] Blind rating page on GitHub Pages, no installation needed
- [x] Papers as a [download](https://github.com/Finis-Africae/florilegium/releases/tag/papers-2026-12-27) for developers
- [x] Tests: 109 in Python, 6 in JavaScript

To do: the list above, then clean up:

- [ ] Close the invites (`florilegium invite --close`) and back up the ratings
- [ ] New migration that drops the `local` schema and the `test_*`, `join_test`, `build_test`, and `rate_card` functions
- [ ] Remove `web/`, the `gh-pages` branch, and the `add-starts` function, keeping `math.js` for the app

### Milestone 1: scroll

- [ ] **Run the daily job on GitHub Actions.** Until then someone runs `florilegium daily` by hand. It also stops Supabase from pausing the project after a week without activity. The database password goes in GitHub's secret storage
- [ ] Run the tests on GitHub for every pull request
- [ ] Expo app in `apps/mobile`, with Google and GitHub sign-in
- [ ] Real invites: single use, creating a profile (section 10). Turn anonymous sign-ins off
- [ ] Onboarding: fields, papers to tap, topics, slider. `test_picks` already chooses varied papers
- [ ] Plain-language descriptions for all 149 categories. `categories.json` still has arXiv's own technical ones
- [ ] `feed` function around `ranking.batch`, plus tables for likes, seen papers, and interests
- [ ] **Keep the feed fast on the free plan** (see Speed)
- [ ] Show LaTeX as Unicode in the feed, starting from `web/math.js`

### Milestone 2: keep and read

- [ ] Likes, saves, library, sharing, downloads, offline reading
- [ ] Search. The word index exists. Search by meaning needs the model in an Edge Function, as in `add-starts`
- [ ] "Search all of arXiv" and importing a paper, through the shared request lock. `add-starts` already does both steps for one paper
- [ ] Never delete a paper someone used: the `kept` layer exists, but nothing moves papers into it yet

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

## How it works

```
arXiv, OpenAlex --> jobs/ (Python) --> Supabase: papers, embeddings
                                          |  ranking.* functions choose the cards
                                          |  test_* functions, the only public way in
                                          v
                    web/ on GitHub Pages --> the person's browser
```

**Who can do what.** The key in `web/api.js` is public on purpose. What protects the data:

- With the key alone, anyone can read the category list. Nothing else.
- With the key and an anonymous sign-in, a person can call seven functions, which only touch their own rows. Without an invite they get an error.
- `local` (ratings) and `ranking` cannot be reached through the public API.
- Every table in `public` has row-level security **and** no permissions unless a migration grants them.
- Invite codes are stored only as hashes. Each one limits how many people can join, and until when.
- Nothing sent to the page says which list a paper came from.
- The owner's database password is only in `jobs/.env`, which Git ignores.

**Checked on December 27, 2026.** Acting as a stranger inside the database, 76 of 76 attempts to read, change, delete, or skip the invite were blocked. So were all attempts through the public API with a real anonymous account. Supabase's own check (`npx supabase db advisors --remote=<project>`) shows no errors. Its warnings say that signed-in people can call our test functions, which is intended.

## Storage

Measured on our Supabase project, December 27, 2026. Its own files count toward the free 500 MB, which the design did not include.

| | MB |
|---|---|
| 104,068 papers with search and embeddings | 324 |
| Supabase itself | 28 |
| **Total** | **352** |
| Wear from daily adding and removing (5% after 60 simulated days) | +15 |
| **Expected in steady use** | **about 367** |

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

Still to solve for the app's feed: several people at once. Ideas: prepare the next batch in advance, or search all of a person's interests in one pass.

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
| 7.5 | "Clearly more" | At least 4 more of 20, for over half of testers | Set before anyone rated |
| 7.5 | Two answers | Adds "I already know this one" | A known classic is not a bad pick |
| 7, 11 | Ranking in a server function | In the database, as SQL functions | Next to the data, so nothing large travels, and there is only one copy of the rules |
| 7.5 | Each friend gets a list | A public page with an invite link | Testers are not in one place |
| 10 | Row-level security on every table | Also no permissions by default | Supabase opens new tables to the public API; now one mistake is not enough to expose data |
| 10 | Full author list | First 10, plus the total | Some papers have hundreds |
| 10 | Model name on every embedding | A number | Fits ten rows per page instead of nine |

## Decisions

- **arXiv is the only source of papers.** Its limit is one request every three seconds for all our machines together, so speed comes from bigger requests: 1,300 changed records each, or 1,000 papers by ID when sent by POST. Every request takes a lock stored in the database.
- **OpenAlex only supplies citation counts.** Without a key it allows 1,000 requests a day, shared by everyone on the same network. A run uses about 880. Do not run it twice in a day from an empty cache.
- **The ranking exists once**, in `supabase/migrations/0004_ranking.sql`, with three functions replaced in `0007`. To change it, add a migration that replaces the function. Its random choices come from a seed, so any batch can be reproduced.
- **No PyTorch.** Apple computers use MLX (59 papers a second on an M1); everything else uses Supabase's model file (about 10 a second).
- **The local database is Supabase's own Postgres image**, so sizes and behavior match.
- **`jobs/.env` decides the database.** With it, commands use Supabase; without it, Docker. Tests always use Docker.
- **Applied migrations are never edited.** They are recorded where Supabase's command line looks, so it can take over.
- **People take the test without an account.** An anonymous sign-in lives in their browser, so they must return in the same one.
- **An invite code is required**, because the repository and the page are public. Otherwise strangers could skew the results or fill the database.
- **The page is static files with no build step.** `web/publish.sh` copies them to the `gh-pages` branch.
- **Ready-made papers are a GitHub Release, not Git LFS.** Releases have no download limit; free LFS would stop at about 48 downloads a month.
- **The decision rule was set before anyone rated.** We considered asking people to be choosier after the first result and left the page as it is.

## Known weaknesses

- The "at least 4 more of 20" rule cannot be met by someone who would open 17 or more of the newest-first papers. The first tester did. Read the results with that in mind.
- The first tester used the earlier ranking code, with different random choices for 3 of the 20 cards. The rules were the same.
- Short typed topics are matched loosely. "Epigenetic memory" found a good paper on transcriptional memory, but also one about photo memories.
- About 1 in 20 unrelated papers loses a little score when something is rejected, because the penalty starts at the closest 5%.
- OpenAlex sometimes credits citations to the wrong paper, so a few classics may look odd.
- Old classics may show their age in the text, which weakens the blind test slightly.

## Traps we already fell into

- Never run `supabase config push`. It would replace the hosted settings with defaults.
- Time things on Supabase, not on a laptop. The same search took 0.1 seconds here and 48 there.
- Supabase gives the public API full permissions on new tables. Migration 0006 turned that off; keep it off.
- Logins in Postgres belong to the whole server, not one database. Tests that change them must take turns.
- Rewriting rows leaves dead space that never shrinks by itself. Write each row once.
- "Withdrawn" in a comment does not mean the paper is withdrawn. A last version with no files does.
