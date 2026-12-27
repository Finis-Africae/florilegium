-- Milestone 0 blind test. Local only: this file is not a Supabase migration.
create schema if not exists local;

create table local.testers (
  id         int generated always as identity primary key,
  token      text not null unique,
  name       text not null unique,
  categories text[] not null,
  slider     int,
  created_at timestamptz not null default now()
);

-- What the tester told us: papers they tapped or linked, and topics they typed.
create table local.starts (
  tester_id int not null references local.testers on delete cascade,
  kind      text not null check (kind in ('paper', 'link', 'topic')),
  value     text not null,
  vector    extensions.halfvec(384) not null,
  primary key (tester_id, kind, value)
);

-- One row per card. Keeps its own copy of what the report needs, since papers expire.
create table local.ratings (
  tester_id  int  not null references local.testers on delete cascade,
  position   int  not null,
  paper_id   int  not null,
  arxiv_id   text not null,
  layer      text not null,
  ours       text,                     -- null, or which kind of place: interest, edge, field
  newest     boolean not null,         -- in the newest-first list
  would_open boolean,
  known      boolean not null default false,
  rated_at   timestamptz,
  primary key (tester_id, position)
);
