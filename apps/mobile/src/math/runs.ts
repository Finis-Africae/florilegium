// Turns arXiv text with LaTeX into short runs of ordinary text for the feed: fast, approximate, and
// never empty. A formula this cannot read is shown as its source. The paper page draws exact math.

/** A piece of text with one look. `sup` and `sub` are raised and lowered; `it` is a math variable. */
export type Run = { t: string; s?: 'sup' | 'sub'; it?: true; code?: true };

const MATH = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\\begin\{(?:equation|align|gather|multline|eqnarray|displaymath|math)\*?\}([\s\S]+?)\\end\{(?:equation|align|gather|multline|eqnarray|displaymath|math)\*?\}|\$((?:\\.|[^$\\])+?)\$/g;
const ACCENTS: Record<string, string> = {
  "'": '\u0301', '`': '\u0300', '^': '\u0302', '"': '\u0308', '~': '\u0303', '=': '\u0304', '.': '\u0307',
  c: '\u0327', v: '\u030c', u: '\u0306', H: '\u030b', k: '\u0328', r: '\u030a',
};
const LETTERS: Record<string, string> = {
  ss: 'ß', o: 'ø', O: 'Ø', l: 'ł', L: 'Ł', ae: 'æ', AE: 'Æ', oe: 'œ', OE: 'Œ', aa: 'å', AA: 'Å', i: 'ı',
};

const symbol = (name: string): string | undefined => GREEK[name] ?? UPRIGHT[name] ?? RELATIONS[name];

/** LaTeX outside formulas: accents, emphasis, quotes, dashes. */
export function plain(s: string): string {
  return s
    .replace(/\\(['`^"~=.])\s*(?:\{\\?([A-Za-z])\}|\\?([A-Za-z]))/g, (_, a, x, y) => ((x || y) + ACCENTS[a]).normalize('NFC'))
    .replace(/\\([cvuHkr])\s*\{([A-Za-z])\}/g, (_, a, x) => (x + ACCENTS[a]).normalize('NFC'))
    .replace(/\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i)(?![A-Za-z])(?:\{\}| )?/g, (_, x) => LETTERS[x])
    .replace(/\\(?:emph|textit|textbf|textsc|texttt|textrm|textsf|text|mbox|underline|url)\s*\{([^{}]*)\}/g, '$1')
    .replace(/\{\\(?:em|it|bf|sc|tt|rm|sl)\s+([^{}]*)\}/g, '$1')
    .replace(/\\cite[a-z]*\*?\s*(?:\[[^\]]*\])*\{([^{}]*)\}/g, '[$1]')
    .replace(/\{\\([A-Za-z]+)\}|\\([A-Za-z]+)(?:\{\})?/g, (all, a, b) => symbol(a ?? b) ?? all)   // Greek and signs without dollar marks
    .replace(/\\([%&_#$])/g, '$1')
    .replace(/``|''/g, (q) => (q === '``' ? '“' : '”'))
    .replace(/---/g, '—').replace(/--/g, '–').replace(/(\S)~(?=\S)/g, '$1\u00a0');
}

const words = (s: string) => Object.fromEntries(s.trim().split(/\s+/).map((p) => { const i = p.indexOf(':'); return [p.slice(0, i), p.slice(i + 1)]; }));

const GREEK: Record<string, string> = words(`alpha:α beta:β gamma:γ delta:δ epsilon:ϵ varepsilon:ε zeta:ζ eta:η theta:θ vartheta:ϑ iota:ι
  kappa:κ varkappa:ϰ lambda:λ mu:μ nu:ν xi:ξ pi:π varpi:ϖ rho:ρ varrho:ϱ sigma:σ varsigma:ς tau:τ upsilon:υ phi:ϕ varphi:φ chi:χ
  psi:ψ omega:ω omicron:ο digamma:ϝ ell:ℓ imath:ı jmath:ȷ`);
const UPRIGHT: Record<string, string> = words(`Gamma:Γ Delta:Δ Theta:Θ Lambda:Λ Xi:Ξ Pi:Π Sigma:Σ Upsilon:Υ Phi:Φ Psi:Ψ Omega:Ω varGamma:Γ varDelta:Δ
  varTheta:Θ varLambda:Λ varSigma:Σ varPhi:Φ varPsi:Ψ varOmega:Ω hbar:ℏ hslash:ℏ partial:∂ nabla:∇ infty:∞ forall:∀ exists:∃ nexists:∄
  emptyset:∅ varnothing:∅ Re:ℜ Im:ℑ wp:℘ aleph:ℵ beth:ℶ dagger:† dag:† ddagger:‡ ddag:‡ prime:′ degree:° circ:∘ bullet:• star:⋆ ast:∗ cdot:⋅
  cdotp:⋅ times:× otimes:⊗ oplus:⊕ ominus:⊖ odot:⊙ boxtimes:⊠ boxplus:⊞ rtimes:⋊ ltimes:⋉ bigotimes:⨂ bigoplus:⨁ bigodot:⨀ wedge:∧ land:∧ vee:∨
  lor:∨ bigwedge:⋀ bigvee:⋁ cap:∩ cup:∪ bigcap:⋂ bigcup:⋃ sqcup:⊔ sqcap:⊓ bigsqcup:⨆ uplus:⊎ setminus:∖ smallsetminus:∖ backslash:\\ sum:∑ prod:∏ coprod:∐
  int:∫ iint:∬ iiint:∭ oint:∮ ldots:… dots:… dotsc:… dotsb:⋯ dotsm:⋯ cdots:⋯ vdots:⋮ ddots:⋱ hdots:… langle:⟨ rangle:⟩ lceil:⌈ rceil:⌉ lfloor:⌊
  rfloor:⌋ vert:| Vert:‖ lvert:| rvert:| lVert:‖ rVert:‖ mid:| nmid:∤ lbrace:{ rbrace:} lbrack:[ rbrack:] neg:¬ lnot:¬ angle:∠ triangle:△ triangleleft:◁
  triangleright:▷ Box:□ square:□ blacksquare:■ diamond:⋄ Diamond:◇ lozenge:◊ top:⊤ bot:⊥ flat:♭ natural:♮ sharp:♯ odotdot:⊙ astrosun:☉ sun:☉ earth:⊕ oplusdot:⊕
  S:§ P:¶ pounds:£ euro:€ textdegree:° textmu:μ micro:μ AA:Å mathring:° checkmark:✓ hearts:♥ colon:: And:& lhd:⊲ rhd:⊳ wr:≀ amalg:⨿ dag:† mho:℧ eth:ð
  complement:∁ surd:√ bigstar:★ clubsuit:♣ spadesuit:♠ heartsuit:♥ diamondsuit:♦ divideontimes:⋇ divides:∣ Bbbk:𝕜 copyright:© ulcorner:⌜ urcorner:⌝ bigtriangleup:△ bigcirc:○ circledast:⊛ circledcirc:⊚ barwedge:⊼ Finv:Ⅎ hslash:ℏ rangle:⟩`);
const RELATIONS: Record<string, string> = words(`leq:≤ le:≤ leqslant:≤ geq:≥ ge:≥ geqslant:≥ neq:≠ ne:≠ equiv:≡ approx:≈ approxeq:≊ sim:∼ simeq:≃ cong:≅ ncong:≇ propto:∝ varpropto:∝ ll:≪ gg:≫ lll:⋘
  ggg:⋙ lesssim:≲ gtrsim:≳ lessapprox:⪅ gtrapprox:⪆ lessgtr:≶ gtrless:≷ doteq:≐ triangleq:≜ coloneqq:≔ coloneq:≔ eqqcolon:≕ in:∈ notin:∉ ni:∋ subset:⊂ subseteq:⊆ subsetneq:⊊ supset:⊃ supseteq:⊇ supsetneq:⊋
  nsubseteq:⊈ sqsubseteq:⊑ sqsupseteq:⊒ perp:⊥ parallel:∥ nparallel:∦ to:→ rightarrow:→ longrightarrow:⟶ leftarrow:← gets:← longleftarrow:⟵ leftrightarrow:↔ longleftrightarrow:⟷ Rightarrow:⇒
  Longrightarrow:⟹ implies:⟹ Leftarrow:⇐ impliedby:⟸ Leftrightarrow:⇔ Longleftrightarrow:⟺ iff:⟺ mapsto:↦ longmapsto:⟼ hookrightarrow:↪ hookleftarrow:↩ twoheadrightarrow:↠ rightharpoonup:⇀ rightleftharpoons:⇌ leftrightarrows:⇆ rightrightarrows:⇉
  uparrow:↑ downarrow:↓ updownarrow:↕ Uparrow:⇑ Downarrow:⇓ nearrow:↗ searrow:↘ rightsquigarrow:⇝ leadsto:⇝ nrightarrow:↛ pm:± mp:∓ div:÷ prec:≺ succ:≻ preceq:⪯ succeq:⪰ preccurlyeq:≼ succcurlyeq:≽ curlyeqprec:⋞ models:⊨ vDash:⊨ vdash:⊢ dashv:⊣ Vdash:⊩ asymp:≍
  trianglelefteq:⊴ unlhd:⊴ trianglerighteq:⊵ gtreqless:⋛ lesseqgtr:⋚ backsim:∽ between:≬ nsim:≁ nleq:≰ ngeq:≱ nless:≮ ngtr:≯ dashrightarrow:⇢ curvearrowright:↷ circlearrowleft:↺ circlearrowright:↻ gtrdot:⋗ lessdot:⋖ bowtie:⋈ Join:⋈ multimap:⊸ leqq:≦ geqq:≧ varsubsetneq:⊊ subsetneqq:⫋ upharpoonright:↾ restriction:↾`);
// Shortcuts authors define for themselves and forget to spell out, when nearly everyone means the same.
const SHORTCUTS: Record<string, string> = words(`R:ℝ Z:ℤ C:ℂ Q:ℚ N:ℕ F:𝔽 E:𝔼 bR:ℝ bZ:ℤ bC:ℂ bQ:ℚ bN:ℕ RR:ℝ ZZ:ℤ CC:ℂ QQ:ℚ NN:ℕ FF:𝔽 PP:ℙ EE:𝔼 reals:ℝ eps:ε ep:ε veps:ε vareps:ε al:α be:β ga:γ de:δ la:λ om:ω si:σ La:Λ Om:Ω Ga:Γ De:Δ
  cA:𝒜 cB:ℬ cC:𝒞 cD:𝒟 cE:ℰ cF:ℱ cG:𝒢 cH:ℋ cK:𝒦 cL:ℒ cM:ℳ cN:𝒩 cO:𝒪 cP:𝒫 cR:ℛ cS:𝒮 cT:𝒯 cX:𝒳 calA:𝒜 calB:ℬ calC:𝒞 calD:𝒟 calF:ℱ calH:ℋ calL:ℒ calM:ℳ calN:𝒩 calO:𝒪 calS:𝒮 bbR:ℝ bbZ:ℤ bbC:ℂ
  msun:M☉ Msun:M☉ kms:km/s deg:° degr:° arcmin:′ arcsec:″ textquotesingle:' textasciitilde:~ textbackslash:\\ lt:< gt:> D:D B:B T:T M:M K:K X:X G:G A:A V:V W:W I:I J:J Y:Y U:U`);
const NAMED = new Set(`log ln lg exp sin cos tan cot sec csc sinh cosh tanh coth arcsin arccos arctan max min sup inf lim limsup liminf det dim ker deg gcd arg hom Pr
  Tr tr rank diag sgn sign span mod injlim projlim varinjlim varprojlim`.trim().split(/\s+/));
const ACCENT_OVER: Record<string, string> = {
  hat: '\u0302', widehat: '\u0302', bar: '\u0304', tilde: '\u0303', widetilde: '\u0303', dot: '\u0307', ddot: '\u0308', dddot: '\u20db', vec: '\u20d7',
  overrightarrow: '\u20d7', check: '\u030c', breve: '\u0306', acute: '\u0301', grave: '\u0300', overline: '\u0305', underline: '\u0332', mathring: '\u030a', widecheck: '\u030c',
};
const UPRIGHT_TEXT = new Set(`text textrm textbf textit textsc textsf texttt textnormal mathrm mathsf mathtt mathbf boldsymbol bm bf pmb mathbfit mathit operatorname mbox hbox
  rm it cal sf mathord mathop mathrel mathbin mathopen mathclose mathstrut boldmath bold emph textup upmu vb vectorbold symbf symbfit symrm mathnormal ensuremath fbox boxed cancel displaystylebox smash substack hspace*`.trim().split(/\s+/));
const DROP = new Set(`left right middle big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl Biggr bigm Bigm displaystyle textstyle scriptstyle scriptscriptstyle limits
  nolimits rm bf it sf tt cal bfseries itshape em sl normalfont mathstrut strut allowbreak nobreak nonumber notag large small footnotesize tiny scriptsize normalsize Large relax null protect unboldmath boldmath mathsurround , ! ; : > / @ - quad`.trim().split(/\s+/));
const SPACES: Record<string, string> = { ',': '\u2009', ';': ' ', ':': ' ', '>': ' ', ' ': ' ', quad: '  ', qquad: '   ', enspace: ' ', enskip: ' ', thinspace: '\u2009', space: ' ', '\\': ' ', '!': '', '/': '', '-': '' };
const NEGATED: Record<string, string> = { '=': '≠', '∈': '∉', '≡': '≢', '∼': '≁', '≃': '≄', '≅': '≇', '≈': '≉', '⊂': '⊄', '⊆': '⊈', '∥': '∦', '|': '∤', '→': '↛', '⇒': '⇏', '<': '≮', '>': '≯', '≤': '≰', '≥': '≱', '∃': '∄', '∋': '∌', '⊃': '⊅' };
const ROOTS: Record<string, string> = { '3': '∛', '4': '∜' };

// Letters with their own characters: ℝ, ℋ, 𝔤. A few were in Unicode before the rest and sit elsewhere.
const ODD: Record<string, string> = {
  'bb:C': 'ℂ', 'bb:H': 'ℍ', 'bb:N': 'ℕ', 'bb:P': 'ℙ', 'bb:Q': 'ℚ', 'bb:R': 'ℝ', 'bb:Z': 'ℤ', 'cal:B': 'ℬ', 'cal:E': 'ℰ', 'cal:F': 'ℱ', 'cal:H': 'ℋ', 'cal:I': 'ℐ',
  'cal:L': 'ℒ', 'cal:M': 'ℳ', 'cal:R': 'ℛ', 'cal:e': 'ℯ', 'cal:g': 'ℊ', 'cal:o': 'ℴ', 'frak:C': 'ℭ', 'frak:H': 'ℌ', 'frak:I': 'ℑ', 'frak:R': 'ℜ', 'frak:Z': 'ℨ',
};
const ALPHABETS: Record<string, [number, number]> = { bb: [0x1d538, 0x1d552], cal: [0x1d49c, 0x1d4b6], frak: [0x1d504, 0x1d51e] };
const STYLE: Record<string, string> = { mathbb: 'bb', mathbbm: 'bb', mathds: 'bb', Bbb: 'bb', mathcal: 'cal', mathscr: 'cal', EuScript: 'cal', mathfrak: 'frak', frak: 'frak' };
function styled(kind: string, s: string): string {
  return [...s].map((ch) => {
    if (kind === 'bb' && /\d/.test(ch)) return String.fromCodePoint(0x1d7d8 + +ch);
    const [upper, lower] = ALPHABETS[kind];
    if (/[A-Z]/.test(ch)) return ODD[`${kind}:${ch}`] ?? String.fromCodePoint(upper + ch.charCodeAt(0) - 65);
    if (/[a-z]/.test(ch)) return ODD[`${kind}:${ch}`] ?? String.fromCodePoint(lower + ch.charCodeAt(0) - 97);
    return ch;
  }).join('');
}

class Unreadable extends Error {}
const textOf = (runs: Run[]) => runs.map((r) => r.t).join('');

class Reader {
  at = 0;
  depth = 0;
  src: string;
  constructor(src: string) { this.src = src; }

  skipSpace() { while (/\s/.test(this.src[this.at] ?? '')) this.at++; }

  /** The next command, brace, or character. */
  next(): string {
    const c = this.src[this.at];
    if (c !== '\\') {
      const whole = String.fromCodePoint(this.src.codePointAt(this.at)!);
      this.at += whole.length;
      return whole;
    }
    const m = /^\\([A-Za-z]+\*?|[\s\S])/.exec(this.src.slice(this.at, this.at + 40));
    if (!m) throw new Unreadable();
    this.at += m[0].length;
    return m[0];
  }

  /** What follows a command: {a group}, or a single token. */
  argument(): Run[] {
    this.skipSpace();
    if (this.at >= this.src.length) throw new Unreadable();
    if (this.src[this.at] === '{') { this.at++; return this.until('}'); }
    if (++this.depth > 30) throw new Unreadable();
    const out: Run[] = [];
    this.one(this.next(), out);
    this.depth--;
    return out;
  }
  /** The same, as written, for names inside \text and \mathbb. */
  raw(): string {
    this.skipSpace();
    if (this.src[this.at] !== '{') return textOf(this.argument());
    let open = 0;
    const from = this.at + 1;
    for (; this.at < this.src.length; this.at++) {
      if (this.src[this.at] === '\\') { this.at++; continue; }
      if (this.src[this.at] === '{') open++;
      if (this.src[this.at] === '}' && --open === 0) return this.src.slice(from, this.at++);
    }
    throw new Unreadable();
  }
  option(): string {
    this.skipSpace();
    if (this.src[this.at] !== '[') return '';
    const end = this.src.indexOf(']', this.at);
    if (end < 0) throw new Unreadable();
    const s = this.src.slice(this.at + 1, end);
    this.at = end + 1;
    return s;
  }

  until(end: string): Run[] {
    if (++this.depth > 30) throw new Unreadable();
    const out: Run[] = [];
    for (;;) {
      this.skipSpace();
      if (this.at >= this.src.length) { if (end) throw new Unreadable(); break; }
      const t = this.next();
      if (t === end) break;
      if (t === '}') throw new Unreadable();
      this.one(t, out);
    }
    this.depth--;
    return out;
  }

  one(t: string, out: Run[]) {
    const add = (s: string, look: Partial<Run> = {}) => { if (s) out.push({ t: s, ...look }); };
    const relation = (s: string) => {
      const before = out.at(-1);
      add(before && !/\s$/.test(before.t) ? `\u2009${s}\u2009` : `${s}\u2009`);
    };
    const grouped = (r: Run[]) => (/^[\p{L}\p{M}\d.∞]+$/u.test(textOf(r)) || /^[(|⟨][^()]*[)|⟩]$/.test(textOf(r)) ? r : [{ t: '(' }, ...r, { t: ')' }]);

    if (t === '{') { out.push(...this.until('}')); return; }
    if (t === '^' || t === '_') {
      const inner = textOf(this.argument()).replace(/\u2009/g, '').trim();
      if (!inner) return;
      if (t === '^' && /^[′'*∗†‡°∘]+$/.test(inner)) add(inner.replace(/∘/g, '°').replace(/'/g, '′').replace(/∗/g, '*'));
      else add(inner, { s: t === '^' ? 'sup' : 'sub' });
      return;
    }
    if (t[0] !== '\\') {
      if (/^\p{L}$/u.test(t)) add(t, { it: true });
      else if (t === "'") add('′');
      else if (t === '~') add('\u00a0');
      else if (t === '&') add(' ');
      else if ('=<>'.includes(t)) relation(t);
      else if (t === '+' || t === '-') {
        const sign = t === '-' ? '−' : '+';
        const before = out.at(-1)?.t ?? '';
        if (before && !/[\s([{|⟨,;:/⋅×]$/.test(before)) add(`\u2009${sign}\u2009`); else add(sign);   // between two things, or a sign
      } else if (t === '*') add('∗');
      else if (t === ',' || t === ';') add(`${t} `);
      else add(t);
      return;
    }

    const name = t.slice(1);
    if (name in GREEK) return add(GREEK[name], { it: true });
    if (name in RELATIONS) return relation(RELATIONS[name]);
    if (name in UPRIGHT) return add(UPRIGHT[name]);
    if (name in STYLE) return add(styled(STYLE[name], textOf(new Reader(this.raw()).until(''))));
    if (name in SPACES) return add(SPACES[name]);
    if (name === 'bmod') return add(' mod ');
    if (name === 'pmod') { add(' (mod '); out.push(...this.argument()); return add(')'); }
    if (NAMED.has(name)) {
      if (/[\p{L}\d)]$/u.test(out.at(-1)?.t ?? '')) add('\u2009');
      add(name);
      this.skipSpace();
      if (/[A-Za-z\d\\]/.test(this.src[this.at] ?? '') && !/^\\(left|big|\()/i.test(this.src.slice(this.at))) add('\u2009');
      return;
    }
    if (UPRIGHT_TEXT.has(name) || name === 'operatorname*') {
      this.skipSpace();
      if (this.src[this.at] !== '{') { if (DROP.has(name)) return; out.push(...this.argument().map((r) => ({ ...r, it: undefined }))); return; }
      const inside = this.raw();
      if (/^(text|mbox|hbox|emph)/.test(name)) { for (const r of toRuns(inside)) out.push(r); return; }
      for (const r of new Reader(inside.replace(/~/g, '\\ ')).until('')) out.push(name === 'mathit' ? r : { t: r.t, ...(r.s && { s: r.s }) });
      return;
    }
    if (name in ACCENT_OVER) {
      const inner = this.argument();
      const whole = textOf(inner);
      const mark = ACCENT_OVER[name];
      if (!whole) return;
      const line = name === 'overline' || name === 'underline';
      const letters = [...whole];
      const s = line && letters.length <= 12 ? letters.map((c) => c + mark).join('') : letters[0] + mark + letters.slice(1).join('');
      return add(s.normalize('NFC'), inner.every((r) => r.it) ? { it: true } : {});
    }
    if (['frac', 'dfrac', 'tfrac', 'cfrac', 'nicefrac', 'sfrac', 'flatfrac'].includes(name)) {
      const [a, b] = [this.argument(), this.argument()];
      if (/[\p{L}\d)]$/u.test(out.at(-1)?.t ?? '')) add('\u2009');
      out.push(...grouped(a), { t: '/' }, ...grouped(b));
      return;
    }
    if (name === 'sqrt') {
      const n = this.option().trim();
      const inner = grouped(this.argument());
      if (n && !ROOTS[n] && n !== '2') add(n, { s: 'sup' });
      add(ROOTS[n] ?? '√');
      out.push(...inner);
      return;
    }
    if (['binom', 'dbinom', 'tbinom'].includes(name)) {
      const [a, b] = [this.argument(), this.argument()];
      out.push({ t: '(' }, ...a, { t: ' choose ' }, ...b, { t: ')' });
      return;
    }
    if (['overset', 'underset', 'stackrel'].includes(name)) { this.argument(); out.push(...this.argument()); return; }
    if (['underbrace', 'overbrace', 'overleftarrow', 'overleftrightarrow', 'mathchoice'].includes(name)) { out.push(...this.argument()); return; }
    if (['xrightarrow', 'xlongrightarrow'].includes(name)) { this.option(); this.argument(); return relation('→'); }
    if (name === 'xleftarrow') { this.option(); this.argument(); return relation('←'); }
    if (['hspace', 'hspace*', 'vspace', 'label', 'phantom', 'hphantom', 'vphantom', 'color', 'mspace', 'tag'].includes(name)) { this.raw(); return; }
    if (name === 'textcolor') { this.raw(); out.push(...this.argument()); return; }
    if (name === 'not') {
      const next: Run[] = [];
      this.skipSpace();
      this.one(this.next(), next);
      const s = textOf(next).trim();
      return relation(NEGATED[s] ?? `${s}\u0338`);
    }
    if (['ket', 'bra', 'abs', 'norm', 'braket', 'expval', 'ev', 'ketbra', 'mel', 'innerproduct', 'ip'].includes(name)) {   // the physics package
      const a = this.argument();
      const [open, close] = { ket: ['|', '⟩'], bra: ['⟨', '|'], abs: ['|', '|'], norm: ['‖', '‖'] }[name] ?? ['⟨', '⟩'];
      if (['ketbra', 'mel'].includes(name)) throw new Unreadable();
      out.push({ t: open }, ...a);
      this.skipSpace();
      if (name === 'braket' && this.src[this.at] === '{') out.push({ t: '|' }, ...this.argument());
      return add(close);
    }
    if (DROP.has(name)) { if (this.src[this.at] === '.' && /^(left|right|middle)$/.test(name)) this.at++; return; }
    if (/^[{}%&#$_|]$/.test(name)) return add(name === '|' ? '‖' : name);
    if (name in LETTERS) return add(LETTERS[name]);
    if (name in SHORTCUTS) return add(SHORTCUTS[name]);
    if (/^[A-Z][a-z]+$/.test(name) && name.length > 2 && name.length < 9) return add(name);   // \Spec, \Hom: named operators
    if (name === 'begin' || name === 'end') { if (/^(aligned|split|array|cases|gathered)\*?$/.test(this.raw())) return; }
    throw new Unreadable();
  }
}

/** Join neighbors that look the same, so the phone draws as few pieces as possible. */
function tidy(runs: Run[]): Run[] {
  const out: Run[] = [];
  for (const r of runs) {
    const last = out.at(-1);
    if (last && last.s === r.s && last.it === r.it && last.code === r.code) last.t += r.t;
    else if (r.t) out.push({ t: r.t, ...(r.s && { s: r.s }), ...(r.it && { it: true as const }), ...(r.code && { code: true as const }) });
  }
  return out;
}

/** Text and formulas, in order. `text` is always the original; `tex` is only set for formulas. */
export function split(text: string): { text: string; tex?: string }[] {
  const out: { text: string; tex?: string }[] = [];
  let from = 0;
  for (const m of text.matchAll(MATH)) {
    const tex = m[1] ?? m[2] ?? m[3] ?? m[4] ?? m[5];
    if (/^\d/.test(tex) && /\d/.test(text[m.index + m[0].length] ?? '') && !/[\\^_=]/.test(tex)) continue; // $5 and $10
    out.push({ text: text.slice(from, m.index) }, { text: m[0], tex });
    from = m.index + m[0].length;
  }
  out.push({ text: text.slice(from) });
  return out.filter((p) => p.text);
}

export function toRuns(text: string): Run[] {
  const out: Run[] = [];
  for (const p of split(text)) {
    if (p.tex === undefined) { out.push({ t: plain(p.text) }); continue; }
    let runs: Run[] = [];
    try { runs = new Reader(p.tex).until(''); } catch { /* unreadable: show the source */ }
    if (textOf(runs).trim()) out.push(...runs); else out.push({ t: p.text, code: true });
  }
  return tidy(out);
}

// Phones cannot raise or lower text inside a paragraph, so there we use Unicode's own small characters.
const pairs = (from: string, to: string) => Object.fromEntries([...from].map((c, i) => [c, [...to][i]]));
const SUP = pairs('0123456789+−=()nabcdefghijklmoprstuvwxyzABDEGHIJKLMNOPRTUVWαβγδεθιφχ', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂᵅᵝᵞᵟᵋᶿᶥᵠᵡ');
const SUB = pairs('0123456789+−=()aehijklmnoprstuvxβγρφχ', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓᵦᵧᵨᵩᵪ');
/** A raised or lowered run as ordinary characters, or null if some character has no small form. */
export function small(r: Run): string | null {
  const map = r.s === 'sup' ? SUP : SUB;
  const chars = [...r.t].map((c) => map[c]);
  return chars.every(Boolean) ? chars.join('') : null;
}
/** Everything as one string, for sharing and for screen readers. */
export const toText = (text: string) => toRuns(text).map((r) => (r.s ? small(r) ?? `${r.s === 'sup' ? '^' : '_'}${[...r.t].length > 1 ? `(${r.t})` : r.t}` : r.t)).join('');
