# Florilegium: design document

- **Status:** draft 3, December 27, 2026
- **Owners:** Jorge and a friend (accounts and hosting owner to be decided)

## 1. Summary

Florilegium is a mobile app for doomscrolling arXiv. You choose what you are curious about and get an endless feed of papers, each shown as a title and its original abstract. The feed learns from what you like and save, and a slider lets you lean toward new papers or toward classics you may have missed.

You can download papers and read them offline, write reviews as long as you want, discuss them with others, and repost papers to your profile.

A *florilegium* was a medieval collection of the best passages from many books, gathered by a reader to keep and share. That is what each person builds here.

The first version is for a small group of friends. It is open source and must cost nothing to run as a demo.

## 2. Goals and limits

### Goals for version 1

- A feed good enough that we open the app without being reminded.
- All arXiv categories, explained so that someone with no background can choose.
- Personalization that works in the first session and visibly improves with use.
- Likes, saves, downloads, search, sharing, reposts, reviews, and conversations.
- Room to add AI-generated content later without redesigning the app.

### Not in version 1

- Sources other than arXiv.
- AI-generated text or images. Only the structure for them is included.
- Highlighting or annotating PDFs.
- Direct messages, push notifications, or following people. Everyone sees everyone.
- A public app store launch.

### Rules that shape every decision

1. **No bill before the demo works.** Every service must have a free tier that fits, and nothing may start charging automatically.
2. **We never host PDFs.** arXiv's terms allow apps that help people discover papers, but not [serving the papers from our own servers](https://info.arxiv.org/help/api/tou.html) without permission. Phones download directly from arXiv.
3. **No lock-in.** Anyone can run the whole system on a laptop from the repository.

## 3. User experience

### 3.1 Map of the app

```mermaid
flowchart TB
    subgraph start["First visit"]
        direction LR
        A["Sign in and<br/>enter invite code"] --> B["Choose fields<br/>in plain language"] --> C["Tap papers that<br/>look interesting"] --> D["Set new or<br/>classic slider"]
    end
    start --> F["Feed"]
    F --> P["Paper page"]
    S["Search"] --> P
    L["Library"] --> P
    V["Activity"] --> P
    P --> R["Offline reader"]
    P --> W["Write a review<br/>or reply"]
    P --> X["Repost to profile"]
    W --> V
    X --> V
    V --> O["Profiles"]
```

The bottom bar has five tabs: Feed, Search, Activity, Library, and Profile.

### 3.2 Onboarding

1. **Sign in** with Google or GitHub and enter an invite code.
2. **Choose fields.** Show arXiv's eight subject groups first, then the categories inside each one. No code such as `cond-mat.str-el` appears without a plain-language explanation. "I don't know, surprise me" is always an option.
3. **Tap a few papers.** Show about 12 varied papers from the chosen fields and ask for at least three. This step matters most: "quantum physics" is too broad to describe a person, but three papers are not.
4. **Optional:** type a topic ("epigenetic memory") or paste arXiv links to favorite papers.
5. **Set the slider** between new papers and classics.

The whole flow should take under two minutes, and every step except sign-in can be skipped.

### 3.3 Explaining the categories

arXiv lists [155 categories](https://arxiv.org/category_taxonomy). Six are duplicate names for the same subject (for example, `math.IT` and `cs.IT`), and the app shows each pair once.

Each entry in `categories.json` has a friendly name, one sentence without jargon, and a question the field tries to answer:

| arXiv code | Friendly name | In plain words | A question it asks |
|---|---|---|---|
| `quant-ph` | Quantum physics | How nature behaves at the scale of atoms and light, and how to build computers from it | Can a quantum computer beat an ordinary one? |
| `cond-mat.stat-mech` | Physics of crowds of particles | How the behavior of huge numbers of particles adds up to heat, pressure, and sudden changes | Why does water freeze all at once? |
| `cond-mat.str-el` | Materials where electrons cooperate | Solids whose electrons cannot be understood one at a time | Why do some materials turn magnetic? |
| `physics.bio-ph` | Physics of living things | Using physics to explain cells, tissues, and organisms | How does a cell sense direction? |
| `q-bio.MN` | Gene and molecule networks | How genes and proteins switch each other on and off | How does a cell remember what type it is? |
| `math.CO` | Counting and arranging | Patterns in finite things such as networks, codes, and puzzles | How many ways can this be arranged? |
| `cs.LG` | Machine learning | Programs that learn from examples | Why do larger models learn better? |
| `astro-ph.CO` | The universe as a whole | How the universe began, grew, and might end | What is dark matter? |
| `econ.TH` | Economic theory | Mathematical models of choices, markets, and incentives | How should an auction be designed? |
| `stat.ME` | Statistical methods | How to draw reliable conclusions from data | Did the treatment cause the change? |

A person who knows the field should review each description. This is a good first contribution for new open source contributors.

### 3.4 The paper card

- Title, first three authors, friendly category name, and date.
- The abstract, cut off after about eight lines. Tap to expand.
- **Actions:** like, save, repost, discuss, share.
- **In the "more" menu:** "Not interested" and "I already know this one".
- **Why it is here:** "Similar to a paper you liked", "A classic in quantum physics", or "Something different".
- **Friends:** "Ana liked this" or "Two people reviewed this". This never changes the ranking.

"I already know this one" matters for classics. A physicist who has read a famous paper should stop seeing it, but the app should still learn that they like that subject.

### 3.5 New or classic

A five-position slider sits at the top of the feed. It sets how many cards out of every 20 are classics:

| Position | Mostly new | Lean new (default) | Balanced | Lean classic | Mostly classics |
|---|---|---|---|---|---|
| Classics per 20 cards | 2 | 5 | 8 | 12 | 17 |

The change applies to the next batch of cards, not to those already on screen.

### 3.6 Reading and downloading

- **Download** fetches the PDF straight from arXiv to the phone, with visible progress.
- Downloaded papers open in the app without a connection. The app remembers the last page read.
- The Library works offline too, because saved titles and abstracts are stored on the phone.
- Likes, saves, and draft reviews made offline are sent when the connection returns.
- If a newer version of a downloaded paper appears, the app offers it but never replaces the old file silently.
- Settings show how much space downloads use and let you remove them. Downloads are excluded from phone backups because they can be fetched again.
- There is no "download everything" button, and the app never downloads a PDF the user did not ask for.

```mermaid
flowchart TB
    N["Not downloaded"] -->|"tap Download"| D["Downloading"]
    D -->|"file complete"| P["On the phone,<br/>works offline"]
    D -->|"connection lost"| F["Failed"]
    F -->|"retry"| D
    P -->|"new arXiv version"| U["Update offered"]
    U -->|"accept"| D
    U -->|"keep current"| P
    P -->|"remove"| N
```

### 3.7 Library

Each saved paper has a status, as on Goodreads: **want to read**, **reading**, or **read**. The Library can be filtered by status, by downloaded papers, and by text.

### 3.8 Reviews, conversations, and reposts

Everything a person writes about a paper is a post. There are three kinds:

| Kind | What it is | Where it appears |
|---|---|---|
| Comment | A quick remark or question | Paper page, Activity |
| Review | A long piece with an optional title, Markdown, math, and saved drafts | Paper page, author's profile, Activity |
| Repost | "Look at this", with an optional note | Author's profile, Activity |

People can reply to any post, and replies can continue as long as the conversation does. On a phone, deep nesting is hard to read, so replies appear in a single thread with "replying to Ana" links.

There is no length target for reviews. A high technical limit (50,000 characters) exists only to prevent abuse.

### 3.9 Saves and reposts are different

A save means "I want this". A repost means "you should see this". Saving a paper to read later is not a recommendation, so the two stay separate:

- Saves are private by default. Any save can be made public, and a setting makes all future saves public.
- Public saves appear in a "Shelf" tab on the profile.
- Reposts appear at the top of the profile and in Activity.

### 3.10 Activity

A simple list, newest first, of everyone's reviews, comments, and reposts. Likes stay on the cards.

This screen is needed because friends do not influence the feed. Without it, a review of a paper outside your interests would never reach you.

### 3.11 Who can see what

| Information | Who sees it |
|---|---|
| Name, bio, interests, posts, reposts | All members |
| Likes | All members, unless hidden in settings |
| Saves and reading status | Only you, unless you make a save public |
| Searches, downloads, "not interested", "already know" | Only you |

"Members" means people with an invite. Nothing is visible to the open web in version 1.

## 4. System overview

```mermaid
flowchart TB
    AX["arXiv<br/>titles, abstracts, licenses"]
    OA["OpenAlex<br/>citation counts"]
    PDF["arXiv PDFs"]
    subgraph jobs["Scheduled jobs on GitHub Actions"]
        D["Daily<br/>new papers"]
        Q["Quarterly<br/>refresh classics"]
    end
    subgraph back["Supabase"]
        DB[("Postgres<br/>papers, people, posts")]
        E["Server functions<br/>feed, search, import"]
        AU["Sign-in"]
    end
    subgraph client["App made with Expo"]
        UI["Screens<br/>iOS, Android, web"]
        LOC[("On the phone<br/>library and PDFs")]
    end
    AX --> D
    AX --> Q
    OA --> Q
    D --> DB
    Q --> DB
    AX -->|"live search"| E
    DB <--> E
    E <--> UI
    DB <-->|"likes, saves, posts"| UI
    AU <--> UI
    UI <--> LOC
    PDF -->|"direct download,<br/>never through our server"| LOC
```

### Technology choices

| Part | Choice | Why |
|---|---|---|
| App | React Native with Expo, TypeScript | One codebase for iOS, Android, and web |
| On the phone | SQLite and the file system | Offline library and PDFs |
| Backend | Supabase | Postgres, sign-in, and functions together; open source and can be self-hosted |
| Similarity search | pgvector, inside Postgres | No extra service |
| Scheduled jobs | Python on GitHub Actions | Free for public repositories |
| Text embeddings | `gte-small`, 384 numbers per paper | Runs both in the Python job and inside Supabase |

**Why the embedding model matters.** An embedding turns text into a list of numbers so that similar papers sit close together. Papers, search queries, and typed topics must all go through the *same* model. `gte-small` is the only one [built into Supabase's functions](https://supabase.com/docs/guides/ai/quickstarts/generate-text-embeddings), so it avoids paying for a separate server. Its limits are English only and roughly the first 512 tokens, which covers most abstracts. Milestone 0 tests whether it is good enough.

## 5. Which papers we store

arXiv held about [3.3 million papers](https://arxiv.org/stats/monthly_submissions) in December 2026, and a single month recently brought in more than [40,000](https://blog.arxiv.org/2026/10/01/updated-rate-limit-policy/). Supabase's free tier allows [500 MB](https://supabase.com/pricing). We cannot store everything, so "all categories" works in three layers:

| Layer | What it holds | Size |
|---|---|---|
| Recent | Every new paper from all categories for the last 60 days | Up to about 80,000 |
| Classics | Highly cited papers, balanced across categories | About 20,000 |
| Everything else | Not stored. Found through live arXiv search and imported when opened | 0 until used |

### Measured storage

We loaded 100,000 papers into Postgres 16 with pgvector, using text assembled from about 2,400 real arXiv abstracts:

| Design | Papers and text search | Embeddings | Total |
|---|---|---|---|
| Draft 1: 768 numbers, with vector index | 218 MB | 355 MB | **573 MB, does not fit** |
| Draft 2: 384 numbers, no vector index | 219 MB | 80 MB | **299 MB, fits** |

Without a vector index, comparing one interest against all 100,000 papers took about 40 to 70 ms on one processor core. The free tier's shared processor may be slower, so feeds are prepared in batches. Skipping the index also gives exact results when filtering out papers already seen, which approximate indexes handle poorly.

### Life of a stored paper

```mermaid
stateDiagram-v2
    [*] --> Recent: announced on arXiv
    [*] --> Classic: chosen by citations
    [*] --> Kept: imported from search
    Recent --> Kept: someone likes, saves,<br/>posts, or downloads
    Recent --> Classic: enters the classics list
    Recent --> Removed: 60 days with no activity
    Classic --> Kept: leaves the list, but was used
    Classic --> Removed: leaves the list, never used
    Removed --> Kept: found again in search
```

A paper that anyone has interacted with is never deleted. If the database passes 400 MB, the job shortens the recent window and alerts the owners.

## 6. Getting papers

### 6.1 Daily job

```mermaid
flowchart TB
    A["Start after arXiv's<br/>daily announcement"] --> B["Request records changed<br/>since the last success"]
    B --> C{"Already<br/>stored?"}
    C -->|yes| D["Update text, version,<br/>and withdrawn status"]
    C -->|no| E{"First announced in<br/>the last 60 days?"}
    E -->|no| F["Skip: old paper<br/>with a small edit"]
    E -->|yes| G["Add paper"]
    D --> H{"Title or abstract<br/>changed?"}
    H -->|no| J
    H -->|yes| I["Compute embedding"]
    G --> I
    I --> J["Remove expired papers"]
    J --> K["Check size and counts"]
    K --> L["Record success,<br/>or alert owners"]
```

Rules for this job:

- **Rate limit:** at most one request every three seconds and one connection at a time. arXiv applies this to [all our machines together](https://info.arxiv.org/help/api/tou.html), so the daily job and live search share one lock stored in the database.
- **Identity:** use the arXiv ID without its version. Store the version separately.
- **Safe to repeat:** running the job twice gives the same result. The saved position advances only after a complete success.
- **License:** store each paper's license from day one. Any future use of figures or full text depends on it.
- **Quiet days:** arXiv does not announce papers every day. Zero new papers is normal on some days and an alert after three days.
- **First load:** run once from a laptop or free notebook, since embedding 100,000 abstracts may take too long for a scheduled job.

### 6.2 Choosing classics

arXiv does not provide citation counts. [OpenAlex](https://help.openalex.org/access/pricing/) does, as free public-domain data with a daily API allowance.

1. For each publication year and subject, request the most cited works that have an arXiv copy.
2. Match them to arXiv IDs and fetch their details from arXiv.
3. Rank papers **within the same category and period**. Otherwise machine learning would crowd out every other subject.
4. Keep roughly 130 per category, adjusted for small categories.
5. Repeat every three months.

Two limits to be honest about: arXiv began in 1991, so older landmarks are missing, and citations measure influence rather than quality.

### 6.3 Search

1. Search stored papers by words and by meaning, then merge both rankings.
2. Offer "Search all of arXiv", which uses arXiv's own search through our server with caching.
3. Opening one of those results imports the paper, so it can be liked, saved, and discussed.

Pasting an arXiv link or ID goes straight to the paper.

## 7. The recommendation system

### 7.1 Describing a person

One average per person fails for anyone with two interests, because the midpoint between quantum computing and biophysics may be close to neither. Each person has **up to 12 interests**, each with its own vector:

- Each starting paper, topic, or group of similar choices creates an interest.
- A liked or saved paper joins the closest interest, if it is close enough.
- Otherwise it starts a new one.
- An interest is the weighted average of its papers. Older signals count half as much after 60 days.

Interests are **recalculated from current likes and saves**, not nudged step by step. Unliking a paper therefore truly undoes its effect, and changing the embedding model later only requires a recalculation.

### 7.2 What the app learns from

| Action | Starting weight |
|---|---|
| Save, repost, or review | 3 |
| Like, download, or share | 2 |
| Open the paper page, or "I already know this" | 1 |
| Expand the abstract | 0.5 |
| Not interested | -3 |

These are guesses to tune in testing. Scrolling past a paper is recorded but has no effect. A critical review still counts as interest in the subject.

### 7.3 Building a batch of 20 cards

```mermaid
flowchart TB
    U["Your interests"] --> R["Recent papers<br/>closest to each interest"]
    U --> C["Classics<br/>closest to each interest"]
    R --> F["Remove seen, known,<br/>and withdrawn papers"]
    C --> F
    F --> S["Score each paper"]
    S --> M["Share places among interests<br/>and avoid near-duplicates"]
    SL["New or classic slider"] --> M
    M --> E["Set aside 3 places<br/>for something different"]
    E --> G["Add reasons and<br/>friends' activity"]
    G --> O["Batch of 20 cards"]
```

**Scoring**

```
recent paper  = closeness + 0.3 * freshness - 0.5 * closeness to rejected papers
classic paper = closeness + 0.2 * influence - 0.5 * closeness to rejected papers
```

- **Closeness** is a rank from 0 to 1 within each interest's candidates, not the raw similarity. Raw scores from models like this one bunch together, so fixed cutoffs mislead.
- **Freshness** halves every 14 days.
- **Influence** is the citation rank within the same category and period.

**Sharing places.** Each interest gets places in proportion to the square root of its weight, so one strong interest cannot take over the feed.

**Something different.** Three places in 20 go outside the usual pattern: two near the edge of the person's interests and one from another field, usually a classic.

This covers the original example. A quantum physicist sees combinatorics when the paper is truly close to their interests, or occasionally as "something different".

### 7.4 What happens while scrolling

```mermaid
sequenceDiagram
    actor You
    participant App
    participant Server as Feed function
    participant DB as Postgres
    You->>App: Open feed
    App->>Server: Request 20 cards
    Server->>DB: Load interests, slider, seen papers
    DB-->>Server: Candidates
    Server-->>App: 20 cards with reasons
    You->>App: Like the third card
    App->>App: Show the like at once
    App->>DB: Save like
    Note over App,DB: The next batch uses the new like
    You->>App: Reach card 12
    App->>Server: Request 20 more, excluding loaded cards
    Server-->>App: Next batch
```

A card counts as seen after one second on screen, not when it is loaded. If matching recent papers run out, the feed adds more classics, then widens the search. It never ends.

### 7.5 Knowing whether it is good

**Before building the app:** each friend chooses interests and gets a mixed list from our ranking and from a plain "newest in my categories" list, without knowing which is which. They mark each paper "would open" or "would skip".

- **Go:** our ranking gets clearly more "would open" marks for most people, and at least 8 of 20 for each person.
- **Otherwise:** try another model or adjust the scoring before building screens.

**After launch:** track opens, likes, and saves per 100 cards, separately for new papers, classics, and "something different".

With a handful of people these numbers are noisy. Treat them as hints and ask people directly.

## 8. Ready for AI content later

The app does not know in advance what a card contains. The server sends an ordered list of **blocks**, and the app draws the types it recognizes:

```json
{
  "paper_id": 48213,
  "arxiv_id": "2612.01234",
  "title": "Example title",
  "blocks": [
    { "type": "abstract", "text": "We show that..." }
  ],
  "reason": { "type": "similar_to_liked", "paper_id": 47110 },
  "social": { "likes": 2, "names": ["Ana"] }
}
```

Adding a one-line hook later means adding a block such as `{ "type": "hook", "text": "...", "ai": true }`. The feed, database, and ranking stay the same. Three rules make this safe:

1. **Old apps ignore block types they do not know.** A test sends an invented type and checks that nothing breaks.
2. **The original abstract is always present**, and AI text is always labeled.
3. **Generated content has its own table**, which records the model, prompt version, and paper version. It can be regenerated or deleted without touching papers.

Text hooks based on abstracts are the simplest first step. Content using figures or full text must check the paper's stored license.

## 9. Showing math

In a sample of arXiv listings on December 27, 2026, LaTeX commands appeared in 43% of quantum physics abstracts, 63% of math abstracts, and 22% of computer science abstracts. Raw code like `$\hat{H}$` would make the feed look broken.

- **In the feed:** convert LaTeX to ordinary Unicode text on the phone. This is fast and approximate.
- **On the paper page and in full reviews:** draw exact math with KaTeX.
- **If conversion fails:** show the original code, never a blank space.

Conversion happens in the app, not in the daily job. Improving it then fixes every paper at once and needs no extra storage. The sampled abstracts become the test set.

## 10. Data model

**What people do:**

```mermaid
erDiagram
    direction LR
    PROFILES ||--o{ POSTS : writes
    PROFILES ||--o{ SAVES : keeps
    PROFILES ||--o{ REACTIONS : gives
    POSTS ||--o{ REPORTS : "may receive"
    POSTS }o--|| PAPERS : about
    SAVES }o--|| PAPERS : of
    REACTIONS }o--|| PAPERS : "given to"

    PROFILES {
        uuid user_id PK
        text username UK
        text bio
        int classic_level "1 to 5"
        bool likes_public
        bool saves_public_default
    }
    POSTS {
        int id PK
        uuid user_id FK
        int paper_id FK
        int parent_id FK "set on replies"
        text kind "comment, review, repost"
        text title
        text body
        bool is_draft
        date deleted_at
    }
    SAVES {
        uuid user_id PK
        int paper_id PK
        text status "want, reading, read"
        bool is_public
    }
    REACTIONS {
        uuid user_id PK
        int paper_id PK
        text kind PK "like, not_interested, known"
    }
    REPORTS {
        int id PK
        int post_id FK
        uuid reporter_id FK
        text status
    }
    PAPERS {
        int id PK "details in the next diagram"
    }
```

**What powers the feed:**

```mermaid
erDiagram
    direction LR
    PAPERS ||--|| EMBEDDINGS : has
    PAPERS ||--o{ ENRICHMENTS : "may have later"
    PAPERS ||--o{ EVENTS : "is seen in"
    PROFILES ||--o{ EVENTS : creates
    PROFILES ||--o{ INTERESTS : has

    PAPERS {
        int id PK
        text arxiv_id UK
        int version
        text title
        text abstract
        text_array authors
        text_array categories
        text license
        date published_at
        real influence
        text layer "recent, classic, kept"
        bool withdrawn
    }
    EMBEDDINGS {
        int paper_id PK
        text model
        halfvec vector "384 numbers"
    }
    ENRICHMENTS {
        int id PK
        int paper_id FK
        text kind "hook, summary"
        json content
        text model
        int paper_version
    }
    EVENTS {
        int id PK
        uuid user_id FK
        int paper_id FK
        text kind "seen, expand, open, download, share"
        date created_at
    }
    INTERESTS {
        int id PK
        uuid user_id FK
        text label
        halfvec vector
        real weight
        json starting_points
    }
    PROFILES {
        uuid user_id PK "details in the previous diagram"
    }
```

Smaller tables not shown: `invites`, `user_blocks` (who has blocked whom), `job_state` (last successful run and the arXiv request lock), and `search_cache`.

### Rules the database enforces

- Row-level security is on for every table. Hiding data only in the app is not enough.
- Someone who signs in without redeeming an invite has no profile and can read nothing.
- One like, one save, and one repost per person per paper.
- `embeddings`, `job_state`, and other people's `events`, `interests`, and private saves cannot be read from the app. Profiles show interest labels through a separate view.
- Each new table needs explicit access grants in its migration, plus a test with two accounts.
- Deleting an account removes its data. Posts with replies stay as "deleted user" with the text removed, so conversations still make sense.
- `events` older than 90 days are reduced to a simple list of seen papers.

## 11. Server functions

| Function | Purpose |
|---|---|
| `feed` | Return the next batch, given a size and the cards already loaded |
| `search` | Search stored papers, or all of arXiv through the shared lock |
| `import-paper` | Add one paper by arXiv ID and compute its embedding |
| `redeem-invite` | Check a code and create the profile |
| `update-interests` | Recalculate interests after onboarding or new signals |
| `delete-account` | Remove a person's data |

Likes, saves, and posts go directly from the app to the database, protected by its access rules.

## 12. Cost, open source, and safety

### What free really includes

| Service | Free allowance | Our expected use | Watch out for |
|---|---|---|---|
| [Supabase](https://supabase.com/pricing) | 500 MB database, 5 GB traffic a month | About 300 MB, well under 1 GB traffic | Pauses after a week without activity; no backups |
| GitHub Actions | Free for public repositories | One short job a day | Schedules can be disabled after 60 days without repository activity |
| [OpenAlex](https://help.openalex.org/access/pricing/) | $1 of API use a day | A small batch every three months | Needs a free key |
| Expo builds | 15 iOS and 15 Android builds a month | A few a month | Most code changes need no new build |
| Android for friends | Free by sharing the app file | - | Google Play costs $25 once |
| iPhone for friends | Web version is free | - | A native app needs [Apple's $99 a year](https://expo.dev/blog/apple-developer-program-explained-free-vs-paid) |

The daily job writes to the database, which should count as activity. Confirm this in the first two weeks.

**The iPhone problem.** Apple charges to put a native app on friends' phones. The free route is the web version, added to the home screen. It has everything except offline PDFs, which open on arXiv instead. With a Mac, you can also install the native app on your own iPhone for seven days at a time. Pay Apple only once the group wants to keep using the app.

### Open source

- **License:** MIT is suggested because it is simple and causes no conflict with app stores.
- **Run it locally:** one command starts the backend with about 500 sample papers, so contributors never need our accounts.
- **Secrets:** only the public app key is in the code. Admin keys live in GitHub's secret storage, and jobs that use them never run on outside contributions.
- **Backups:** export people's data weekly to a **private** location. Files attached to jobs in a public repository can be downloaded by others, so backups must never go there.
- **Credit:** include arXiv's requested acknowledgement, and never suggest that arXiv endorses the app.

### Safety

- Report, block, and remove tools exist from the first day comments do. App stores require them for user-written content.
- Reviews accept Markdown and math but not raw HTML, so posts cannot run code on other people's phones.
- Invite codes can be used once and expire.
- Limit how fast one account can post, search, and import.

## 13. Build plan

```mermaid
flowchart LR
    M0["0. Feed test<br/>no app"] --> G{"Better than<br/>newest first?"}
    G -->|no| T["Tune model<br/>and scoring"] --> M0
    G -->|yes| M1["1. Scroll"] --> M2["2. Keep<br/>and read"] --> M3["3. Talk"] --> M4["4. Friends<br/>beta"]
```

| Milestone | What gets built | Done when |
|---|---|---|
| 0. Feed test | Paper loading, classics, embeddings, ranking, and a simple page for blind ratings | The "go" test in section 7.5 passes, and storage is under 400 MB |
| 1. Scroll | Sign-in, onboarding, all category descriptions, feed, slider, math | Smooth on a real Android phone and an iPhone; a non-scientist finishes onboarding without help |
| 2. Keep and read | Likes, saves, library, search, sharing, downloads, offline reading | A downloaded paper opens in airplane mode; likes visibly change the next batch |
| 3. Talk | Profiles, posts, reposts, Activity, reports, blocking, account deletion | Two-account privacy tests pass; a long review with math displays correctly |
| 4. Friends beta | Shared builds, web version, backups, alerts | Two weeks of real use, then decide what to change |

### Repository layout

```
florilegium/
  DESIGN.md
  apps/mobile/          Expo app for iOS, Android, and web
  packages/shared/      types, card blocks, LaTeX conversion, categories.json
  supabase/
    migrations/         tables, access rules, grants
    functions/          feed, search, import-paper, and others
    seed/               sample papers for local development
  jobs/                 Python: daily papers, classics, evaluation
  .github/workflows/    tests and scheduled jobs
```

### Tests that matter most

- Running the daily job twice changes nothing the second time.
- Unliking a paper returns interests to their previous state.
- A person with two distant interests sees both in every batch.
- A second account cannot read private saves, events, or drafts.
- An unknown card block does not break the feed.
- The sampled LaTeX abstracts never produce an empty or broken card.

## 14. Main risks

| Risk | Response |
|---|---|
| The feed is relevant but dull | Milestone 0 tests this first; adjust "something different" and the slider |
| Low-quality papers fill the feed | arXiv itself reports [a rise in thin papers](https://blog.arxiv.org/2026/10/01/updated-rate-limit-policy/); let "not interested" act quickly, and consider quality signals after the beta |
| `gte-small` misunderstands technical text | Compare it with a science-specific model in milestone 0; switching requires another home for search queries |
| The free database fills up | Automatic 60-day cleanup and a 400 MB alert |
| Conversations feel empty with few people | Activity tab and friend notes on cards |
| Classics are always the same famous papers | "I already know this one" and ranking within each category |

## 15. Questions still open

1. Should reviews include a star rating? The suggestion is no: these are colleagues' papers, and a written opinion says more.
2. Is the web version acceptable for friends with iPhones during the demo?
3. Who owns the Supabase, GitHub, and later Apple accounts?
4. Is MIT the right license, or should modified versions be required to stay open?

## 16. Starting with Claude Code

Put this file in an empty repository and give one milestone at a time:

> Read DESIGN.md. Build milestone 0 only. Load the last 60 days of arXiv papers from all categories and a balanced set of classics, compute gte-small embeddings, and implement the ranking in section 7. Create a simple local page where each tester rates a blind mix of our ranking and a newest-first list. Respect the arXiv rate limit in section 6.1. Include the tests in section 13 that apply. Report storage size and rating results. Do not start the mobile app. If anything in the design seems wrong or unclear, tell me before building it.

## Appendix: what the review of draft 1 changed

| Problem in draft 1 | Fix |
|---|---|
| Storage was guessed. All categories with the original embeddings would not fit the free tier | Measured it; smaller embeddings, no vector index, 60-day window |
| Search queries and typed topics had no way to use the same embedding model as papers | One model that runs in both places |
| Email sign-in links would fail: Supabase's free email sender allows [two messages an hour, to team addresses only](https://mykavo.app/blog/supabase-free-tier-limits) | Google and GitHub sign-in |
| Classics had no source, since arXiv has no citation data | OpenAlex, ranked within each category |
| Choosing a broad category gave a vague starting point | Tapping a few papers during onboarding |
| Likes only ever pushed interests forward, so unliking did nothing | Interests recalculated from current likes and saves |
| Friends' reviews could go unseen, because friends do not affect the feed | Activity tab |
| Nothing covered withdrawn papers, licenses, backups, or account deletion | Added |
| "Free" ignored Apple's fee | Web version for iPhones during the demo |
