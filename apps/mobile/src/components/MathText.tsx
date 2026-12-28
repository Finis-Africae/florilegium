import { memo } from 'react';
import { Platform, Text, type TextProps, type TextStyle } from 'react-native';
import { small, toRuns, type Run } from '@/math/runs';
import { font } from '@/theme';

const web = Platform.OS === 'web';

/** arXiv text for the feed: LaTeX as ordinary letters, with italics and small raised or lowered parts. */
export const MathText = memo(function MathText({ children, base = font.read, size, style, ...rest }: Omit<TextProps, 'children'> & {
  children: string; base?: string; size: number;
}) {
  const look = (r: Run): TextStyle | undefined => {
    if (r.code) return { fontFamily: Platform.select({ ios: 'Menlo', default: 'monospace' }), fontSize: size * 0.82 };
    if (!r.s && !r.it) return undefined;
    // Browsers can shift text up and down. Phones cannot, so `small` covers most cases there.
    const shift = r.s && web ? ({ position: 'relative', top: r.s === 'sup' ? -size * 0.34 : size * 0.16 } as TextStyle) : undefined;
    return { ...(r.it && base !== font.title && { fontFamily: font.italic }), ...(r.s && { fontSize: size * 0.72 }), ...shift };
  };
  return (
    <Text {...rest} style={[{ fontFamily: base, fontSize: size, lineHeight: Math.round(size * 1.46) }, style]}>
      {toRuns(children).map((r, i) => {
        const tiny = r.s && !web ? small(r) : null;
        if (tiny) return tiny;
        const s = look(r);
        const t = r.s === 'sup' && !web ? `^${r.t}` : r.t;
        return s ? <Text key={i} style={s}>{t}</Text> : t;
      })}
    </Text>
  );
});
