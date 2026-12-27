"""Plain-text reports: storage and blind test results."""

from . import blindtest, db
from .ingest import SIZE_LIMIT_MB

FREE_LIMIT_MB = 500
HOSTED_BASE_MB = 60  # a new hosted project already uses 40 to 60 MB (Supabase docs)


def size(conn) -> str:
    rows = conn.execute(
        "select c.relname, pg_relation_size(c.oid) + coalesce(pg_relation_size(nullif(c.reltoastrelid, 0)), 0)"
        " from pg_class c join pg_namespace n on n.oid = c.relnamespace"
        " where n.nspname = 'public' and c.relkind in ('r', 'i') order by 2 desc").fetchall()
    counts = conn.execute("select layer, count(*) from papers group by 1 order by 1").fetchall()
    ours = sum(r[1] for r in rows) / 1e6
    base, note = HOSTED_BASE_MB, "(upper end)"
    if db.is_hosted():
        base, note = db.total_bytes(conn) / 1e6 - ours, "(measured)"
    hosted = ours + base
    lines = [f"{name:24}{n / 1e6:8.1f} MB" for name, n in rows if n > 100_000]
    return "\n".join([
        "Papers: " + ", ".join(f"{n:,} {layer}" for layer, n in counts), *lines,
        f"{'our data':24}{ours:8.1f} MB",
        f"{'Supabase itself':24}{base:8.1f} MB {note}",
        f"{'as Supabase counts it':24}{hosted:8.1f} MB of {FREE_LIMIT_MB}; our own limit is {SIZE_LIMIT_MB}",
    ])


def ratings(conn) -> str:
    r = blindtest.report(conn)
    if not r["people"]:
        return "No ratings yet. Start the page with: florilegium serve"
    show = lambda pair: f"{pair[0]}/{pair[1]}"
    lines = [f"{'tester':16}{'rated':>8}{'ours':>8}{'newest':>8}{'ours, new':>11}{'classics':>10}{'different':>11}{'known':>7}"]
    for p in r["people"]:
        lines.append(f"{p['name'][:15]:16}{p['rated']:>5}/{p['cards']}{show(p['ours']):>8}{show(p['newest']):>8}"
                     f"{show(p['ours_new_only']):>11}{show(p['ours_classics']):>10}{show(p['ours_different']):>11}{p['known']:>7}")
    lines.append(f"\nFinished: {r['finished']}. Clear wins (at least {blindtest.LEAD} more of 20): {r['clear_wins']}.")
    verdict = {None: "no finished testers yet", True: "GO", False: "NOT YET: tune the model or scoring"}[r["go"]]
    return "\n".join([*lines, f"Decision by section 7.5: {verdict}"])
