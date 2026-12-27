// Turns an arXiv title or abstract into safe HTML. If KaTeX cannot draw a formula, its source is
// shown instead, so nothing ever disappears. Runs in the browser and in Node (tests).
(function (root) {
  const ACCENTS = { "'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304",
    ".": "\u0307", c: "\u0327", v: "\u030c", u: "\u0306", H: "\u030b", k: "\u0328", r: "\u030a" };
  const LETTERS = { ss: "ß", o: "ø", O: "Ø", l: "ł", L: "Ł", ae: "æ", AE: "Æ", oe: "œ", OE: "Œ", aa: "å", AA: "Å", i: "ı" };
  const MATH = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$((?:\\.|[^$\\])+?)\$/g;

  const escapeHtml = (s) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

  function plain(s) {
    return s
      .replace(/\\(['`^"~=.])\s*(?:\{\\?([A-Za-z])\}|\\?([A-Za-z]))/g, (m, a, x, y) => ((x || y) + ACCENTS[a]).normalize("NFC"))
      .replace(/\\([cvuHkr])\s*\{([A-Za-z])\}/g, (m, a, x) => (x + ACCENTS[a]).normalize("NFC"))
      .replace(/\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i)(?![A-Za-z])(?:\{\}| )?/g, (m, x) => LETTERS[x])
      .replace(/\\(?:emph|textit|textbf|textsc|texttt|textrm|textsf|text|mbox|underline|url)\s*\{([^{}]*)\}/g, "$1")
      .replace(/\{\\(?:em|it|bf|sc|tt|rm|sl)\s+([^{}]*)\}/g, "$1")
      .replace(/\\([%&_#$])/g, "$1")
      .replace(/``|''/g, (q) => (q === "``" ? "“" : "”"))
      .replace(/---/g, "—").replace(/--/g, "–").replace(/(\S)~(?=\S)/g, "$1\u00a0");
  }

  function render(text, katex) {
    let html = "", from = 0;
    for (const m of text.matchAll(MATH)) {
      html += escapeHtml(plain(text.slice(from, m.index)));
      from = m.index + m[0].length;
      const tex = m[1] ?? m[2] ?? m[3] ?? m[4];
      let drawn = "";
      try { drawn = katex.renderToString(tex, { throwOnError: true, strict: "ignore", trust: false, maxExpand: 200, maxSize: 10 }); } catch { /* show the source */ }
      html += drawn || `<code>${escapeHtml(m[0])}</code>`;
    }
    return html + escapeHtml(plain(text.slice(from)));
  }

  root.MathText = { render, plain };
  if (typeof module !== "undefined") module.exports = root.MathText;
})(globalThis);
