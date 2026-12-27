-- The blind test through Supabase's public API, so taking part needs only a link.
--
-- Anyone may hold the public key. What protects the data:
--   1. The tables in `local` and the functions in `ranking` cannot be reached from the API at all.
--   2. The functions below are the only way in. Each one works on the signed-in person's own rows.
--   3. Taking part needs an invite code, which limits how many people can join and until when.

create table local.invites (
  code_hash  bytea primary key,          -- the code itself is only in the link
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  uses_left  int not null check (uses_left >= 0)
);
alter table local.testers add column user_id uuid unique;   -- null: rated before this existed
alter table local.testers drop column token;

create function local.me() returns local.testers language plpgsql stable set search_path = '' as $$
declare t local.testers;
begin
  select * into t from local.testers where user_id = auth.uid();
  if t.id is null then raise exception 'Open your invite link first.'; end if;
  return t;
end $$;

-- What the page needs to know when it opens.
create function public.test_status() returns jsonb language sql stable security definer set search_path = '' as $$
  select coalesce((select jsonb_build_object('name', t.name, 'cards',
      (select count(*) from local.ratings r where r.tester_id = t.id))
    from local.testers t where t.user_id = auth.uid()), '{}'::jsonb)
$$;

create function public.join_test(invite text, name text, categories text[]) returns void
language plpgsql security definer set search_path = '' as $$
declare
  clean text := left(btrim(regexp_replace(name, '\s+', ' ', 'g')), 40);
begin
  if auth.uid() is null then raise exception 'Sign in first.'; end if;
  if exists (select 1 from local.testers t where t.user_id = auth.uid()) then return; end if;
  if coalesce(clean, '') = '' then raise exception 'Enter a name.'; end if;
  if exists (select 1 from local.testers t where lower(t.name) = lower(clean)) then
    raise exception 'Someone is already using that name. If it is you, go back to the browser you started in. Otherwise, add an initial.';
  end if;
  update local.invites i set uses_left = i.uses_left - 1
    where i.code_hash = sha256(convert_to(coalesce(invite, ''), 'UTF8')) and i.uses_left > 0 and i.expires_at > now();
  if not found then raise exception 'This invite link is not valid any more. Ask for a new one.'; end if;
  insert into local.testers (name, categories, user_id)
    values (clean, array(select c.code from public.categories c
                         where c.code = c.canonical and c.code = any (join_test.categories) order by c.code), auth.uid());
end $$;

-- Papers to tap: as different from each other as possible, two thirds of them classics.
create function public.test_picks(page int default 0, shown int[] default '{}')
returns table (id int, title text, abstract text)
language plpgsql stable security definer set search_path = public, extensions set statement_timeout = '30s' as $$
#variable_conflict use_column
declare
  t local.testers := local.me();
  codes text[] := ranking.with_aliases(t.categories);
  seed text := t.id || ':' || page;
  chosen int[] := '{}'; ids int[]; vectors halfvec[]; closest float8[]; which text; wanted int; k int;
begin
  foreach which in array array['classic', 'recent'] loop
    wanted := case which when 'classic' then 8 else 12 - cardinality(chosen) end;
    select array_agg(s.id order by s.id), array_agg(e.vector order by s.id) into ids, vectors
      from (select p.id from papers p
            where p.layer = which and not p.withdrawn and p.id <> all (shown[:500])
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
  return query select p.id, p.title, p.abstract from papers p where p.id = any (chosen) order by md5(p.id || seed);
end $$;

-- Topics and links come through the `add-starts` Edge Function, which can run the embedding model.
create function local.add_start(who int, what text, about text, v extensions.halfvec) returns void
language plpgsql set search_path = '' as $$
begin
  perform 1 from local.testers t where t.id = who for update;
  if (select count(*) from local.starts s where s.tester_id = who) >= 60 then return; end if;
  insert into local.starts values (who, what, left(about, 300), v) on conflict do nothing;
end $$;

-- Turn what the person told us into interests.
create function local.interests_of(who int, sample extensions.halfvec[]) returns ranking.interest[]
language plpgsql stable set search_path = public, extensions as $$
declare
  keys text[]; vectors halfvec[];
begin
  select array_agg(s.kind || ':' || s.value order by s.kind, s.value), array_agg(s.vector order by s.kind, s.value)
    into keys, vectors from local.starts s where s.tester_id = who;
  if keys is not null then
    return ranking.build_interests(keys, vectors, array_fill(2::float8, array[cardinality(keys)]),
                                   array_fill(0::float8, array[cardinality(keys)]), sample);
  end if;
  -- Tapped nothing: the middle of each chosen category is the best we have.
  select array_agg('category:' || c.code order by c.code), array_agg(m.v order by c.code) into keys, vectors
    from unnest(coalesce(nullif((select t.categories from local.testers t where t.id = who), '{}'),
                         '{physics.pop-ph,math.HO,q-bio.NC,cs.CY}')) c(code),
    lateral (select l2_normalize(avg(x.vector))::halfvec as v from (
      select e.vector from papers p join embeddings e on e.paper_id = p.id
      where p.categories[1] = any (ranking.with_aliases(array[c.code])) and not p.withdrawn
      order by md5(p.id::text) limit 500) x) m
    where m.v is not null;
  if keys is null then   -- no papers there either: the middle of everything
    keys := '{everything}';
    vectors := array[(select l2_normalize(avg(s::vector))::halfvec from unnest(sample) s)];
  end if;
  return ranking.build_interests(keys, vectors, array_fill(1::float8, array[cardinality(keys)]),
                                 array_fill(0::float8, array[cardinality(keys)]), sample);
end $$;

-- The plain list to beat: newest first in the chosen categories. arXiv IDs count upward.
create function local.newest(codes text[], exclude int[]) returns setof int language sql stable
set search_path = public as $$
  select p.id from papers p
  where p.layer = 'recent' and not p.withdrawn and p.id <> all (exclude)
    and (cardinality(codes) = 0 or p.categories && codes)
  order by p.published_at desc, p.arxiv_id desc limit 20
$$;

-- 20 from our ranking and 20 newest-first, shuffled. A paper in both lists is shown once.
create function public.build_test(paper_ids int[] default '{}', slider int default 2) returns int
language plpgsql security definer set search_path = public, extensions set statement_timeout = '60s' as $$
declare
  t local.testers := local.me();
  sample halfvec[]; tapped int[]; groups text[]; seed text := t.name || ':' || t.id; cards int;
begin
  perform 1 from local.testers x where x.id = t.id for update;   -- a double click must not build two
  select count(*) into cards from local.ratings r where r.tester_id = t.id;
  if cards > 0 then return cards; end if;
  if build_test.slider not between 1 and 5 then raise exception 'The slider goes from 1 to 5.'; end if;

  insert into local.starts (tester_id, kind, value, vector)
    select t.id, 'paper', e.paper_id::text, e.vector from embeddings e
    where e.paper_id = any (build_test.paper_ids[:48]) on conflict do nothing;
  select coalesce(array_agg(s.value::int), '{}') into tapped
    from local.starts s where s.tester_id = t.id and s.kind = 'paper';
  select coalesce(array_agg(distinct c.group_name), '{}') into groups from categories c
    where c.code = any (t.categories || array(select p.categories[1] from papers p where p.id = any (tapped)));

  sample := ranking.sample();
  insert into local.ratings (tester_id, position, paper_id, arxiv_id, layer, ours, newest)
    select t.id, row_number() over (order by md5(seed || ':' || p.id)) - 1, p.id, p.arxiv_id, p.layer, o.slot, n.id is not null
    from ranking.batch(local.interests_of(t.id, sample), build_test.slider, tapped, '{}', groups,
                       (now() at time zone 'utc')::date, seed, sample) o
    full join local.newest(ranking.with_aliases(t.categories), tapped) n(id) on n.id = o.paper_id
    join papers p on p.id = coalesce(o.paper_id, n.id);
  get diagnostics cards = row_count;
  update local.testers x set slider = build_test.slider where x.id = t.id;
  return cards;
end $$;

-- What the page may show. No date, arXiv ID, reason, or list name: each would give it away.
create function public.test_cards() returns table (
  card int, title text, abstract text, authors text[], more_authors int, category text, would_open boolean, known boolean)
language sql stable security definer set search_path = '' as $$
  select r.position, p.title, p.abstract, p.authors[:3], greatest(0, p.author_count - 3), c.name, r.would_open, r.known
  from local.ratings r join public.papers p on p.id = r.paper_id
  left join public.categories c on c.code = p.categories[1]
  where r.tester_id = (local.me()).id order by r.position
$$;

create function public.rate_card(card int, would_open boolean, known boolean default false) returns void
language plpgsql security definer set search_path = '' as $$
begin
  update local.ratings r set would_open = rate_card.would_open, known = coalesce(rate_card.known, false), rated_at = now()
    where r.tester_id = (local.me()).id and r.position = rate_card.card and rate_card.would_open is not null;
  if not found then raise exception 'No such card.'; end if;
end $$;

-- Signed-in people only (anonymous sign-in counts). Supabase grants new functions to everyone.
revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function test_status(), join_test(text, text, text[]), test_picks(int, int[]),
  build_test(int[], int), test_cards(), rate_card(int, boolean, boolean) to authenticated;

-- The friends' database password from migration 0002 is no longer needed.
drop policy tester_reads_papers on papers;
drop policy tester_reads_embeddings on embeddings;
drop policy tester_sees_lock on job_state;
drop policy tester_takes_lock on job_state;
revoke all on papers, embeddings, job_state, local.testers, local.starts, local.ratings from tester;
revoke all on schema public, extensions, local from tester;
do $$ begin
  alter role tester nologin password null;
  drop role tester;
exception when dependent_objects_still_exist then null;   -- another local database still mentions it
end $$;
