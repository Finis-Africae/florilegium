"""Plain-text reports: storage and blind test results."""

from . import db
from .ingest import SIZE_LIMIT_MB

FREE_LIMIT_MB = 500
HOSTED_BASE_MB = 60  # a new hosted project already uses 40 to 60 MB (Supabase docs)
LEAD = 4  # "clearly more": at least this many extra "would open" marks out of 20
MINIMUM = 8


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
    lines = [f"{name:24}{n / 1e6:8.1f} MB" for name, n in rows if n > 100_000]
    return "\n".join([
        "Papers: " + ", ".join(f"{n:,} {layer}" for layer, n in counts), *lines,
        f"{'our data':24}{ours:8.1f} MB",
        f"{'Supabase itself':24}{base:8.1f} MB {note}",
        f"{'as Supabase counts it':24}{ours + base:8.1f} MB of {FREE_LIMIT_MB}; our own limit is {SIZE_LIMIT_MB}",
    ])


def results(conn) -> dict:
    """Per tester and overall. Only finished testers count toward the decision (section 7.5)."""
    people = []
    for tid, name, slider in conn.execute("select id, name, slider from local.testers order by id").fetchall():
        rows = conn.execute("select layer, ours, newest, would_open, known from local.ratings"
                            " where tester_id = %s", (tid,)).fetchall()
        if not rows:
            continue

        def tally(keep, rows=rows) -> tuple[int, int]:
            chosen = [r for r in rows if keep(r)]
            return sum(bool(r[3]) for r in chosen), len(chosen)

        ours, plain = tally(lambda r: r[1]), tally(lambda r: r[2])
        rated = sum(r[3] is not None for r in rows)
        people.append({
            "name": name, "slider": slider, "cards": len(rows), "rated": rated, "known": sum(r[4] for r in rows),
            "ours": ours, "newest": plain,
            "ours_new_only": tally(lambda r: r[1] and r[0] == "recent"),
            "ours_classics": tally(lambda r: r[1] and r[0] == "classic"),
            "ours_different": tally(lambda r: r[1] in ("edge", "field")),
            "finished": rated == len(rows),
            "clear_win": ours[0] - plain[0] >= LEAD,
            "enough": ours[0] >= MINIMUM,
        })
    done = [p for p in people if p["finished"]]
    wins = sum(p["clear_win"] for p in done)
    return {"people": people, "finished": len(done), "clear_wins": wins,
            "go": (wins * 2 > len(done) and all(p["enough"] for p in done)) if done else None}


def ratings(conn) -> str:
    r = results(conn)
    joined = conn.execute("select count(*) from local.testers").fetchone()[0]
    if not r["people"]:
        return f"No ratings yet. {joined} joined. Create a link for friends with: florilegium invite"
    show = lambda pair: f"{pair[0]}/{pair[1]}"
    lines = [f"{'tester':16}{'rated':>8}{'ours':>8}{'newest':>8}{'ours, new':>11}{'classics':>10}{'different':>11}{'known':>7}"]
    for p in r["people"]:
        lines.append(f"{p['name'][:15]:16}{p['rated']:>5}/{p['cards']}{show(p['ours']):>8}{show(p['newest']):>8}"
                     f"{show(p['ours_new_only']):>11}{show(p['ours_classics']):>10}{show(p['ours_different']):>11}{p['known']:>7}")
    lines.append(f"\nJoined: {joined}. Finished: {r['finished']}. Clear wins (at least {LEAD} more of 20): {r['clear_wins']}.")
    verdict = {None: "no finished testers yet", True: "GO", False: "NOT YET: tune the model or scoring"}[r["go"]]
    return "\n".join([*lines, f"Decision by section 7.5: {verdict}"])
