-- The recommendation system (DESIGN.md section 7, with the changes listed in PROGRESS.md).
-- It runs next to the data, so nothing large travels, and every client gets the same answer.
-- The `ranking` schema is internal: the public API cannot reach it.

-- arXiv's categories, filled from jobs/florilegium/categories.json by `florilegium migrate`.
create table categories (
  code        text primary key,
  canonical   text not null,   -- the same as code, except for six subjects with two names
  group_name  text not null,
  name        text not null,
  description text not null
);
alter table categories enable row level security;
create policy anyone_reads_categories on categories for select to anon, authenticated using (true);
grant select on categories to anon, authenticated;

create schema ranking;

create type ranking.interest as (
  total   extensions.vector,   -- weighted sum of its papers
  weight  float8,
  members text[]
);
create type ranking.candidate as (
  interest int, layer text, k int,   -- k: 0 is the nearest paper to the interest
  paper_id int, score float8,        -- no score: past the candidates, in the edge band
  vector extensions.halfvec
);
create type ranking.card as (
  paper_id int, layer text, slot text, interest int, score float8, reason text, vector extensions.halfvec
);

-- A repeatable stand-in for chance: the same seed always gives the same number from 0 to 1.
create function ranking.unit(seed text) returns float8 language sql immutable as $$
  select ('x' || substr(md5(seed), 1, 8))::bit(32)::bigint / 4294967296.0
$$;

create function ranking.with_aliases(codes text[]) returns text[] language sql stable
set search_path = public as $$
  select coalesce(array_agg(code), '{}') from categories where canonical = any (codes)
$$;

-- A fixed random sample of papers. gte-small puts almost every pair between 0.7 and 0.9, so a fixed
-- cutoff would mean something different for each subject. Comparing with this sample adapts.
create function ranking.sample() returns extensions.halfvec[] language sql stable
set search_path = public, extensions as $$
  select array_agg(e.vector order by e.paper_id)
  from (select paper_id from embeddings order by md5(paper_id::text) limit 2000) s
  join embeddings e using (paper_id)
$$;

-- The similarity to v that beats this share of the sample.
create function ranking.threshold(v extensions.halfvec, sample extensions.halfvec[], share float8)
returns float8 language sql immutable set search_path = public, extensions as $$
  select percentile_cont(share) within group (order by -(s <#> v)) from unnest(sample) s
$$;

create function ranking.scale(v extensions.halfvec, by float8) returns extensions.vector
language sql immutable set search_path = public, extensions as $$
  select v::vector * array_fill(by::real, array[vector_dims(v)])::vector
$$;

-- Section 7.1. Recalculated from scratch every time, so removing a like removes all of its effect.
-- Weights: save, repost, review 3; like, download, share, starting paper or topic 2; open, already
-- know 1; expand 0.5. "Not interested" does not belong here: it feeds `rejected` in batch() only.
create function ranking.build_interests(
  keys text[], vectors extensions.halfvec[], weights float8[], ages_in_days float8[],
  sample extensions.halfvec[]
) returns ranking.interest[] language plpgsql stable set search_path = public, extensions as $$
declare
  found_so_far ranking.interest[] := '{}';
  s record;
  near int; similarity float8; w float8; a int; b int;
begin
  for s in
    select * from unnest(keys, vectors, weights, ages_in_days) as t(key, vector, weight, age)
    order by age desc, key collate "C"
  loop
    w := s.weight * power(0.5, greatest(0, s.age) / 60);   -- half as much after 60 days
    continue when w <= 0;
    near := null;
    select i.n, -(l2_normalize(i.total) <#> s.vector::vector) into near, similarity
      from unnest(found_so_far) with ordinality i(total, weight, members, n) order by 2 desc, 1 limit 1;
    if near is not null and similarity >= ranking.threshold(
         l2_normalize(found_so_far[near].total)::halfvec, sample, 0.99) then
      found_so_far[near] := row(found_so_far[near].total + ranking.scale(s.vector, w),
        found_so_far[near].weight + w, found_so_far[near].members || s.key)::ranking.interest;
      continue;
    end if;
    found_so_far := found_so_far || row(ranking.scale(s.vector, w), w, array[s.key])::ranking.interest;
    if cardinality(found_so_far) > 12 then   -- merge the two most similar
      select x.n, y.n into a, b
        from unnest(found_so_far) with ordinality x(total, weight, members, n)
        join unnest(found_so_far) with ordinality y(total, weight, members, n) on x.n < y.n
        order by l2_normalize(x.total) <#> l2_normalize(y.total), x.n, y.n limit 1;
      found_so_far[a] := row(found_so_far[a].total + found_so_far[b].total,
        found_so_far[a].weight + found_so_far[b].weight,
        found_so_far[a].members || found_so_far[b].members)::ranking.interest;
      found_so_far := found_so_far[:b - 1] || found_so_far[b + 1:];
    end if;
  end loop;
  return found_so_far;
end $$;

-- Whole places in proportion to weights (largest remainder), with at least `minimum` each.
create function ranking.share(total int, weights float8[], minimum int default 0) returns int[]
language plpgsql immutable as $$
declare
  exact float8[]; places int[]; i int;
begin
  select array_agg(w / s.sum * total order by n),
         array_agg(greatest(floor(w / s.sum * total)::int, minimum) order by n)
    into exact, places
    from unnest(weights) with ordinality t(w, n), (select sum(w) from unnest(weights) w) s;
  while (select sum(p) from unnest(places) p) < total loop
    select n into i from unnest(exact, places) with ordinality t(e, p, n) order by e - p desc, n limit 1;
    places[i] := places[i] + 1;
  end loop;
  while (select sum(p) from unnest(places) p) > total loop   -- only when minimums went over
    select n into i from unnest(exact, places) with ordinality t(e, p, n)
      where p > minimum order by p - e desc, n limit 1;
    exit when i is null;
    places[i] := places[i] - 1;
  end loop;
  return places;
end $$;

-- One interest's nearest papers from one layer, scored (section 7.3), plus the edge band after them.
--
-- The penalty for resembling a rejected paper is 0 to 1, compared with papers in general: nothing
-- until closer than 95% of the sample, full at 100%. Ranking within the candidates instead would
-- always punish the nearest one, even when nothing resembles the rejected paper.
create function ranking.candidates(
  v extensions.halfvec, interest int, which text, exclude int[], rejected extensions.halfvec[],
  sample extensions.halfvec[], today date, cut int
) returns ranking.candidate[] language sql stable set search_path = public, extensions as $$
  with near as materialized (
    select e.paper_id, e.vector <#> v as distance
    from embeddings e join papers p on p.id = e.paper_id
    where p.layer = which and not p.withdrawn and e.paper_id <> all (exclude)
    order by 2 limit cut * 3
  ), ranked as (
    select paper_id, (row_number() over (order by distance, paper_id) - 1)::int as k,
           least(cut, count(*) over ())::int as candidates
    from near
  ), rejects as materialized (   -- sorted once, then each candidate only needs a quick lookup
    select r as vector, array(select s <#> r from unnest(sample) s order by 1) as distances
    from unnest(rejected) r
  )
  select coalesce(array_agg(row(interest, which, r.k, r.paper_id,
    case when r.k < cut then
      1 - r.k::float8 / greatest(1, r.candidates - 1)   -- closeness is a rank, not the raw similarity
      + case which when 'recent' then 0.3 * power(0.5, greatest(0, today - p.published_at) / 14.0)
                   else 0.2 * coalesce(p.influence, 0) end
      - 0.5 * coalesce((select max(least(1, greatest(0,
          (0.05 - width_bucket(e.vector <#> x.vector, x.distances)::float8 / cardinality(x.distances)) / 0.05)))
          from rejects x), 0)
    end, e.vector)::ranking.candidate order by r.k), '{}')
  from ranked r join papers p on p.id = r.paper_id join embeddings e on e.paper_id = r.paper_id
$$;

-- Already chosen, or nearly the same paper as one that is. 0.95 is closer than 99% of papers are to
-- their own nearest neighbor.
create function ranking.repeats(id int, v extensions.halfvec, chosen ranking.card[]) returns boolean
language sql immutable set search_path = public, extensions as $$
  select exists (select 1 from unnest(chosen) c where c.paper_id = id or -(c.vector <#> v) >= 0.95)
$$;

-- Add the best `places` papers from a pool. Fewer are added if the pool runs out.
create function ranking.take(pool ranking.candidate[], chosen ranking.card[], places int)
returns ranking.card[] language plpgsql immutable as $$
declare c record;
begin
  if places <= 0 then return chosen; end if;
  for c in select * from unnest(pool) p where p.score is not null order by p.score desc, p.k loop
    continue when ranking.repeats(c.paper_id, c.vector, chosen);
    chosen := chosen || row(c.paper_id, c.layer, 'interest', c.interest, c.score,
      case c.layer when 'recent' then 'similar' else 'classic' end, c.vector)::ranking.card;
    places := places - 1;
    exit when places = 0;
  end loop;
  return chosen;
end $$;

-- A paper from a subject group the person has not touched. Classics: only well-known ones.
create function ranking.another_field(groups text[], which text, exclude int[], seed text) returns int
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
      where p.layer = which and not p.withdrawn and coalesce(p.influence, 1) >= 0.7 and p.id <> all (exclude)
        and p.categories[1] = any (array(select code from categories where group_name = g))
      order by md5(p.arxiv_id || seed) limit 1;
    if id is not null then return id; end if;
  end loop;
  return null;
end $$;

-- The next 20 cards (section 7.3). `slider` is 1 (mostly new) to 5 (mostly classics); `exclude`
-- holds seen, known, and already loaded papers.
create function ranking.batch(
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
  directions halfvec[]; recent ranking.candidate[]; classic ranking.candidate[];
  recents ranking.candidate[] := '{}'; oldies ranking.candidate[] := '{}';
  chosen ranking.card[] := '{}'; pick ranking.candidate;
  i int; n int; before int; short int; missing int := 0; widen int := 2; x float8; which text; other int;
begin
  if coalesce(cardinality(interests), 0) = 0 then raise exception 'a person needs at least one interest'; end if;
  select array_agg(l2_normalize(t.total)::halfvec order by t.n), array_agg(sqrt(t.weight) order by t.n)
    into directions, roots from unnest(interests) with ordinality t(total, weight, members, n);

  -- Each interest gets places by the square root of its weight, so a strong one cannot take over.
  places := ranking.share(17, roots, 1);
  classic_places := ranking.share(
    classics - (field_layer = 'classic')::int - 2 * (edge_layer = 'classic')::int, places::float8[]);
  for i in 1 .. cardinality(interests) loop
    recent := ranking.candidates(directions[i], i, 'recent', exclude, rejected, sample, today, 200);
    classic := ranking.candidates(directions[i], i, 'classic', exclude, rejected, sample, today, 100);
    recents := recents || recent;
    oldies := oldies || classic;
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
    pick := null;
    foreach which in array array[edge_layer, 'recent', 'classic'] loop
      select c.* into pick from unnest(case which when 'recent' then recents else oldies end) c
        where c.interest = i and c.score is null and not ranking.repeats(c.paper_id, c.vector, chosen)
        order by md5(seed || ':edge' || n || ':' || c.paper_id) limit 1;
      exit when pick.paper_id is not null;
    end loop;
    if pick.paper_id is null then missing := missing + 1;
    else chosen := chosen || row(pick.paper_id, pick.layer, 'edge', i, 0, 'different', pick.vector)::ranking.card;
    end if;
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
        chosen := ranking.take(ranking.candidates(directions[i], i, which, exclude, rejected, sample, today,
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
