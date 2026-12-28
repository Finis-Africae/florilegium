// Everything the screens share: who you are, the papers on hand, and the feed.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';
import { api, ApiError, type Category, type Paper, type Profile, type Start } from './api';
import { stored } from './disk';
import { Outbox } from './outbox';

type State = {
  status: 'loading' | 'welcome' | 'rating' | 'ready' | 'error';
  error: string;
  ratingsLeft: number;
  me: Profile | null;
  categories: Map<string, Category>;
  papers: Record<number, Paper>;
  feed: number[];                                       // paper IDs, in order
  gone: Record<number, 'not_interested' | 'known'>;     // folded away, can be undone
  open: Record<number, true>;                           // abstracts shown in full
  seenMark: Record<number, true>;                       // on screen for a second or more
  loadingFeed: boolean;
  feedError: string;
  toast: string;
};
let state: State = {
  status: 'loading', error: '', ratingsLeft: 0, me: null, categories: new Map(), papers: {}, feed: [], gone: {}, open: {}, seenMark: {}, loadingFeed: false, feedError: '', toast: '',
};
const listeners = new Set<() => void>();
function set(change: Partial<State>) { state = { ...state, ...change }; listeners.forEach((l) => l()); }
const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
export function useStore<T>(pick: (s: State) => T): T { return useSyncExternalStore(subscribe, () => pick(state), () => pick(state)); }
export const get = () => state;

const FEED = 'florilegium-feed', WAITING = 'florilegium-waiting';
const outbox = new Outbox(
  { get: () => AsyncStorage.getItem(WAITING), set: (v) => AsyncStorage.setItem(WAITING, v) },
  (actions, leaving) => api.call('record_actions', { actions }, leaving),
);
const pause = (ms: number) => new Promise((done) => setTimeout(done, ms));
const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Try again.');

function leave() { if (state.status === 'ready') outbox.flush(true).catch(() => {}); }
if (Platform.OS === 'web') {
  addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') leave(); });
  addEventListener('online', leave);
}
else AppState.addEventListener('change', (s) => { if (s !== 'active') leave(); });

let toastTimer: ReturnType<typeof setTimeout>;
export function say(toast: string) { clearTimeout(toastTimer); set({ toast }); toastTimer = setTimeout(() => set({ toast: '' }), 2600); }

/** Open the app: show what was saved from last time at once, then ask the server. */
export async function start() {
  set({ status: 'loading', error: '' });
  try {
    const categories = loadCategories();
    if (!(await api.signedIn())) { await categories; return set({ status: 'welcome' }); }
    const saved = await stored<{ me: Profile; cards: Paper[] }>(FEED);
    if (saved?.cards?.length) { await categories; keep(saved.cards); set({ me: saved.me, feed: saved.cards.map((c) => c.id), status: 'ready' }); }
    const found = await api.call<Profile | { ratings_left: number } | Record<string, never>>('my_profile');
    await categories;
    if ('name' in found) enter(found as Profile);
    else if ('ratings_left' in found && found.ratings_left > 0) set({ status: 'rating', ratingsLeft: found.ratings_left });
    else if ('ratings_left' in found) enter(await api.call<Profile>('join_app'));
    else set({ status: 'welcome' });
  } catch (e) {
    if (e instanceof ApiError && !e.temporary && [400, 401, 403].includes(e.status ?? 0)) { await api.forget(); return set({ status: 'welcome', me: null }); }
    if (state.status !== 'ready') set({ status: 'error', error: message(e) }); // with saved papers, stay usable offline
  }
}
async function loadCategories() {
  const KEY = 'florilegium-categories';
  const use = (rows: Category[]) => set({ categories: new Map(rows.map((c) => [c.code, c])) });
  const saved = await stored<Category[]>(KEY);
  if (saved) use(saved);
  const fresh = api.categories().then((rows) => { use(rows); return AsyncStorage.setItem(KEY, JSON.stringify(rows)); });
  if (!saved) await fresh; else fresh.catch(() => {});
}
export function enter(me: Profile) {
  set({ me, status: me.ready ? 'ready' : 'welcome' });
  if (me.ready && state.feed.length < 8) void more();
}

function keep(papers: Paper[]) { set({ papers: { ...state.papers, ...Object.fromEntries(papers.map((p) => [p.id, p])) } }); }
function saveFeed() {
  const cards = state.feed.filter((id) => !state.seenMark[id] && !state.gone[id]).map((id) => state.papers[id]);
  if (state.me) void AsyncStorage.setItem(FEED, JSON.stringify({ me: state.me, cards }));
}

let round = 0; // changes when the slider or interests do, so an older answer is thrown away
/** Ask for 20 more papers. What you just liked is sent first, so it already counts. */
export async function more() {
  if (state.loadingFeed || !state.me) return;
  set({ loadingFeed: true, feedError: '' });
  const mine = round;
  try {
    await outbox.flush();
    let cards: Paper[] = [];
    for (let tries = 0; ; tries++) {
      try { cards = await api.call<Paper[]>('feed', { loaded: state.feed.slice(-200) }); break; } catch (e) {
        if (!(e instanceof ApiError) || e.code !== '55P03' || tries >= 15) throw e;
        await pause(2000); // an earlier request is still being answered
      }
    }
    if (mine === round) {
      const have = new Set(state.feed);
      const fresh = cards.filter((c) => !have.has(c.id));
      keep(fresh);
      set({ feed: [...state.feed, ...fresh.map((c) => c.id)] });
      saveFeed();
    }
  } catch (e) { if (mine === round) set({ feedError: message(e) }); }
  set({ loadingFeed: false });
  if (mine !== round) void more();
}
/** Something about your taste changed: keep what you have reached and choose the rest again. */
function rethink() {
  round++;
  const last = state.feed.findLastIndex((id) => state.seenMark[id] || state.gone[id]);
  set({ feed: state.feed.slice(0, last + 2) });
  void more();
}

export async function change(changes: object, again = false) {
  const me = await api.call<Profile>('change_profile', { changes });
  set({ me });
  if (again && state.status === 'ready') rethink();
  return me;
}
export function setLevel(classic_level: number) {
  if (!state.me || state.me.classic_level === classic_level) return;
  const before = state.me;
  set({ me: { ...before, classic_level } });
  return change({ classic_level }, true).catch((e) => { set({ me: before }); say(message(e)); });
}
export const removeStart = ({ kind, value }: Start) => change({ remove_starts: [{ kind, value }] }, true);
export async function addTopics(text: string) {
  const { not_found } = await api.addTopics(text);
  const me = await api.call<Profile>('my_profile');
  set({ me });
  if (state.status === 'ready') rethink();
  return not_found;
}

// Actions on a paper --------------------------------------------------------------------------------
export function sawPaper(id: number) {
  if (state.seenMark[id]) return;
  set({ seenMark: { ...state.seenMark, [id]: true } });
  outbox.add({ kind: 'seen', paper: id });
  saveFeed();
}
export function mark(id: number, what: 'liked' | 'saved') {
  const p = state.papers[id];
  const on = !p[what];
  keep([{ ...p, [what]: on }]);
  outbox.add({ kind: what === 'liked' ? 'like' : 'save', paper: id, on });
}
export function dismiss(id: number, why: 'not_interested' | 'known' | null) {
  const before = state.gone[id];
  const gone = { ...state.gone };
  if (why) gone[id] = why; else delete gone[id];
  if (why === 'not_interested' && state.papers[id].liked) keep([{ ...state.papers[id], liked: false }]);
  set({ gone });
  outbox.add({ kind: why ?? before, paper: id, on: Boolean(why) });
}
export function expand(id: number) {
  const open = { ...state.open };
  if (open[id]) delete open[id]; else { open[id] = true; outbox.add({ kind: 'expand', paper: id }); }
  set({ open });
}
export const did = (kind: 'open' | 'share', id: number) => outbox.add({ kind, paper: id });

export async function findPaper(arxiv_id: string) {
  const here = Object.values(state.papers).find((p) => p.arxiv_id === arxiv_id);
  if (here) return here;
  const p = await api.call<Paper | null>('paper', { arxiv_id });
  if (p) keep([p]);
  return p;
}
export async function loadMine(kind: 'saved' | 'liked', before?: string) {
  await outbox.flush().catch(() => {});
  const papers = await api.call<Paper[]>('my_papers', { kind, ...(before && { before }) });
  keep(papers.map((p) => ({ ...p, reason: state.papers[p.id]?.reason ?? null })));
  return papers;
}
