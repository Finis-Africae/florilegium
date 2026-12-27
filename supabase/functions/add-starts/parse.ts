// Pure helpers, kept apart so Node can test them (jobs/tests/starts.test.js).

const LINK = /^(?:(?:www\.)?arxiv\.org\/(?:abs|pdf|html)\/|arxiv:)?(\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?\/\d{7})$/i;

/** The arXiv ID in a pasted link, or null if the line is a topic. */
export function arxivId(line: string): string | null {
  const bare = line.replace(/^https?:\/\//i, "").replace(/[?#].*$/, "").replace(/\.pdf$/i, "").replace(/v\d+$/i, "");
  const m = LINK.exec(bare);
  return m ? m[1].toLowerCase().replace(/\.[a-z]{2}\//, "/") : null; // math.GT/0309136 -> math/0309136
}

export const squash = (s: string) => s.split(/\s+/).filter(Boolean).join(" ");

const unescapeXml = (s: string) =>
  s.replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16)))
    .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n))
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");

/** Title and abstract as one text, exactly as the daily job embeds them; null if arXiv has no such paper. */
export function paperText(atom: string): string | null {
  const entry = /<entry>([\s\S]*?)<\/entry>/.exec(atom)?.[1];
  const title = entry && /<title>([\s\S]*?)<\/title>/.exec(entry)?.[1];
  const summary = entry && /<summary>([\s\S]*?)<\/summary>/.exec(entry)?.[1];
  if (!title || !summary || !/<published>/.test(entry!)) return null;
  return `${squash(unescapeXml(title))}\n${squash(unescapeXml(summary))}`;
}
