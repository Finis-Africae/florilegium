-- Two small indexes, so finding papers by category or date does not read the whole table.
create index if not exists papers_primary on papers ((categories[1]), layer) where not withdrawn;
create index if not exists papers_newest on papers (published_at desc, arxiv_id desc)
  where layer = 'recent' and not withdrawn;
