// Adds typed topics and arXiv links to a person's starting points: in the app when the request says
// `app: true`, otherwise in the blind test. It lives here, not in the database, because Supabase only offers the embedding model (gte-small) to Edge Functions.
import postgres from "npm:postgres@3.4.7";
import { arxivId, paperText, squash } from "./parse.ts";

const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, { max: 2, prepare: false, idle_timeout: 20 });
// deno-lint-ignore no-explicit-any
const model = new (globalThis as any).Supabase.ai.Session("gte-small");
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type",
  "Access-Control-Allow-Methods": "POST",
};
const reply = (body: unknown, status = 200) => Response.json(body, { status, headers: CORS });

const embed = async (text: string) =>
  JSON.stringify(Array.from(await model.run(text, { mean_pool: true, normalize: true }) as number[]));

/** Who is asking, checked by Supabase's sign-in service. */
async function userId(req: Request): Promise<string | null> {
  const r = await fetch(`${Deno.env.get("SUPABASE_URL")}/auth/v1/user`, {
    headers: { apikey: req.headers.get("apikey") ?? "", Authorization: req.headers.get("Authorization") ?? "" },
  });
  return r.ok ? (await r.json()).id : null;
}

/** One arXiv request, waiting for our turn on the lock the daily job also uses (DESIGN.md 6.1). */
const askArxiv = (id: string) =>
  sql.begin(async (tx) => {
    await tx`set local lock_timeout = '20s'`;
    await tx`select 1 from public.job_state where name = 'arxiv_lock' for update`;
    const [{ wait }] = await tx`select greatest(0, extract(epoch from
      updated_at + interval '3.2 seconds' - clock_timestamp()))::float8 as wait from public.job_state where name = 'arxiv_lock'`;
    await new Promise((done) => setTimeout(done, Math.min(wait, 4) * 1000));
    await tx`update public.job_state set updated_at = clock_timestamp() where name = 'arxiv_lock'`;
    const r = await fetch(`https://export.arxiv.org/api/query?id_list=${encodeURIComponent(id)}&max_results=1`, {
      headers: { "User-Agent": "florilegium/0.1 (paper discovery; open source)" },
      signal: AbortSignal.timeout(20_000),
    });
    return r.ok ? paperText(await r.text()) : null;
  });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  try {
    const uid = await userId(req);
    const { text, app } = await req.json();
    const [me] = !uid ? [] : app
      ? await sql`select user_id as id, false as built from public.profiles where user_id = ${uid}`
      : await sql`select t.id, exists (select 1 from local.ratings r where r.tester_id = t.id) as built
                  from local.testers t where t.user_id = ${uid}`;
    const add = (kind: string, value: string, label: string, vector: string) => app
      ? sql`select app.add_start(${me.id}, ${kind}, ${value}, ${label}, ${vector}::text::extensions.halfvec)`
      : sql`select local.add_start(${me.id}, ${kind}, ${value}, ${vector}::text::extensions.halfvec)`;
    if (!me) return reply({ message: "Open your invite link first." }, 403);
    if (me.built) return reply({ message: "Your papers are already chosen." }, 409);

    const lines = String(text ?? "").slice(0, 4000).split("\n").map(squash).filter(Boolean).slice(0, 12);
    const not_found: string[] = [];
    for (const line of lines) {
      const id = arxivId(line);
      if (!id) {
        const topic = line.slice(0, 300);
        await add("topic", topic, topic, await embed(topic));
        continue;
      }
      const [stored] = await sql`select p.id::text as id, p.title, e.vector::text as vector from public.papers p
        join public.embeddings e on e.paper_id = p.id where p.arxiv_id = ${id}`;
      if (stored) { await add("paper", stored.id, stored.title, stored.vector); continue; }
      const paper = await askArxiv(id);
      if (paper) await add("link", id, paper.split("\n")[0], await embed(paper));
      else not_found.push(line);
    }
    return reply({ added: lines.length - not_found.length, not_found });
  } catch (e) {
    if ((e as { code?: string }).code === "P0001") return reply({ message: (e as Error).message }, 400); // ours, meant for people
    console.error(e);
    return reply({ message: "Could not add your topics. Try again." }, 500);
  }
});
