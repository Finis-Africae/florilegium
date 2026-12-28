// Talks to Supabase. The key is public by design: on its own it can only read the category list.
// Everything else goes through the functions in supabase/migrations/0008_app.sql.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { stored } from './disk';

const URL_ = 'https://jowlyzcfmfkrtmipsurf.supabase.co';
const KEY = 'sb_publishable_ZjlHpK4pX2py8ip2bCQHiw_6w01nKJv';
// The rating page (web/api.js) keeps its session under the same name and in the same shape, so
// someone who took the blind test in this browser is already signed in here.
const SAVED = 'florilegium-session';

export class ApiError extends Error {
  status?: number;
  code?: string;
  constructor(message: string, status?: number, code?: string) { super(message); this.status = status; this.code = code; }
  /** Nothing reached the server, or it was too busy: worth trying again. */
  get temporary() { return !this.status || this.status >= 500 || this.status === 429 || this.code === '55P03'; }
}

type Session = { access: string; refresh: string; until: number };
const read = () => stored<Session>(SAVED);

async function send(path: string, body?: unknown, token?: string, keepalive = false) {
  let r: Response;
  try {
    r = await fetch(URL_ + path, {
      method: body === undefined ? 'GET' : 'POST',
      headers: { apikey: KEY, ...(token && { Authorization: `Bearer ${token}` }), ...(body !== undefined && { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      keepalive,
    });
  } catch { throw new ApiError('No connection. Check your internet and try again.'); }
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(data?.message || data?.msg || data?.error || 'Something went wrong. Try again.', r.status, data?.code || data?.error_code);
  return data;
}

async function keep(s: { access_token: string; refresh_token: string; expires_in: number }) {
  const session = { access: s.access_token, refresh: s.refresh_token, until: Date.now() + (s.expires_in - 60) * 1000 };
  await AsyncStorage.setItem(SAVED, JSON.stringify(session));
  return session;
}

let refreshing: Promise<Session> | null = null; // two calls at once must not both spend the same refresh token
async function token() {
  let session = await read(); // read every time: the rating page may have renewed it in another tab
  if (!session) throw new ApiError('Open your invite link first.', 401);
  if (session.until < Date.now()) {
    refreshing ??= send('/auth/v1/token?grant_type=refresh_token', { refresh_token: session.refresh }).then(keep).finally(() => { refreshing = null; });
    session = await refreshing;
  }
  return session.access;
}

export const api = {
  signedIn: async () => Boolean(await read()),
  /** An anonymous account: no email, no password, tied to this device. */
  signIn: async () => { if (!(await read())) await keep(await send('/auth/v1/signup', {})); },
  forget: () => AsyncStorage.removeItem(SAVED),
  categories: () => send('/rest/v1/categories?select=code,canonical,group_name,friendly,plain,question&order=friendly') as Promise<Category[]>,
  call: async <T>(name: string, args: object = {}, keepalive = false): Promise<T> => send(`/rest/v1/rpc/${name}`, args, await token(), keepalive),
  addTopics: async (text: string): Promise<{ not_found: string[] }> => send('/functions/v1/add-starts', { text, app: true }, await token()),
};

export type Category = { code: string; canonical: string; group_name: string; friendly: string; plain: string; question: string };
/** Cards are lists of blocks. The app draws the types it knows and skips the rest (DESIGN.md section 8). */
export type Block = { type: string; text?: string };
export type Reason = { type: string; text?: string };
export type Paper = {
  id: number; arxiv_id: string; version: number; title: string; authors: string[]; author_count: number; categories: string[];
  published: string; layer: 'recent' | 'classic' | 'kept'; withdrawn: boolean; blocks: Block[]; reason: Reason | null; liked: boolean; saved: boolean; at?: string;
};
export type Start = { kind: 'paper' | 'link' | 'topic'; value: string; label: string };
export type Profile = { name: string; categories: string[]; classic_level: number; ready: boolean; starts: Start[] };
