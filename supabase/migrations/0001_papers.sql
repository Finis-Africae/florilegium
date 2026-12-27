-- Papers, embeddings, and job state (DESIGN.md sections 5, 6, and 10).
-- Every byte per row costs about 0.1 MB overall, so nothing derivable is stored:
-- the search text lives only in its index, and long author lists are cut.
create extension if not exists vector with schema extensions;

create table papers (
  id           int generated always as identity primary key,
  published_at date     not null,               -- first submission; arXiv has no announcement date
  influence    real,                            -- 0 to 1 within category and period, classics only
  version      smallint not null,
  author_count smallint not null,
  withdrawn    boolean  not null default false,
  layer        text     not null check (layer in ('recent', 'classic', 'kept')),
  arxiv_id     text     not null unique,        -- never includes the version
  license      text,                            -- short code such as 'by/4.0'; null until backfilled
  title        text     not null,
  abstract     text     not null,
  authors      text[]   not null,               -- first 10; author_count has the real total
  categories   text[]   not null                -- primary category first
);

-- Lets the feed filter by layer without reading the (large) papers table.
create index papers_layer on papers (layer, id) where not withdrawn;

-- English search without bare numbers and links, and with hyphenated words stored only as their
-- parts. "self-attention" and "GW150914" still match; the index is 27% smaller.
create text search configuration paper_words (copy = english);
alter text search configuration paper_words
  drop mapping for int, uint, float, sfloat, version, url, url_path, host, email, file,
                   hword, asciihword, numhword;
create index papers_search on papers using gin (to_tsvector('paper_words', title || ' ' || abstract));

-- 808 bytes per row, so exactly ten fit in a page. Any wider and only nine do (10% more space).
create table embeddings (
  paper_id int primary key references papers (id) on delete cascade,
  model    smallint not null,                   -- 1 = gte-small
  vector   extensions.halfvec(384) not null
);
-- The vectors do not compress; keep them inline so a scan reads one table.
alter table embeddings alter column vector set storage plain;

create table job_state (
  name       text primary key,
  value      jsonb       not null default '{}',
  updated_at timestamptz not null default now()
);
-- One row that every arXiv request locks: one connection at a time, spaced out (section 6.1).
insert into job_state (name, updated_at) values ('arxiv_lock', 'epoch');

-- On from day one. With no policies, only the jobs' owner connection can read or write.
alter table papers     enable row level security;
alter table embeddings enable row level security;
alter table job_state  enable row level security;
