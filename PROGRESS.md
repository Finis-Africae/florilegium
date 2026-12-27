# Progress

Where the build stands and every change from [DESIGN.md](DESIGN.md). Last updated December 27, 2026.

## Roadmap

| Milestone | Status |
|---|---|
| **0. Feed test** | **Built and loaded. Waiting for people's ratings** |
| 1. Scroll | Not started |
| 2. Keep and read | Not started |
| 3. Talk | Not started |
| 4. Friends beta | Not started |

### Milestone 0

- [x] Load the last 60 days from arXiv: 85,685 papers, 103 requests, 5.5 minutes
- [x] Load classics: 18,383 papers. 129 of 149 categories have all 130; the rest are small fields such as `cs.GL` (18)
- [x] Daily job: re-reading 16,182 real records changed nothing
- [x] `gte-small` embeddings for every paper, matching Supabase's own model file
- [x] Ranking (section 7) and blind rating page
- [x] Storage under 400 MB: 337 MB on Supabase
- [x] Supabase project with all papers, so friends can rate from anywhere
- [x] Tests: 71 in Python, 4 for math
- [ ] **Ratings from real people**, then the go or no-go decision. One person has finished; no decision until the group has

Later, not blocking: licenses for classics (`daily --licenses N`, about 1,100 an hour).

Next: schedule `florilegium daily` on GitHub Actions. Until then, run it by hand. It also keeps Supabase from pausing the project after a week without activity.

## Storage

Measured on our Supabase project, December 27, 2026. Its own files count toward the free 500 MB, which the design did not include.

| | MB |
|---|---|
| 104,068 papers with search and embeddings | 309 |
| Supabase itself | 28 |
| **Total** | **337** |
| Wear from daily adding and removing (5% after 60 simulated days) | +15 |
| **Expected in steady use** | **about 350** |

- Our limit is 400. At 500 Supabase stops accepting writes.
- Above 400, the daily job shortens the recent window by 5 days per run (never below 30) and fails on purpose, so GitHub emails us.
- A 45-day window would free about 60 MB.
- **Never run `VACUUM FULL papers` on the hosted project.** Its temporary copy took us to 561 MB locally. Plain `VACUUM` is safe.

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
| 10 | Full author list | First 10, plus the total | Some papers have hundreds |
| 10 | Model name on every embedding | A number | Fits ten rows per page instead of nine |

## Decisions

- **arXiv is the only source of papers.** We considered a Kaggle snapshot and dropped it. arXiv's limit is one request every three seconds for all our machines together, so speed comes from bigger requests: 1,300 changed records each, or 1,000 papers by ID when sent by POST.
- **OpenAlex only supplies citation counts.** Without a key it allows 1,000 requests a day, shared by everyone on the same network. A run uses about 880 and saves each page, so it can resume. Do not run it twice in a day from an empty cache.
- **No PyTorch.** Apple computers use MLX (59 papers a second on an M1); everything else uses Supabase's ONNX file (about 10 a second).
- **The local database is Supabase's own Postgres image**, so sizes are comparable.
- **Ready-made papers are a GitHub Release, not Git LFS.** Releases have no download limit; free LFS would stop at about 48 downloads a month.
- **The blind page hides** dates, arXiv IDs, reasons, and list names. Results appear only in `florilegium report`, which also counts new papers separately, because the newest-first list has no classics.

- **Supabase came early**, during milestone 0, because testers are not in one place.
- **Friends get a limited database login** (`tester`). It cannot delete, or read which list a paper came from. Its password is never in this repository. Remove it with the `local` tables when milestone 0 ends.
- **`jobs/.env` decides the database.** With it, commands use Supabase; without it, Docker. Tests always use Docker.
- **Migrations are recorded where Supabase's own command line looks**, so it can take over in milestone 1.

## Speed on the free plan

One similarity search over 85,685 papers takes about 0.6 seconds from Chicago, most of it transfer; the scan itself is 0.06. Building a test takes 8 to 12 seconds, or 15 with three people at once. Saving a rating takes 0.1. The app's feed will run inside Supabase, which avoids the transfer.

## Known weaknesses

- The "at least 4 more of 20" rule cannot be met by someone who would open 17 or more of the newest-first papers. The first tester did. **To settle before the group rates:** ask people to be choosy.
- Short typed topics are matched loosely. "Epigenetic memory" found a good paper on transcriptional memory, but also one about photo memories.
- OpenAlex sometimes credits citations to the wrong paper, so a few classics may look odd.
- Very old classics may show their age in the text, which weakens the blind test slightly.

## Run it

Setup, the first rating round, and a map of the code are in [README.md](README.md).
