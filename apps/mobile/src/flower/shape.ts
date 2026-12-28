// Every paper gets a flower. Color says the subject group, petals and their form the category, and a
// second ring of petals means a classic. The paper's own ID turns and stretches it a little, so no
// two are the same. A florilegium is, after all, a gathering of flowers.

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13;
  return h >>> 0;
}
/** A number from 0 to 1 that is always the same for the same text. */
const unit = (s: string) => hash(s) / 4294967296;
const n = (x: number) => Math.round(x * 100) / 100;

// Half petals: [how wide, how high up the widest point is, how pointed the tip is]
const FORMS: [number, number, number][] = [[0.56, 0.62, 0], [0.38, 0.52, 1], [0.34, 0.7, 0.3], [0.74, 0.86, -0.35], [0.44, 0.62, 0.6]];
const PETALS = [5, 6, 8, 5, 7, 10, 12];

export type FlowerShape = { petals: { d: string; turn: number }[]; inner: { d: string; turn: number }[]; heart: number; seeds: [number, number][] };

function petal(length: number, width: number, belly: number, tip: number) {
  const w = width * length, y = -belly * length;
  // A tip below zero leaves a notch, like a cherry blossom.
  const end = tip < 0 ? -length * (1 + tip * 0.45) : -length;
  const pull = tip < 0 ? w * 0.75 : w * (1 - tip) * 0.55;
  return `M0 0C${n(w * 0.5)} ${n(y * 0.35)} ${n(w)} ${n(y * 0.6)} ${n(w)} ${n(y)}C${n(w)} ${n(-length)} ${n(pull)} ${n(-length * (tip < 0 ? 1.08 : 1))} 0 ${n(end)}`
    + `C${n(-pull)} ${n(-length * (tip < 0 ? 1.08 : 1))} ${n(-w)} ${n(-length)} ${n(-w)} ${n(y)}C${n(-w)} ${n(y * 0.6)} ${n(-w * 0.5)} ${n(y * 0.35)} 0 0Z`;
}

export function flowerShape(id: string, category: string, classic: boolean): FlowerShape {
  const count = PETALS[hash(`petals:${category}`) % PETALS.length];
  const [width, belly, tip] = FORMS[hash(`form:${category}`) % FORMS.length];
  const crowd = Math.min(1, 6.2 / count); // more petals, slimmer petals
  const turn = unit(`turn:${id}`) * 360;
  const w = width * crowd * (0.92 + unit(`wide:${id}`) * 0.2);
  const ring = (length: number, offset: number, wide: number) => Array.from({ length: count }, (_, i) => ({
    d: petal(length * (tip < 0 ? 0.86 : 1) * (0.93 + unit(`${id}:${offset}:${i}`) * 0.1), wide, belly, tip),
    turn: n(turn + offset + (i * 360) / count + (unit(`${id}:t${offset}:${i}`) - 0.5) * 8),
  }));
  const heart = 6.5 + unit(`heart:${category}`) * 3.5;
  const dots = 5 + (hash(category) % 3);
  return {
    petals: ring(45, 0, w),
    inner: classic ? ring(29, 180 / count, w * 1.05) : [],
    heart: n(heart),
    seeds: Array.from({ length: dots }, (_, i) => {
      const a = (i / dots) * 2 * Math.PI + turn;
      return [n(Math.cos(a) * heart * 0.55), n(Math.sin(a) * heart * 0.55)] as [number, number];
    }),
  };
}
