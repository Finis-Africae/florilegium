-- The app: people, what they do, and their feed. The ranking is the one the blind test uses, and the
-- test's own tables and functions stay as they are, so ratings can continue while the app grows.
--
-- As before, no table is open to the public API. The functions at the end are the only way in, and
-- each one works on the signed-in person's own rows.

create table profiles (
  user_id       uuid primary key references auth.users (id) on delete cascade,
  name          text not null check (char_length(name) between 1 and 40),
  categories    text[] not null default '{}',
  classic_level int not null default 2 check (classic_level between 1 and 5),
  ready         boolean not null default false,   -- finished choosing what they like
  created_at    timestamptz not null default now()
);

-- What a person told us at the start or added later: a paper they tapped, a link, or a topic.
create table starts (
  user_id    uuid not null references profiles on delete cascade,
  kind       text not null check (kind in ('paper', 'link', 'topic')),
  value      text not null,                       -- paper ID, arXiv ID, or the topic itself
  label      text not null,                       -- for people to read; outlives the paper
  vector     extensions.halfvec(384) not null,
  created_at timestamptz not null default now(),
  primary key (user_id, kind, value)
);

create table saves (
  user_id    uuid not null references profiles on delete cascade,
  paper_id   int not null references papers on delete restrict,   -- a saved paper is never deleted
  status     text not null default 'want' check (status in ('want', 'reading', 'read')),
  created_at timestamptz not null default clock_timestamp(),
  primary key (user_id, paper_id)
);
create table reactions (
  user_id    uuid not null references profiles on delete cascade,
  paper_id   int not null references papers on delete cascade,
  kind       text not null check (kind in ('like', 'not_interested', 'known')),
  created_at timestamptz not null default clock_timestamp(),
  primary key (user_id, paper_id, kind)
);
-- One row per kind, however often it happens: that is all the ranking needs, and it stays small.
create table events (
  user_id    uuid not null references profiles on delete cascade,
  paper_id   int not null references papers on delete cascade,
  kind       text not null check (kind in ('seen', 'expand', 'open', 'share')),
  created_at timestamptz not null default now(),
  primary key (user_id, paper_id, kind)
);
-- Expiring old papers looks these up by paper.
create index saves_paper on saves (paper_id);
create index reactions_paper on reactions (paper_id);
create index events_paper on events (paper_id);

alter table profiles enable row level security;
alter table starts enable row level security;
alter table saves enable row level security;
alter table reactions enable row level security;
alter table events enable row level security;

create schema app;   -- internal, like `ranking`

create function app.me() returns public.profiles language plpgsql stable set search_path = '' as $$
declare p public.profiles;
begin
  select * into p from public.profiles where user_id = auth.uid();
  if p.user_id is null then raise exception 'Open your invite link first.'; end if;
  return p;
end $$;

-- Someone taking the blind test must finish it first: seeing its papers in the feed would spoil it.
create function app.ratings_left(uid uuid) returns int language sql stable set search_path = '' as $$
  select case when count(r.position) = 0 then 40 else count(*) filter (where r.would_open is null) end::int
  from local.testers t left join local.ratings r on r.tester_id = t.id where t.user_id = uid having count(t.id) > 0
$$;

create function app.about(p public.profiles) returns jsonb language sql stable set search_path = '' as $$
  select jsonb_build_object('name', p.name, 'categories', p.categories, 'classic_level', p.classic_level, 'ready', p.ready,
    'starts', (select coalesce(jsonb_agg(jsonb_build_object('kind', s.kind, 'value', s.value, 'label', s.label)
                                         order by s.created_at, s.kind, s.value), '[]')
               from public.starts s where s.user_id = p.user_id))
$$;

create function app.add_start(uid uuid, what text, about text, called text, v extensions.halfvec) returns void
language plpgsql set search_path = '' as $$
begin
  perform 1 from public.profiles p where p.user_id = uid for update;
  if (select count(*) from public.starts s where s.user_id = uid) >= 60 then
    raise exception 'That is the most we can keep. Remove something first.';
  end if;
  insert into public.starts (user_id, kind, value, label, vector)
    values (uid, what, left(about, 300), left(called, 300), v) on conflict do nothing;
end $$;

-- What the app draws. `blocks` lets us add other kinds of content later (DESIGN.md section 8).
create function app.card(p public.papers, uid uuid, reason jsonb default null) returns jsonb
language sql stable set search_path = '' as $$
  select jsonb_build_object('id', p.id, 'arxiv_id', p.arxiv_id, 'version', p.version, 'title', p.title,
    'authors', p.authors, 'author_count', p.author_count,
    'categories', array(select coalesce(c.canonical, x.code) from unnest(p.categories) with ordinality x(code, n)
                        left join public.categories c on c.code = x.code
                        group by 1 order by min(x.n)),
    'published', p.published_at, 'layer', p.layer, 'withdrawn', p.withdrawn,
    'blocks', jsonb_build_array(jsonb_build_object('type', 'abstract', 'text', p.abstract)),
    'reason', reason,
    'liked', exists (select 1 from public.reactions r where r.user_id = uid and r.paper_id = p.id and r.kind = 'like'),
    'saved', exists (select 1 from public.saves s where s.user_id = uid and s.paper_id = p.id))
$$;

-- As many different papers as possible, two thirds of them classics. The same idea as test_picks.
create function ranking.varied(codes text[], shown int[], seed text) returns int[]
language plpgsql stable set search_path = public, extensions as $$
declare
  chosen int[] := '{}'; ids int[]; vectors halfvec[]; closest float8[]; which text; wanted int; k int;
begin
  codes := ranking.with_aliases(codes);
  foreach which in array array['classic', 'recent'] loop
    wanted := case which when 'classic' then 8 else 12 - cardinality(chosen) end;
    select array_agg(s.id order by s.id), array_agg(e.vector order by s.id) into ids, vectors
      from (select p.id from papers p
            where p.layer = which and not p.withdrawn and p.id <> all (shown)
              and (cardinality(codes) = 0 or p.categories[1] = any (codes))
            order by md5(p.id || seed) limit 400) s join embeddings e on e.paper_id = s.id;
    continue when ids is null;
    k := 1;
    closest := array_fill(-1::float8, array[cardinality(ids)]);
    for step in 1 .. least(wanted, cardinality(ids)) loop
      chosen := chosen || ids[k];
      select array_agg(greatest(c.s, -(c.v <#> vectors[k])) order by c.n) into closest
        from unnest(closest, vectors) with ordinality c(s, v, n);
      select c.n into k from unnest(closest) with ordinality c(s, n) order by c.s, c.n limit 1;
    end loop;
  end loop;
  return chosen;
end $$;

-- For someone who tapped nothing: the middle of each chosen category is the best we have.
create function ranking.from_categories(codes text[], sample extensions.halfvec[]) returns ranking.interest[]
language plpgsql stable set search_path = public, extensions as $$
declare keys text[]; vectors halfvec[];
begin
  select array_agg('category:' || c.code order by c.code), array_agg(m.v order by c.code) into keys, vectors
    from unnest(coalesce(nullif(codes, '{}'), '{physics.pop-ph,math.HO,q-bio.NC,cs.CY}')) c(code),
    lateral (select l2_normalize(avg(x.vector))::halfvec as v from (
      select e.vector from papers p join embeddings e on e.paper_id = p.id
      where p.categories[1] = any (ranking.with_aliases(array[c.code])) and not p.withdrawn
      order by md5(p.id::text) limit 500) x) m
    where m.v is not null;
  if keys is null then   -- no papers there: the middle of everything
    keys := '{everything}';
    vectors := array[(select l2_normalize(avg(s::vector))::halfvec from unnest(sample) s)];
  end if;
  return ranking.build_interests(keys, vectors, array_fill(1::float8, array[cardinality(keys)]),
                                 array_fill(0::float8, array[cardinality(keys)]), sample);
end $$;

-- Everything a person did that says what they like (section 7.2). A paper counts once, by the
-- strongest thing they did with it, and only the 150 strongest papers count, so the feed stays fast.
create function app.signals(uid uuid) returns table (key text, vector extensions.halfvec, weight float8, age float8)
language sql stable set search_path = public, extensions as $$
  with did as (
    select 'save' as kind, s.paper_id, 3.0 as w, s.created_at from saves s where s.user_id = uid
    union all
    select r.kind, r.paper_id, case r.kind when 'like' then 2.0 else 1.0 end, r.created_at
      from reactions r where r.user_id = uid and r.kind in ('like', 'known')
    union all
    select e.kind, e.paper_id, case e.kind when 'share' then 2.0 when 'open' then 1.0 else 0.5 end, e.created_at
      from events e where e.user_id = uid and e.kind in ('share', 'open', 'expand')
  ), strongest as (
    select distinct on (d.paper_id) d.* from did d
    where not exists (select 1 from reactions r where r.user_id = uid and r.paper_id = d.paper_id and r.kind = 'not_interested')
    order by d.paper_id, d.w desc, d.kind
  ), aged as (
    select s.*, extract(epoch from now() - s.created_at) / 86400.0 as days from strongest s
  )
  (select a.kind || ':' || a.paper_id, e.vector, a.w::float8, a.days::float8
     from aged a join embeddings e on e.paper_id = a.paper_id
     order by a.w * power(0.5, a.days / 60) desc, a.paper_id limit 150)
  union all
  select s.kind || ':' || s.value, s.vector, 2, extract(epoch from now() - s.created_at) / 86400.0
    from starts s where s.user_id = uid
$$;

-- The same searches as before with one change: seen papers are looked up in a hash table. Comparing
-- every paper with a list of 6,000 seen ones took over a minute per batch.
create or replace function ranking.candidates(
  v extensions.halfvec, interest int, which text, exclude int[], rejected extensions.halfvec[],
  sample extensions.halfvec[], today date, cut int
) returns ranking.candidate[] language sql stable set search_path = public, extensions as $$
  with near as materialized (
    select e.paper_id, p.published_at, p.influence, e.vector <#> v as distance
    from embeddings e join papers p on p.id = e.paper_id
    where p.layer = which and not p.withdrawn and e.paper_id not in (select unnest(exclude))
    order by 4 limit cut * 3
  ), ranked as (
    select n.*, (row_number() over (order by distance, paper_id) - 1)::int as k,
           least(cut, count(*) over ())::int as candidates
    from near n
  ), rejects as materialized (   -- sorted once, then each candidate only needs a quick lookup
    select r as vector, array(select s <#> r from unnest(sample) s order by 1) as distances
    from unnest(rejected) r
  )
  select coalesce(array_agg(row(interest, which, r.k, r.paper_id,
    case when r.k < cut then
      1 - r.k::float8 / greatest(1, r.candidates - 1)   -- closeness is a rank, not the raw similarity
      + case which when 'recent' then 0.3 * power(0.5, greatest(0, today - r.published_at) / 14.0)
                   else 0.2 * coalesce(r.influence, 0) end
      - 0.5 * coalesce((select max(least(1, greatest(0,
          (0.05 - width_bucket(e.vector <#> x.vector, x.distances)::float8 / cardinality(x.distances)) / 0.05)))
          from rejects x), 0)
    end, e.vector)::ranking.candidate order by r.k), '{}')
  from ranked r join embeddings e on e.paper_id = r.paper_id
$$;

create or replace function ranking.another_field(groups text[], which text, exclude int[], seed text) returns int
language plpgsql stable set search_path = public as $$
declare g text; id int;
begin
  for g in
    select group_name from (select distinct group_name from categories) c
    where group_name <> all (groups)
       or not exists (select 1 from categories where group_name <> all (groups))
    order by md5(seed || group_name)
  loop
    select p.id into id from papers p
      where p.layer = which and not p.withdrawn and coalesce(p.influence, 1) >= 0.7 and p.id not in (select unnest(exclude))
        and p.categories[1] = any (array(select code from categories where group_name = g))
      order by md5(p.id || seed) limit 1;   -- by ID, which is in the index
    if id is not null then return id; end if;
  end loop;
  return null;
end $$;

-- What the public API may call ---------------------------------------------------------------------

-- Who is asking. {} means nobody we know; `ratings_left` means they are still taking the blind test.
create function public.my_profile() returns jsonb language sql stable security definer set search_path = '' as $$
  select coalesce(
    (select app.about(p) from public.profiles p where p.user_id = auth.uid()),
    (select jsonb_build_object('ratings_left', n) from app.ratings_left(auth.uid()) n where n is not null),
    '{}'::jsonb)
$$;

-- Join with an invite, or without one after finishing the blind test: then everything they chose and
-- rated comes along, and the feed is ready at once.
create function public.join_app(invite text default null, name text default null) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  uid uuid := auth.uid();
  clean text := left(btrim(regexp_replace(name, '\s+', ' ', 'g')), 40);
  t local.testers; p public.profiles;
begin
  if uid is null then raise exception 'Sign in first.'; end if;
  perform pg_advisory_xact_lock(hashtextextended(uid::text, 1));   -- a double click must not join twice
  select * into p from public.profiles x where x.user_id = uid;
  if p.user_id is not null then return app.about(p); end if;

  select * into t from local.testers x where x.user_id = uid;
  if t.id is not null then
    if app.ratings_left(uid) > 0 then raise exception 'Finish rating your papers first. Your feed opens right after.'; end if;
    insert into public.profiles (user_id, name, categories, classic_level, ready)
      values (uid, t.name, t.categories, coalesce(t.slider, 2), true) returning * into p;
    insert into public.starts (user_id, kind, value, label, vector)
      select uid, s.kind, s.value, left(coalesce(x.title, s.value), 300), s.vector from local.starts s
      left join public.papers x on s.kind = 'paper' and x.id = case s.kind when 'paper' then s.value::int end
      where s.tester_id = t.id;
    insert into public.events (user_id, paper_id, kind)
      select uid, r.paper_id, k.kind from local.ratings r cross join (values ('seen'), ('open')) k(kind)
      where r.tester_id = t.id and (k.kind = 'seen' or r.would_open)
        and exists (select 1 from public.papers x where x.id = r.paper_id);
    insert into public.reactions (user_id, paper_id, kind)
      select uid, r.paper_id, 'known' from local.ratings r
      where r.tester_id = t.id and r.known and exists (select 1 from public.papers x where x.id = r.paper_id);
    return app.about(p);
  end if;

  if coalesce(clean, '') = '' then raise exception 'Enter a name.'; end if;
  update local.invites i set uses_left = i.uses_left - 1
    where i.code_hash = sha256(convert_to(coalesce(invite, ''), 'UTF8')) and i.uses_left > 0 and i.expires_at > now();
  if not found then raise exception 'This invite link is not valid any more. Ask for a new one.'; end if;
  insert into public.profiles (user_id, name) values (uid, clean) returning * into p;
  return app.about(p);
end $$;

-- Papers to tap while choosing what you like.
create function public.app_picks(page int default 0, shown int[] default '{}') returns jsonb
language plpgsql stable security definer set search_path = '' set statement_timeout = '30s' as $$
declare me public.profiles := app.me(); chosen int[];
begin
  chosen := ranking.varied(me.categories, shown[:500], me.user_id || ':' || page);
  return (select coalesce(jsonb_agg(app.card(p, me.user_id) order by md5(p.id || me.user_id::text)), '[]')
          from public.papers p where p.id = any (chosen));
end $$;

-- Change any of: name, categories, classic_level, ready, add_papers, remove_starts.
create function public.change_profile(changes jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare me public.profiles := app.me(); x record;
begin
  if (changes ->> 'classic_level')::int not between 1 and 5 then raise exception 'The slider goes from 1 to 5.'; end if;
  update public.profiles p set
    name = coalesce(nullif(left(btrim(regexp_replace(changes ->> 'name', '\s+', ' ', 'g')), 40), ''), p.name),
    classic_level = coalesce((changes ->> 'classic_level')::int, p.classic_level),
    ready = p.ready or coalesce((changes ->> 'ready')::boolean, false),
    categories = case when changes ? 'categories' then
      array(select c.code from public.categories c where c.code = c.canonical and changes -> 'categories' ? c.code order by c.code)
      else p.categories end
    where p.user_id = me.user_id returning * into me;
  delete from public.starts s using jsonb_array_elements(coalesce(changes -> 'remove_starts', '[]')) r
    where s.user_id = me.user_id and s.kind = r ->> 'kind' and s.value = r ->> 'value';
  for x in
    select p.id, p.title, e.vector from public.papers p join public.embeddings e on e.paper_id = p.id
    where p.id in (select value::int from jsonb_array_elements_text(coalesce(changes -> 'add_papers', '[]')) limit 48) order by p.id
  loop
    perform app.add_start(me.user_id, 'paper', x.id::text, x.title, x.vector);
  end loop;
  return app.about(me);
end $$;

-- The next 20 cards. `loaded` holds cards the app already has but the person has not seen yet.
create function public.feed(loaded int[] default '{}') returns jsonb
language plpgsql security definer set search_path = public, extensions set statement_timeout = '60s' as $$
declare
  me profiles := app.me();
  sample halfvec[]; exclude int[]; rejected halfvec[]; groups text[]; interests ranking.interest[];
  keys text[]; vectors halfvec[]; weights float8[]; ages float8[];
begin
  -- One at a time per person, so nobody can keep the whole database busy.
  if not pg_try_advisory_xact_lock(hashtextextended(me.user_id::text, 2)) then
    raise exception 'Your next papers are already on the way.' using errcode = '55P03';
  end if;
  sample := ranking.sample();
  select array_agg(s.key order by s.key), array_agg(s.vector order by s.key), array_agg(s.weight order by s.key), array_agg(s.age order by s.key)
    into keys, vectors, weights, ages from app.signals(me.user_id) s;
  interests := case when keys is null then ranking.from_categories(me.categories, sample)
                    else ranking.build_interests(keys, vectors, weights, ages, sample) end;
  select coalesce(array_agg(x.id), '{}') into exclude from (
    select e.paper_id from events e where e.user_id = me.user_id
    union select r.paper_id from reactions r where r.user_id = me.user_id
    union select s.paper_id from saves s where s.user_id = me.user_id
    union select s.value::int from starts s where s.user_id = me.user_id and s.kind = 'paper'
    union select unnest(feed.loaded[:200])) x(id);
  select coalesce(array_agg(e.vector), '{}') into rejected
    from (select r.paper_id from reactions r where r.user_id = me.user_id and r.kind = 'not_interested'
          order by r.created_at desc, r.paper_id limit 30) n join embeddings e on e.paper_id = n.paper_id;
  select coalesce(array_agg(distinct c.group_name), '{}') into groups from categories c
    where c.code = any (me.categories || array(
      select p.categories[1] from papers p where p.id in (
        select s.value::int from starts s where s.user_id = me.user_id and s.kind = 'paper'
        union select r.paper_id from reactions r where r.user_id = me.user_id and r.kind = 'like'
        union select s.paper_id from saves s where s.user_id = me.user_id)));

  return (
    select coalesce(jsonb_agg(app.card(p, me.user_id, case
        when b.slot <> 'interest' then jsonb_build_object('type', b.slot)
        else jsonb_strip_nulls(jsonb_build_object('type', split_part(why.key, ':', 1),
          'text', coalesce(pw.title, s.label, substr(why.key, strpos(why.key, ':') + 1)))) end) order by b.ord), '[]')
    from ranking.batch(interests, me.classic_level, exclude, rejected, groups, (now() at time zone 'utc')::date,
                       me.user_id || ':' || cardinality(exclude), sample) b
    join papers p on p.id = b.paper_id
    left join embeddings e on e.paper_id = b.paper_id
    -- Of everything in that interest, the one thing this paper is closest to.
    left join lateral (select u.key from unnest(keys, vectors) u(key, vector)
      where b.interest is not null and u.key = any ((interests[b.interest]).members)
      order by u.vector <#> e.vector, u.key limit 1) why on true
    left join starts s on s.user_id = me.user_id and s.kind || ':' || s.value = why.key
    left join papers pw on s.kind is null and pw.id = case when why.key ~ '^(save|like|known|share|open|expand):' then split_part(why.key, ':', 2)::int end);
end $$;

-- What the person did, in order. The app collects these and sends them together, and may send the
-- same ones twice after a lost connection: that changes nothing.
create function public.record_actions(actions jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare me public.profiles := app.me(); a record;
begin
  if jsonb_typeof(actions) is distinct from 'array' or jsonb_array_length(actions) > 200 then
    raise exception 'Send a list of at most 200 actions.';
  end if;
  for a in
    select x.v ->> 'kind' as kind, p.id as paper, coalesce((x.v ->> 'on')::boolean, true) as wanted
    from jsonb_array_elements(actions) with ordinality x(v, n)
    join public.papers p on p.id = (x.v ->> 'paper')::int order by x.n   -- a paper may have expired since
  loop
    if a.kind in ('seen', 'expand', 'open', 'share') then
      insert into public.events (user_id, paper_id, kind) values (me.user_id, a.paper, a.kind) on conflict do nothing;
    elsif a.kind = 'save' then
      if a.wanted then insert into public.saves (user_id, paper_id) values (me.user_id, a.paper) on conflict do nothing;
      else delete from public.saves s where s.user_id = me.user_id and s.paper_id = a.paper; end if;
    elsif a.kind in ('like', 'not_interested', 'known') then
      if a.wanted then
        delete from public.reactions r where r.user_id = me.user_id and r.paper_id = a.paper
          and r.kind = case a.kind when 'like' then 'not_interested' when 'not_interested' then 'like' end;
        insert into public.reactions (user_id, paper_id, kind) values (me.user_id, a.paper, a.kind) on conflict do nothing;
      else delete from public.reactions r where r.user_id = me.user_id and r.paper_id = a.paper and r.kind = a.kind; end if;
    end if;   -- anything else comes from a newer app: ignore it
  end loop;
end $$;

-- Saved or liked papers, newest first, 50 at a time.
create function public.my_papers(kind text, before timestamptz default null) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare me public.profiles := app.me();
begin
  return (select coalesce(jsonb_agg(app.card(p, me.user_id) || jsonb_build_object('at', k.created_at) order by k.created_at desc, k.paper_id), '[]')
    from (select m.* from (
        select s.paper_id, s.created_at from public.saves s where my_papers.kind = 'saved' and s.user_id = me.user_id
        union all
        select r.paper_id, r.created_at from public.reactions r where my_papers.kind = 'liked' and r.kind = 'like' and r.user_id = me.user_id) m
      where before is null or m.created_at < before order by m.created_at desc, m.paper_id limit 50) k
    join public.papers p on p.id = k.paper_id);
end $$;

-- One paper, for a link someone shared.
create function public.paper(arxiv_id text) returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare me public.profiles := app.me();
begin
  return (select app.card(p, me.user_id) from public.papers p where p.arxiv_id = paper.arxiv_id);
end $$;

-- As before, but for people in the app too.
create or replace function public.warm_up() returns void language plpgsql stable security definer
set search_path = public, extensions set statement_timeout = '60s' as $$
begin
  if not exists (select 1 from profiles p where p.user_id = auth.uid()) then perform local.me(); end if;
  perform count(*) from embeddings e where e.vector <#> (select s.vector from ranking.sample_vectors s limit 1) > 2;
  perform count(*) from papers p where p.layer in ('recent', 'classic') and not p.withdrawn and p.influence > 2;
end $$;

revoke execute on function my_profile(), join_app(text, text), app_picks(int, int[]), change_profile(jsonb), feed(int[]),
  record_actions(jsonb), my_papers(text, timestamptz), paper(text) from public, anon, authenticated;
grant execute on function my_profile(), join_app(text, text), app_picks(int, int[]), change_profile(jsonb), feed(int[]),
  record_actions(jsonb), my_papers(text, timestamptz), paper(text) to authenticated;

-- Plain words for every category (DESIGN.md section 3.3), filled by `florilegium migrate`. The blind
-- test keeps showing arXiv's own names, so nothing changes for people in the middle of it.
alter table categories add column friendly text, add column plain text, add column question text;
