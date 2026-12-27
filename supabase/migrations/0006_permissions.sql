-- Supabase gives the public API every permission on every new table, leaving row-level security as
-- the only guard. Take those away, so forgetting one of the two is not enough to expose anything.
revoke all on all tables in schema public from anon, authenticated;
grant select on categories to anon, authenticated;

-- And for tables made later: nothing is open until a migration grants it (DESIGN.md section 10).
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke execute on functions from anon, authenticated;
