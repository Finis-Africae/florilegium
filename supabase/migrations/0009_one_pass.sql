-- The feed for people with many interests, which took 20 to 50 seconds on Supabase and 2 on a laptop.
--
-- 1. Passing the sample of 2,000 papers (1.5 MB) to a function costs 35 ms there, and it happened for
--    every like. Now `sample` can be null, which means: read ranking.sample_vectors.
-- 2. A batch searched all papers up to 24 times (each interest, new and classic) and carried every
--    candidate's vector around, spilling to disk. Now one pass serves every interest, and a vector is
--    read only when a paper is about to be chosen.
--
-- The rules are the same and so are the results: see test_one_pass_gives_the_same_batch.

-- The similarity to v that beats this share of the sample.
create or replace function ranking.threshold(v extensions.halfvec, sample extensions.halfvec[], share float8)
returns float8 language sql stable set search_path = public, extensions as $$
  select percentile_cont(share) within group (order by -(x.s <#> v))
  from (select unnest(sample) as s union all select vector from ranking.sample_vectors where sample is null) x
$$;

-- Every interest's nearest papers in both layers, scored: what ranking.candidates returns for each,
-- together, without vectors, and ordered by interest, layer, and nearness.
create function ranking.search(
  directions extensions.halfvec[], exclude int[], rejected extensions.halfvec[], sample extensions.halfvec[], today date
) returns ranking.candidate[] language plpgsql stable set search_path = public, extensions as $$
declare
  pool ranking.candidate[] := '{}'; part ranking.candidate[];
  waiting int[] := array(select generate_subscripts(directions, 1));   -- interests still being searched
  recents int; classics int; wide float8 := 2; near text; done int[]; r float8[]; c float8[];
begin
  select count(*) filter (where p.layer = 'recent'), count(*) filter (where p.layer = 'classic') into recents, classics
    from papers p where p.layer in ('recent', 'classic') and not p.withdrawn;
  while cardinality(waiting) > 0 loop
    -- How near a paper must be to matter. The sample says which distance about twice as many papers as
    -- we need are under. If that turns out too strict for an interest, it goes around again.
    select array_agg(t.r order by t.n), array_agg(t.c order by t.n) into r, c from (
      select w.n, percentile_cont(least(1, wide * 600 / greatest(recents, 1))) within group (order by d.x) as r,
                  percentile_cont(least(1, wide * 300 / greatest(classics, 1))) within group (order by d.x) as c
      from unnest(waiting) with ordinality w(i, n), lateral (
        select s <#> directions[w.i] as x from unnest(sample) s
        union all select z.vector <#> directions[w.i] from ranking.sample_vectors z where sample is null) d
      group by w.n) t;
    if wide * 600 >= recents then r := array_fill('infinity'::float8, array[cardinality(waiting)]); end if;
    if wide * 300 >= classics then c := array_fill('infinity'::float8, array[cardinality(waiting)]); end if;
    -- Written out for each interest, because comparing inside a loop would cost more than the comparison.
    select string_agg(format('(e.vector <#> %L::halfvec) <= case p.layer when ''recent'' then %L::float8 else %L::float8 end',
                             directions[w.i], r[w.n], c[w.n]), ' or ' order by w.n)
      into near from unnest(waiting) with ordinality w(i, n);
    execute format($q$
      with hits as materialized (
        select w.i, p.layer, e.paper_id, p.published_at, p.influence, e.vector <#> w.v as distance
        from embeddings e join papers p on p.id = e.paper_id
        cross join lateral unnest($1, $2, $3, $4) w(i, v, r, c)
        where p.layer in ('recent', 'classic') and not p.withdrawn and e.paper_id not in (select unnest($5)) and (%s)
          and e.vector <#> w.v <= case p.layer when 'recent' then w.r else w.c end
      ), ranked as (
        select h.*, case h.layer when 'recent' then 200 else 100 end as cut,
               row_number() over (partition by h.i, h.layer order by h.distance, h.paper_id) - 1 as k,
               count(*) over (partition by h.i, h.layer) as found
        from hits h
      ), full_enough as (
        select w.i from unnest($1, $3, $4) w(i, r, c)
        where (w.r = 'infinity' or exists (select 1 from ranked x where x.i = w.i and x.layer = 'recent' and x.found >= 600))
          and (w.c = 'infinity' or exists (select 1 from ranked x where x.i = w.i and x.layer = 'classic' and x.found >= 300))
      ), rejects as materialized (
        select x as vector, array(select s <#> x from unnest($7) s
          union all select z.vector <#> x from ranking.sample_vectors z where $7 is null order by 1) as distances from unnest($6) x
      )
      select (select coalesce(array_agg(f.i), '{}') from full_enough f), coalesce(array_agg(row(x.i, x.layer, x.k, x.paper_id,
        case when x.k < x.cut then
          1 - x.k::float8 / greatest(1, least(x.cut, x.found) - 1)
          + case x.layer when 'recent' then 0.3 * power(0.5, greatest(0, $8 - x.published_at) / 14.0)
                         else 0.2 * coalesce(x.influence, 0) end
          - 0.5 * coalesce((select max(least(1, greatest(0,
              (0.05 - width_bucket(e.vector <#> j.vector, j.distances)::float8 / cardinality(j.distances)) / 0.05)))
              from rejects j, embeddings e where e.paper_id = x.paper_id), 0)
        end, null)::ranking.candidate order by x.i, x.layer, x.k), '{}')
      from ranked x where x.k < x.cut * 3 and x.i in (select f.i from full_enough f) $q$, near)
      into done, part
      using waiting, array(select directions[w.i] from unnest(waiting) with ordinality w(i, n) order by w.n), r, c, exclude, rejected, sample, today;
    pool := pool || part;
    waiting := array(select w from unnest(waiting) w where w <> all (done) order by w);
    wide := wide * 3;
  end loop;
  return pool;
end $$;

-- As before, but reads a vector only for the papers it is about to choose.
create or replace function ranking.take(pool ranking.candidate[], chosen ranking.card[], places int)
returns ranking.card[] language plpgsql stable set search_path = public, extensions as $$
declare c record; v halfvec;
begin
  if places <= 0 then return chosen; end if;
  for c in select p.interest, p.layer, p.k, p.paper_id, p.score from unnest(pool) p where p.score is not null order by p.score desc, p.k loop
    select e.vector into v from embeddings e where e.paper_id = c.paper_id;
    continue when ranking.repeats(c.paper_id, v, chosen);
    chosen := chosen || row(c.paper_id, c.layer, 'interest', c.interest, c.score,
      case c.layer when 'recent' then 'similar' else 'classic' end, v)::ranking.card;
    places := places - 1;
    exit when places = 0;
  end loop;
  return chosen;
end $$;

-- The next 20 cards (section 7.3). `slider` is 1 (mostly new) to 5 (mostly classics); `exclude`
-- holds seen, known, and already loaded papers.
create or replace function ranking.batch(
  interests ranking.interest[], slider int, exclude int[], rejected extensions.halfvec[],
  groups text[], today date, seed text, sample extensions.halfvec[]
) returns table (ord int, paper_id int, layer text, slot text, interest int, score float8, reason text)
language plpgsql stable set search_path = public, extensions as $$
#variable_conflict use_column
declare
  classics int := (array[2, 5, 8, 12, 17])[slider];   -- of 20, the "something different" cards included
  field_layer text := case when ranking.unit(seed || ':field') < 0.75 then 'classic' else 'recent' end;
  edge_layer text := case when classics > 10 then 'classic' else 'recent' end;
  roots float8[]; places int[]; classic_places int[];
  directions halfvec[]; pool ranking.candidate[]; recent ranking.candidate[]; classic ranking.candidate[];
  chosen ranking.card[] := '{}'; pick record; v halfvec; found boolean;
  i int; n int; before int; short int; missing int := 0; widen int := 2; x float8; which text; other int;
begin
  if coalesce(cardinality(interests), 0) = 0 then raise exception 'a person needs at least one interest'; end if;
  select array_agg(l2_normalize(t.total)::halfvec order by t.n), array_agg(sqrt(t.weight) order by t.n)
    into directions, roots from unnest(interests) with ordinality t(total, weight, members, n);

  -- Each interest gets places by the square root of its weight, so a strong one cannot take over.
  places := ranking.share(17, roots, 1);
  classic_places := ranking.share(
    classics - (field_layer = 'classic')::int - 2 * (edge_layer = 'classic')::int, places::float8[]);
  pool := ranking.search(directions, exclude, rejected, sample, today);
  for i in 1 .. cardinality(interests) loop
    recent := array(select c from unnest(pool) c where c.interest = i and c.layer = 'recent' and c.score is not null);
    classic := array(select c from unnest(pool) c where c.interest = i and c.layer = 'classic' and c.score is not null);
    before := cardinality(chosen);
    chosen := ranking.take(classic, chosen, classic_places[i]);
    chosen := ranking.take(recent, chosen, places[i] - (cardinality(chosen) - before));   -- fills any gap
    chosen := ranking.take(classic, chosen, places[i] - (cardinality(chosen) - before));
    missing := missing + places[i] - (cardinality(chosen) - before);
  end loop;

  -- Two near the edge of an interest.
  for n in 1 .. 2 loop
    x := ranking.unit(seed || ':edge' || n) * (select sum(r) from unnest(roots) r);
    select t.n into i from (select r.n, sum(r.r) over (order by r.n) as upto
      from unnest(roots) with ordinality r(r, n)) t where t.upto > x order by t.n limit 1;
    i := coalesce(i, cardinality(roots));
    found := false;
    foreach which in array array[edge_layer, 'recent', 'classic'] loop
      for pick in select c.paper_id, c.layer from unnest(pool) c where c.interest = i and c.layer = which and c.score is null
                  order by md5(seed || ':edge' || n || ':' || c.paper_id) loop
        select e.vector into v from embeddings e where e.paper_id = pick.paper_id;
        continue when ranking.repeats(pick.paper_id, v, chosen);
        chosen := chosen || row(pick.paper_id, pick.layer, 'edge', i, 0, 'different', v)::ranking.card;
        found := true;
        exit;
      end loop;
      exit when found;
    end loop;
    if not found then missing := missing + 1; end if;
  end loop;

  -- One from another field.
  exclude := exclude || array(select c.paper_id from unnest(chosen) c);
  other := coalesce(ranking.another_field(groups, field_layer, exclude, seed),
                    ranking.another_field(groups, 'recent', exclude, seed));
  if other is null then missing := missing + 1;
  else
    select chosen || row(p.id, p.layer, 'field', null, 0, 'different', e.vector)::ranking.card into chosen
      from papers p join embeddings e on e.paper_id = p.id where p.id = other;
  end if;

  -- The feed never ends: look further out until the batch is full.
  while missing > 0 and widen <= 64 loop
    for i in 1 .. cardinality(interests) loop
      foreach which in array array['classic', 'recent'] loop
        continue when missing = 0;
        before := cardinality(chosen);
        chosen := ranking.take(ranking.candidates(directions[i], i, which, exclude, rejected, coalesce(sample, ranking.sample()), today,
          widen * case which when 'recent' then 200 else 100 end), chosen, missing);
        missing := missing - (cardinality(chosen) - before);
      end loop;
    end loop;
    widen := widen * 2;
  end loop;

  -- Alternate between interests, best first, with the "different" cards spread through.
  return query
  with cards as (
    select u.*, row_number() over (order by u.score desc, u.n) as place, count(*) over () as size
    from unnest(chosen) with ordinality u(paper_id, layer, slot, interest, score, reason, vector, n)
  ), turns as (
    select c.*, row_number() over (partition by c.interest order by c.place) as turn,
           min(c.place) over (partition by c.interest) as queue
    from cards c where c.slot = 'interest'
  ), main as (
    select t.*, row_number() over (order by t.turn, t.queue) as nth from turns t
  ), apart as (
    select c.*, row_number() over (order by c.n) as nth, count(*) over () as total
    from cards c where c.slot <> 'interest'
  ), fixed as (
    select a.*, least(a.size - a.total + a.nth - 1, a.nth * 20 / (a.total + 1)) as position from apart a
  ), free as (
    select g as position, row_number() over (order by g) as nth
    from generate_series(0, (select max(c.size) from cards c) - 1) g
    where g not in (select f.position from fixed f)
  )
  select f.position::int, f.paper_id, f.layer, f.slot, f.interest, f.score, f.reason from fixed f
  union all
  select free.position::int, m.paper_id, m.layer, m.slot, m.interest, m.score, m.reason
    from main m join free on free.nth = m.nth
  order by 1;
end $$;

-- As before, with the stored sample.
-- The next 20 cards. `loaded` holds cards the app already has but the person has not seen yet.
create or replace function public.feed(loaded int[] default '{}') returns jsonb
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
  if not exists (select 1 from ranking.sample_vectors) then sample := ranking.sample(); end if;   -- null: the stored one
  select array_agg(s.key order by s.key), array_agg(s.vector order by s.key), array_agg(s.weight order by s.key), array_agg(s.age order by s.key)
    into keys, vectors, weights, ages from app.signals(me.user_id) s;
  interests := case when keys is null then ranking.from_categories(me.categories, coalesce(sample, ranking.sample()))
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
