// node --test tests/math.test.js   (MATH_SAMPLE=file.json checks more abstracts)
const test = require("node:test"), assert = require("node:assert"), fs = require("node:fs"), path = require("node:path");
const STATIC = path.join(__dirname, "../florilegium/static");
const katex = require(path.join(STATIC, "katex/katex.min.js"));
const { render } = require(path.join(STATIC, "math.js"));
const words = (html) => html.replace(/<annotation[\s\S]*?<\/annotation>/g, "").replace(/<[^>]*>/g, "").trim();

test("sampled LaTeX abstracts never give an empty or broken card", () => {
  const file = process.env.MATH_SAMPLE || path.join(__dirname, "fixtures/latex_abstracts.json");
  const sample = JSON.parse(fs.readFileSync(file, "utf8"));
  let formulas = 0, shownAsSource = 0;
  for (const text of sample) {
    const html = render(text, katex);
    assert.ok(words(html).length > 0.3 * text.replace(/\\[a-zA-Z]+|[{}$\s]/g, "").length, "lost text: " + text.slice(0, 200));
    assert.ok(!html.includes("katex-error"), text.slice(0, 200));
    for (const leak of ["undefined", "[object"]) assert.ok(text.includes(leak) || !html.includes(leak), text.slice(0, 200));
    assert.strictEqual((html.match(/<(span|code|math)\b/g) || []).length, (html.match(/<\/(span|code|math)>/g) || []).length);
    formulas += (html.match(/class="katex"/g) || []).length; shownAsSource += (html.match(/<code>/g) || []).length;
  }
  console.log(`${sample.length} abstracts, ${formulas} formulas drawn, ${shownAsSource} shown as source`);
});

test("a formula KaTeX cannot draw is shown as written", () => {
  assert.strictEqual(render("Let $\\nosuchcommand{x}$ be", katex), "Let <code>$\\nosuchcommand&#123;x&#125;$</code> be".replace(/&#12[35];/g, (c) => ({ "&#123;": "{", "&#125;": "}" })[c]));
});

test("money, accents, and text commands read naturally", () => {
  assert.strictEqual(render("It costs $5, or 50\\% less", katex), "It costs $5, or 50% less");
  assert.strictEqual(render("Schr\\\"{o}dinger, M\\'ezard, Erd\\H{o}s and \\emph{very} new", katex), "Schrödinger, Mézard, Erdős and very new");
});

test("a paper cannot run code on the page", () => {
  const html = render('<img src=x onerror=alert(1)> $\\href{javascript:alert(1)}{x}$ $<script>$', katex);
  assert.ok(!/<img|<script|<a [^>]*href="javascript/i.test(html), html);
});
