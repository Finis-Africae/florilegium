'use dom';
// Exact math for the paper page, drawn by KaTeX. On phones this runs in a small web view.
import katex from 'katex';
import { plain, split } from './runs';

// Its styles and fonts are copied from the package, because Expo does not carry fonts named in CSS files.
// After updating katex, copy them again: `npm run copy-katex`.
const STYLES = `${(process.env.EXPO_BASE_URL ?? '').replace(/\/$/, '')}/katex/katex.min.css`;

function draw(tex: string, source: string) {
  try { return { __html: katex.renderToString(tex, { throwOnError: true, strict: 'ignore', trust: false, maxExpand: 200, maxSize: 10 }) }; } catch { return source; }
}

export default function Exact({ text, size, bold = false, color }: { text: string; size: number; bold?: boolean; color: string; dom?: import('expo/dom').DOMProps }) {
  return (
    <div style={{ fontFamily: bold ? 'Florilegium-SemiBold, Georgia, serif' : 'Florilegium-Regular, Georgia, serif', fontSize: size, lineHeight: bold ? 1.28 : 1.55, color, overflowWrap: 'break-word', textWrap: bold ? 'balance' : 'pretty' }}>
      <link rel="stylesheet" href={STYLES} precedence="default" />
      {split(text).map((p, i) => {
        if (p.tex === undefined) return <span key={i}>{plain(p.text)}</span>;
        const html = draw(p.tex, p.text);
        return typeof html === 'string' ? <code key={i} style={{ fontSize: '0.82em' }}>{html}</code> : <span key={i} dangerouslySetInnerHTML={html} />;
      })}
    </div>
  );
}
