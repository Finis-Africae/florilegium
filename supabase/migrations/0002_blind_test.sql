-- Milestone 0 blind test: its tables, and a limited login for friends (see README.md).
-- Temporary. Drop the schema and the role when the test is over.
create schema if not exists local;

create table if not exists local.testers (
  id         int generated always as identity primary key,
  token      text not null unique,
  name       text not null unique,
  categories text[] not null,
  slider     int,
  created_at timestamptz not null default now()
);

-- What the tester told us: papers they tapped or linked, and topics they typed.
create table if not exists local.starts (
  tester_id int not null references local.testers on delete cascade,
  kind      text not null check (kind in ('paper', 'link', 'topic')),
  value     text not null,
  vector    extensions.halfvec(384) not null,
  primary key (tester_id, kind, value)
);

-- One row per card. Keeps its own copy of what the report needs, since papers expire.
create table if not exists local.ratings (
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

-- The friends' login. It cannot sign in until `florilegium friends-login` gives it a password,
-- so no password is ever in this public repository.
do $$ begin
  create role tester nologin;
exception when duplicate_object or unique_violation then null;
end $$;

grant usage on schema public, extensions, local to tester;

-- Papers: read only.
grant select on papers, embeddings to tester;
create policy tester_reads_papers on papers for select to tester using (true);
create policy tester_reads_embeddings on embeddings for select to tester using (true);

-- Pasting an arXiv link asks arXiv, so friends must share the one request lock. Nothing else here.
grant select, update (updated_at) on job_state to tester;
create policy tester_sees_lock on job_state for select to tester using (name = 'arxiv_lock');
create policy tester_takes_lock on job_state for update to tester
  using (name = 'arxiv_lock') with check (name = 'arxiv_lock');

-- Ratings: add and change, never delete. Which list a card came from cannot be read back,
-- so the test stays blind even for someone who looks in the database.
grant select, insert, update (slider) on local.testers to tester;
grant select, insert on local.starts to tester;
grant insert, select (tester_id, position, paper_id, would_open, known),
      update (would_open, known, rated_at) on local.ratings to tester;
