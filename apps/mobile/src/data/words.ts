// Small sentences the app builds from data. Kept apart from the screens so they can be tested.
import { plain } from '../math/runs.ts';
import type { Paper, Reason } from './api.ts';

const day = (iso: string) => new Date(`${iso}T12:00:00`);
export function when(p: Pick<Paper, 'published' | 'layer'>, now = new Date()): string {
  const d = day(p.published);
  const days = Math.round((+now - +d) / 864e5);
  if (p.layer === 'classic') return `Classic, ${d.getFullYear()}`;
  if (days <= 0) return 'Today';
  if (days === 1) return 'Yesterday';
  if (days < 7) return `${days} days ago`;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(d.getFullYear() !== now.getFullYear() && { year: 'numeric' }) });
}

export function byline(p: Pick<Paper, 'authors' | 'author_count'>, most = 3): string {
  const shown = p.authors.slice(0, most).map(plain); // some names carry LaTeX accents
  const more = p.author_count - shown.length;
  if (more > 0) return `${shown.join(', ')} and ${more.toLocaleString('en-US')} more`;
  return shown.length > 1 ? `${shown.slice(0, -1).join(', ')} and ${shown.at(-1)}` : shown[0] ?? '';
}

/** Why a paper is in the feed, in two parts so the second can be set in italics. */
export function because(reason: Reason | null, nameOf: (code: string) => string): [string, string] | null {
  if (!reason) return null;
  const { type, text = '' } = reason;
  switch (type) {
    case 'like': return ['Because you liked ', text];
    case 'save': return ['Because you saved ', text];
    case 'share': return ['Because you shared ', text];
    case 'open': return ['Because you opened ', text];
    case 'expand': return ['Because you read ', text];
    case 'known': return ['Close to one you know: ', text];
    case 'paper': case 'link': return ['Because you chose ', text];
    case 'topic': return ['From your topic: ', text];
    case 'category': return ['From your field: ', nameOf(text)];
    case 'edge': return ['At the edge of what you like', ''];
    case 'field': return ['Something different, from another field', ''];
    default: return null; // a newer kind of reason
  }
}

export const LEVELS = ['Mostly new', 'Lean new', 'Balanced', 'Lean classic', 'Mostly classics'];
export const abstractOf = (p: Paper) => p.blocks.find((b) => b.type === 'abstract')?.text ?? '';
export const linkTo = (p: Pick<Paper, 'arxiv_id'>) => `https://arxiv.org/abs/${p.arxiv_id}`;
export const pdfOf = (p: Pick<Paper, 'arxiv_id'>) => `https://arxiv.org/pdf/${p.arxiv_id}`;
