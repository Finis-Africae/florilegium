// node --test tests/starts.test.js   Helpers of the add-starts Edge Function.
const test = require("node:test"), assert = require("node:assert");
const load = () => import("../../supabase/functions/add-starts/parse.ts");

test("links and topics are told apart", async () => {
  const { arxivId } = await load();
  for (const [line, id] of [
    ["https://arxiv.org/abs/1706.03762v7", "1706.03762"], ["arxiv.org/pdf/1706.03762", "1706.03762"], ["https://www.arxiv.org/pdf/1706.03762v2.pdf", "1706.03762"],
    ["https://arxiv.org/abs/2301.00001?context=cs", "2301.00001"], ["arXiv:hep-th/9711200", "hep-th/9711200"], ["math.GT/0309136", "math/0309136"], ["2412.01234", "2412.01234"],
    ["epigenetic memory", null], ["1984 and surveillance", null], ["https://example.com/1706.03762", null]]) assert.strictEqual(arxivId(line), id, line);
});

test("arXiv's answer becomes the same text the daily job embeds", async () => {
  const { paperText } = await load();
  const entry = "<feed><title>Query</title><entry><published>2017-06-12</published><title>Attention &amp;\n  More</title><summary>  If $a &lt; b$,\n then &#39;yes&#39;. </summary></entry></feed>";
  assert.strictEqual(paperText(entry), "Attention & More\nIf $a < b$, then 'yes'.");
  assert.strictEqual(paperText("<feed><title>Query</title></feed>"), null);
  assert.strictEqual(paperText("<feed><entry><title>Error</title><summary>incorrect id</summary></entry></feed>"), null);
});
