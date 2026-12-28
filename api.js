// Talks to Supabase. The key below is public by design: on its own it can only read the category
// list. Everything else is checked by the functions in supabase/migrations/0005_public_blind_test.sql.
const API = (() => {
  const URL_ = "https://jowlyzcfmfkrtmipsurf.supabase.co";
  const KEY = "sb_publishable_ZjlHpK4pX2py8ip2bCQHiw_6w01nKJv";
  const SAVED = "florilegium-session";
  let session = JSON.parse(localStorage.getItem(SAVED) || "null");

  async function send(path, body, token) {
    let r;
    try {
      r = await fetch(URL_ + path, {
        method: body === undefined ? "GET" : "POST",
        headers: { apikey: KEY, ...(token && { Authorization: `Bearer ${token}` }), ...(body !== undefined && { "Content-Type": "application/json" }) },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch { throw new Error("No connection. Check your internet and try again."); }
    const data = await r.json().catch(() => null);
    if (!r.ok) {
      const e = new Error(data?.message || data?.msg || data?.error || "Something went wrong. Try again.");
      e.status = r.status; e.code = data?.code || data?.error_code;
      throw e;
    }
    return data;
  }
  function keep(s) {
    session = { access: s.access_token, refresh: s.refresh_token, until: Date.now() + (s.expires_in - 60) * 1000 };
    localStorage.setItem(SAVED, JSON.stringify(session));
  }
  // An anonymous account: no email, no password, tied to this browser.
  async function signIn() { if (!session) keep(await send("/auth/v1/signup", {})); }

  let refreshing = null; // two calls at once must not both spend the same refresh token
  async function token() {
    session = JSON.parse(localStorage.getItem(SAVED) || "null") || session; // the app shares it and may have renewed it
    if (session.until < Date.now()) {
      refreshing ??= send("/auth/v1/token?grant_type=refresh_token", { refresh_token: session.refresh }).then(keep).finally(() => { refreshing = null; });
      await refreshing;
    }
    return session.access;
  }
  return {
    signedIn: () => Boolean(session),
    signIn,
    categories: () => send("/rest/v1/categories?select=code,canonical,group_name,name,description&order=group_name,name"),
    call: async (name, args = {}) => send(`/rest/v1/rpc/${name}`, args, await token()),
    addStarts: async (text) => send("/functions/v1/add-starts", { text }, await token()),
  };
})();
