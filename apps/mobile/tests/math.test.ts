import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { toRuns, toText } from '../src/math/runs.ts';

const cases: [string, string][] = [
  ['A Hamiltonian $\\hat{H}$ on $\\mathbb{R}^{2}$', 'A Hamiltonian Ĥ on ℝ²'],
  ['$|\\psi\\rangle = \\alpha|0\\rangle + \\beta|1\\rangle$', '|ψ⟩\u2009=\u2009α|0⟩\u2009+\u2009β|1⟩'],
  ['$O(n^{-1/2})$ and $x_i$', 'O(n^(−1/2)) and xᵢ'],
  ['$10^{-3}$ M$_\\odot$ at 5$^\\circ$', '10⁻³ M_⊙ at 5°'],
  ['$\\frac{a+b}{2}$', '(a\u2009+\u2009b)/2'],
  ['$\\sqrt{2}$, $\\sqrt{x+1}$, $\\sqrt[3]{x}$', '√2, √(x\u2009+\u20091), ∛x'],
  ['$\\log n \\leq \\mathcal{O}(\\ell)$', 'log\u2009n\u2009≤\u2009𝒪(ℓ)'],
  ['$x \\not\\in A$', 'x\u2009∉\u2009A'],
  ['$T_{\\mathrm{eff}} \\sim 300\\,\\text{K}$', 'T_(eff)\u2009∼\u2009300\u2009K'],
  ['Schr\\"odinger and Erd\\H{o}s---a \\emph{new} proof', 'Schrödinger and Erdős—a new proof'],
  ['costs $5 and $10 a month', 'costs $5 and $10 a month'],
  ['100\\% of {\\omega} from \\cite{Mo1}', '100% of ω from [Mo1]'],
  ['on $\\R^n$', 'on ℝⁿ'],
  ['f\'$^\\prime$ and $f^{*}$', 'f\'′ and f*'],
];
for (const [tex, text] of cases) test(`reads ${tex}`, () => assert.equal(toText(tex), text));

test('variables are italic, names and digits are not', () => {
  assert.deepEqual(toRuns('$2x$'), [{ t: '2' }, { t: 'x', it: true }]);
  assert.deepEqual(toRuns('$\\sin x$').map((r) => !!r.it), [false, true]);
  assert.deepEqual(toRuns('$v_{\\rm max}$'), [{ t: 'v', it: true }, { t: 'max', s: 'sub' }]);
});

test('a formula it cannot read is shown as written, never lost', () => {
  for (const tex of ['$\\zzzunknown{x}$', '$\\frac{a$', '$\\ketbra{a}{b}$', '$$', '${$']) {
    assert.ok(toText(`before ${tex} after`).includes(tex), tex);
  }
});

test('hostile input ends quickly and stays text', () => {
  const started = Date.now();
  for (const s of ['$' + '{'.repeat(5000) + '$', '$' + '\\hat'.repeat(3000) + '$', '\\'.repeat(5000), '$'.repeat(5001), '$x^'.repeat(2000)]) toRuns(s);
  assert.ok(Date.now() - started < 1500);
  assert.equal(toText('<img src=x onerror=alert(1)>'), '<img src=x onerror=alert(1)>');
});

test('no real arXiv abstract becomes empty or broken', () => {
  const abstracts: string[] = JSON.parse(readFileSync(new URL('../../../jobs/tests/fixtures/latex_abstracts.json', import.meta.url), 'utf8'));
  let formulas = 0, source = 0;
  for (const a of abstracts) {
    const runs = toRuns(a);
    assert.ok(runs.some((r) => r.t.trim()), a);
    assert.ok(!runs.some((r) => /undefined|\[object/.test(r.t)), a);
    const words = (s: string) => s.replace(/\$[^$]*\$|\\[^\s]+/g, ' ').match(/\b[a-z]{5,}\b/g) ?? [];
    const shown = runs.map((r) => r.t).join('');
    assert.ok(words(a).filter((w) => !shown.includes(w)).length <= 3, a);
    formulas += (a.match(/\$[^$]+\$/g) ?? []).length;
    source += runs.filter((r) => r.code).length;
  }
  assert.ok(abstracts.length > 100 && source / formulas < 0.02, `${source} of ${formulas}`);
});
