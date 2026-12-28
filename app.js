const app = document.getElementById("app");
const invite = new URLSearchParams(location.hash.slice(1)).get("invite") || "";
const state = { chosen: new Set(), tapped: new Set(), shown: [], page: 0, cards: [], at: 0 };
const math = (s) => MathText.render(s, katex);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const $ = (id) => document.getElementById(id);

async function busy(button, label, work) {
  const before = button.textContent;
  button.disabled = true; button.textContent = label;
  app.querySelector(".error")?.remove();
  try { await work(); } catch (e) {
    button.disabled = false; button.textContent = before;
    button.insertAdjacentHTML("afterend", `<p class="error" role="alert">${esc(e.message)}</p>`);
  }
}
function toggle(button, set, value) {
  if (!set.delete(value)) set.add(value);
  button.setAttribute("aria-pressed", set.has(value));
}

async function fields() {
  if (!invite) {
    app.innerHTML = `<h1>Florilegium</h1><p>This page is for people taking part in our paper rating test. Please open the full link you were sent.</p>`;
    return;
  }
  const groups = new Map();
  for (const c of await API.categories()) {
    if (c.code === c.canonical) groups.set(c.group_name, [...(groups.get(c.group_name) || []), c]);
  }
  app.innerHTML = `<h1>Would you open it?</h1>
    <p class="note">You will see up to 40 papers and say whether you would open each one. It takes about ten minutes. You can stop and come back later in this same browser.</p>
    <h2><label for="name">Your name</label></h2><input id="name" type="text" maxlength="40" autocomplete="off">
    <p class="note">Only the people running the test see it.</p>
    <h2>What are you curious about?</h2><p class="note">Choose any number of fields. Choose none to be surprised.</p>
    ${[...groups].map(([g, cs]) => `<details><summary>${esc(g)}</summary><div class="chips">${cs.map((c) =>
      `<button class="chip" aria-pressed="false" data-code="${esc(c.code)}" title="${esc(c.description)}">${esc(c.name)}</button>`).join("")}</div></details>`).join("")}
    <div class="row"><button class="main" id="next">Continue</button></div>`;
  app.querySelectorAll(".chip").forEach((b) => { b.onclick = () => toggle(b, state.chosen, b.dataset.code); });
  $("next").onclick = (e) => busy(e.target, "One moment…", async () => {
    if (!$("name").value.trim()) throw new Error("Enter a name.");
    await API.signIn();
    await API.call("join_test", { invite, name: $("name").value, categories: [...state.chosen] });
    await picks();
  });
}

// Choosing can outlast a connection on the free plan. The database keeps working, so check back.
async function build(args) {
  try { return await API.call("build_test", args); } catch (e) {
    if (e.status && e.status < 500) throw e; // a real answer, such as "Open your invite link first."
    for (const end = Date.now() + 150_000; Date.now() < end;) {
      await new Promise((done) => setTimeout(done, 4000));
      const me = await API.call("test_status").catch(() => ({}));
      if (me.cards) return;
    }
    throw new Error("This is taking too long. Wait a minute and try again.");
  }
}

const pickHtml = (p) => `<button class="pick" aria-pressed="false" data-id="${p.id}"><span>${math(p.title)}</span><small>${math(p.abstract)}</small></button>`;

async function picks() {
  const first = await API.call("test_picks", { page: 0, shown: [] });
  state.shown = first.map((p) => p.id); scrollTo(0, 0);
  API.call("warm_up").catch(() => {}); // not waited for: it only makes the next step faster
  app.innerHTML = `<h1>Tap what looks interesting</h1>
    <p class="note">At least three, if you can. This matters more than the fields you chose.</p>
    <div id="list">${first.map(pickHtml).join("")}</div><div class="row"><button id="more">Show 12 more</button></div>
    <h2><label for="text">Anything specific? (optional)</label></h2>
    <p class="note">One topic or arXiv link per line, such as “epigenetic memory”.</p><textarea id="text" rows="3" maxlength="4000"></textarea>
    <h2>New papers or classics?</h2><fieldset>${["Mostly new", "Lean new", "Balanced", "Lean classic", "Mostly classics"].map((l, i) =>
      `<label><input type="radio" name="slider" value="${i + 1}" ${i === 1 ? "checked" : ""}> ${l}</label>`).join("")}</fieldset>
    <div class="row"><button class="main" id="go">Start rating</button></div>`;
  $("list").onclick = (e) => { const b = e.target.closest(".pick"); if (b) toggle(b, state.tapped, +b.dataset.id); };
  $("more").onclick = (e) => busy(e.target, "Loading…", async () => {
    const more = await API.call("test_picks", { page: ++state.page, shown: state.shown });
    state.shown.push(...more.map((p) => p.id)); $("list").insertAdjacentHTML("beforeend", more.map(pickHtml).join(""));
    e.target.disabled = !more.length; e.target.textContent = more.length ? "Show 12 more" : "That is all of them";
  });
  $("go").onclick = (e) => busy(e.target, "Choosing papers…", async () => {
    const text = $("text").value.trim();
    if (text) {
      const { not_found } = await API.addStarts(text).catch((err) => {
        throw !err.status || err.status === 404 ? new Error("Topics and links are not available right now. Clear that box to continue.") : err;
      });
      $("text").value = ""; // already saved, so a second try does not send them again
      if (not_found.length) alert(`These links were not found on arXiv and were skipped:\n${not_found.join("\n")}`);
    }
    await build({ paper_ids: [...state.tapped], slider: +document.querySelector("[name=slider]:checked").value });
    await rating();
  });
}

function show() {
  scrollTo(0, 0);
  const c = state.cards[state.at], n = state.cards.length;
  if (!c) {
    app.innerHTML = `<h1>Done. Thank you!</h1><p>All ${n} ratings are saved. The results stay hidden until everyone has finished, so please do not compare notes yet.</p>
      <p>Your answers have already set up your own feed in the app.</p>
      <div class="row"><a class="button" href="app/">Start scrolling</a><button id="back">Go back to the last paper</button></div>`;
    $("back").onclick = () => { state.at = n - 1; show(); };
    return;
  }
  const done = state.cards.filter((x) => x.would_open !== null).length;
  app.innerHTML = `<progress max="${n}" value="${done}" aria-label="Progress"></progress><p class="note">Paper ${state.at + 1} of ${n}</p>
    <article class="paper"><h2>${math(c.title)}</h2>
      <p class="meta">${esc(MathText.plain(c.authors.join(", ")))}${c.more_authors ? ` and ${c.more_authors} more` : ""} · ${esc(c.category ?? "")}</p><p>${math(c.abstract)}</p></article>
    <div class="bar"><div><button id="skip" aria-pressed="${c.would_open === false}">Would skip (←)</button><button id="open" aria-pressed="${c.would_open === true}">Would open (→)</button>
      <label><input type="checkbox" id="known" ${c.known ? "checked" : ""}> I already know this one (K)</label>
      ${state.at ? `<button class="back" id="back">Back to the previous paper</button>` : ""}</div></div>`;
  const send = (would_open) => (e) => busy(e.target, "Saving…", async () => {
    const known = $("known").checked;
    await API.call("rate_card", { card: c.card, would_open, known });
    Object.assign(c, { would_open, known }); state.at++; show();
  });
  $("skip").onclick = send(false); $("open").onclick = send(true);
  if (state.at) $("back").onclick = () => { state.at--; show(); };
}
addEventListener("keydown", (e) => {
  if (e.repeat || e.metaKey || e.ctrlKey || e.altKey || !$("open")) return;
  const id = { ArrowLeft: "skip", ArrowRight: "open", k: "known", K: "known" }[e.key];
  if (id) { e.preventDefault(); $(id).click(); }
});

async function rating() {
  state.cards = await API.call("test_cards");
  const next = state.cards.findIndex((c) => c.would_open === null);
  state.at = next < 0 ? state.cards.length : next; show();
}

(async () => {
  try {
    const me = API.signedIn() ? await API.call("test_status") : {};
    await (me.cards ? rating() : me.name ? picks() : fields());
  } catch (e) {
    app.innerHTML = `<h1>Something went wrong</h1><p>${esc(e.message)}</p><div class="row"><button id="again">Try again</button></div>`;
    $("again").onclick = () => location.reload();
  }
})();
