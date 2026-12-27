-- The free plan has 500 MB of memory and the papers table does not fit. Everything the ranking reads
-- now comes from embeddings and two small indexes, so only the chosen cards' text needs the table.

drop index papers_layer;
create index papers_layer on papers (layer, id) include (published_at, influence) where not withdrawn;
-- `categories` is included because Postgres cannot otherwise answer from an index on categories[1].
drop index papers_primary;
create index papers_primary on papers ((categories[1]), layer) include (id, influence, categories) where not withdrawn;

-- The fixed sample, stored: 2 MB instead of 2,000 scattered reads for every person.
create table ranking.sample_vectors (
  paper_id int primary key,
  vector   extensions.halfvec(384) not null
);
create function ranking.refresh_sample() returns void language plpgsql set search_path = '' as $$
begin
  if (select count(*) from public.embeddings) < 2000 then return; end if;
  delete from ranking.sample_vectors where true;
  insert into ranking.sample_vectors
    select e.paper_id, e.vector from public.embeddings e
    where e.paper_id in (select paper_id from public.embeddings order by md5(paper_id::text) limit 2000);
end $$;
create or replace function ranking.sample() returns extensions.halfvec[] language sql stable
set search_path = public, extensions as $$
  select coalesce(
    (select array_agg(vector order by paper_id) from ranking.sample_vectors),
    (select array_agg(e.vector order by e.paper_id)
     from (select paper_id from embeddings order by md5(paper_id::text) limit 2000) s join embeddings e using (paper_id)))
$$;

-- As before, but dates and influence come from the index during the search.
create or replace function ranking.candidates(
  v extensions.halfvec, interest int, which text, exclude int[], rejected extensions.halfvec[],
  sample extensions.halfvec[], today date, cut int
) returns ranking.candidate[] language sql stable set search_path = public, extensions as $$
  with near as materialized (
    select e.paper_id, p.published_at, p.influence, e.vector <#> v as distance
    from embeddings e join papers p on p.id = e.paper_id
    where p.layer = which and not p.withdrawn and e.paper_id <> all (exclude)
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
      where p.layer = which and not p.withdrawn and coalesce(p.influence, 1) >= 0.7 and p.id <> all (exclude)
        and p.categories[1] = any (array(select code from categories where group_name = g))
      order by md5(p.id || seed) limit 1;   -- by ID, which is in the index
    if id is not null then return id; end if;
  end loop;
  return null;
end $$;

-- Asked for by Supabase's security check. The public API cannot reach these.
alter function ranking.unit(text) set search_path = '';
alter function ranking.share(int, float8[], int) set search_path = '';
alter function ranking.take(ranking.candidate[], ranking.card[], int) set search_path = '';

-- The page calls this while people are tapping papers, so the search is fast by the time they finish.
create function public.warm_up() returns void language plpgsql stable security definer
set search_path = public, extensions set statement_timeout = '60s' as $$
begin
  perform local.me();   -- only for people who joined
  perform count(*) from embeddings e where e.vector <#> (select s.vector from ranking.sample_vectors s limit 1) > 2;
  perform count(*) from papers p where p.layer in ('recent', 'classic') and not p.withdrawn and p.influence > 2;
end $$;
revoke execute on function public.warm_up() from public, anon;
grant execute on function public.warm_up() to authenticated;

-- If the connection drops, the work continues and the page picks up the result.
alter function public.build_test(int[], int) set statement_timeout = '150s';

select ranking.refresh_sample();
