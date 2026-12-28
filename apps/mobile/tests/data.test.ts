import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Paper } from '../src/data/api.ts';
import { Outbox, type Action } from '../src/data/outbox.ts';
import { abstractOf, because, byline, when } from '../src/data/words.ts';
import { flowerShape } from '../src/flower/shape.ts';

const disk = (start: string | null = null) => ({ kept: start, async get() { return this.kept; }, async set(v: string) { this.kept = v; } });
const like = (paper: number, on = true): Action => ({ kind: 'like', paper, on });

test('actions are sent in order, once', async () => {
  const sent: Action[][] = [], d = disk();
  const box = new Outbox(d, async (a) => { sent.push(a); }, 1e6);
  box.add(like(1)); box.add(like(2), like(1, false));
  await Promise.all([box.flush(), box.flush()]);
  await box.flush();
  assert.deepEqual(sent, [[like(1), like(2), like(1, false)]]);
  assert.equal(d.kept, '[]');
});

test('nothing is lost without a connection, even if the app closes', async () => {
  const d = disk();
  const offline = new Outbox(d, async () => { throw Object.assign(new Error('No connection'), { temporary: true }); }, 1e6);
  offline.add(like(1));
  await assert.rejects(offline.flush());
  const sent: Action[] = [];
  const later = new Outbox(d, async (a) => { sent.push(...a); }, 1e6);
  later.add(like(2));
  await later.flush();
  assert.deepEqual(sent, [like(1), like(2)]);
});

test('it tries again by itself after a failure', async () => {
  let tries = 0;
  const box = new Outbox(disk(), async () => { if (++tries === 1) throw Object.assign(new Error('No connection'), { temporary: true }); }, 5);
  box.add(like(1));
  for (let i = 0; i < 40 && tries < 2; i++) await new Promise((done) => setTimeout(done, 10));
  assert.equal(tries, 2);
  assert.equal(box.size, 0);
});

test('something new after a failure is sent promptly', async () => {
  let up = false;
  const sent: number[] = [], box = new Outbox(disk(), async (a) => { if (!up) throw Object.assign(new Error('No connection'), { temporary: true }); sent.push(...a.map((x) => x.paper)); }, 60);
  box.add(like(1));
  await assert.rejects(box.flush()); // the next try by itself is 480 ms away
  up = true;
  box.add(like(2));
  await new Promise((done) => setTimeout(done, 200));
  assert.deepEqual(sent, [1, 2]);
});

test('an action added while sending goes in the next batch', async () => {
  const sent: number[] = [];
  const box: Outbox = new Outbox(disk(), async (a) => { sent.push(a.length); if (sent.length === 1) box.add(like(9)); }, 1e6);
  box.add(like(1));
  await box.flush();
  assert.deepEqual(sent, [1, 1]);
});

test('batches stay under the server limit, and a refused one does not block the rest', async () => {
  const sizes: number[] = [];
  const box = new Outbox(disk(), async (a) => { sizes.push(a.length); if (sizes.length === 1) throw Object.assign(new Error('refused'), { temporary: false }); }, 1e6);
  box.add(...Array.from({ length: 450 }, (_, i) => like(i)));
  await box.flush();
  assert.deepEqual(sizes, [200, 200, 50]);
});

test('a damaged saved list does not stop the app', async () => {
  const box = new Outbox(disk('{not json'), async () => {}, 1e6);
  box.add(like(1));
  await box.flush();
  assert.equal(box.size, 0);
});

test('dates read naturally', () => {
  const now = new Date('2026-12-27T15:00:00');
  const on = (published: string, layer: Paper['layer'] = 'recent') => when({ published, layer }, now);
  assert.deepEqual([on('2026-12-27'), on('2026-12-26'), on('2026-12-24'), on('2026-12-10'), on('1998-05-01', 'classic'), on('2025-12-30', 'kept')],
    ['Today', 'Yesterday', '3 days ago', 'Dec 10', 'Classic, 1998', 'Dec 30, 2025']);
});

test('author lists are short and their accents are read', () => {
  const by = (authors: string[], author_count = authors.length) => byline({ authors, author_count });
  assert.equal(by(['Ada One']), 'Ada One');
  assert.equal(by(['A', 'B']), 'A and B');
  assert.equal(by(['David Hagenm\\"uller', 'B', 'C', 'D'], 1204), 'David Hagenmüller, B, C and 1,201 more');
  assert.equal(by([]), '');
});

test('blocks and reasons from a newer server are skipped, not broken', () => {
  const paper = { blocks: [{ type: 'hologram', data: 1 }, { type: 'abstract', text: 'We show.' }, { type: 'hook', text: 'x', ai: true }] } as unknown as Paper;
  assert.equal(abstractOf(paper), 'We show.');
  assert.equal(abstractOf({ blocks: [{ type: 'hologram' }] } as unknown as Paper), '');
  assert.equal(because({ type: 'telepathy' }, (c) => c), null);
  assert.deepEqual(because({ type: 'like', text: 'A title' }, (c) => c), ['Because you liked ', 'A title']);
});

test('a paper always gets the same flower, and classics have a second ring', () => {
  const one = flowerShape('2612.01234', 'quant-ph', false);
  assert.deepEqual(one, flowerShape('2612.01234', 'quant-ph', false));
  assert.notDeepEqual(one, flowerShape('2612.01235', 'quant-ph', false));
  assert.equal(one.inner.length, 0);
  assert.equal(flowerShape('quant-ph/9604005', 'quant-ph', true).inner.length, one.petals.length);
  assert.ok(!/NaN|undefined/.test(JSON.stringify(one)));
});
