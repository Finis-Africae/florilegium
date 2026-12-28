// The few plain pieces every screen uses.
import { useState, type ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View, type PressableProps, type StyleProp, type TextStyle, type ViewStyle } from 'react-native';
import { LEVELS } from '@/data/words';
import { color, COLUMN, font } from '@/theme';

export const T = ({ children, style, ...rest }: { children: ReactNode; style?: StyleProp<TextStyle> } & Omit<React.ComponentProps<typeof Text>, 'style'>) => (
  <Text {...rest} style={[s.t, style]}>{children}</Text>
);
export const Note = (p: React.ComponentProps<typeof T>) => <T {...p} style={[s.note, p.style]} />;
export const Title = (p: React.ComponentProps<typeof T>) => <T role="heading" {...p} style={[s.title, p.style]} />;
export const Heading = (p: React.ComponentProps<typeof T>) => <T role="heading" aria-level={2} {...p} style={[s.heading, p.style]} />;
export const Column = ({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) => <View style={[s.column, style]}>{children}</View>;

export function Button({ label, onPress, quiet = false, disabled, style }: {
  label: string; onPress: () => unknown; quiet?: boolean; disabled?: boolean; style?: StyleProp<ViewStyle>;
}) {
  const [busy, setBusy] = useState(false);
  const press = async () => { setBusy(true); try { await onPress(); } finally { setBusy(false); } };
  return (
    <Pressable role="button" aria-busy={busy} disabled={disabled || busy} onPress={press}
      style={({ pressed }) => [s.button, quiet ? s.quiet : s.loud, (pressed || disabled) && { opacity: 0.55 }, style]}>
      <T style={[s.buttonText, !quiet && { color: color.paper }, busy && { opacity: 0 }]}>{label}</T>
      {busy && <ActivityIndicator style={StyleSheet.absoluteFill} color={quiet ? color.ink : color.paper} />}
    </Pressable>
  );
}

export const Tap = ({ style, ...p }: PressableProps & { style?: StyleProp<ViewStyle> }) => (
  <Pressable role="button" {...p} style={({ pressed }) => [style, pressed && { opacity: 0.5 }]} />
);

/** New papers on the left, classics on the right (DESIGN.md section 3.5). */
export function Slider({ level, onChange, compact = false }: { level: number; onChange: (level: number) => void; compact?: boolean }) {
  return (
    <View style={[s.slider, compact && { gap: 2 }]} role="radiogroup" aria-label="New papers or classics">
      <T style={s.end}>New</T>
      <View style={s.stops}>
        <View style={s.track} />
        {LEVELS.map((name, i) => (
          <Pressable key={name} role="radio" aria-checked={level === i + 1} aria-label={name} onPress={() => onChange(i + 1)} hitSlop={{ top: 8, bottom: 8 }} style={[s.stop, compact && { width: 34, height: 44 }]}>
            <View style={[s.dot, level === i + 1 && s.dotOn]} />
          </Pressable>
        ))}
      </View>
      <T style={s.end}>Classic</T>
    </View>
  );
}

const s = StyleSheet.create({
  t: { fontSize: 15, lineHeight: 21, color: color.ink, ...(Platform.OS === 'web' && { fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif' }) },
  note: { color: color.soft, fontSize: 14, lineHeight: 20 },
  title: { fontFamily: font.title, fontSize: 30, lineHeight: 36, letterSpacing: -0.3 },
  heading: { fontFamily: font.title, fontSize: 20, lineHeight: 26, marginTop: 32, marginBottom: 6 },
  column: { width: '100%', maxWidth: COLUMN, alignSelf: 'center', paddingHorizontal: 20 },
  button: { minHeight: 48, borderRadius: 24, paddingHorizontal: 22, alignItems: 'center', justifyContent: 'center' },
  loud: { backgroundColor: color.ink },
  quiet: { backgroundColor: color.wash },
  buttonText: { fontSize: 16, fontWeight: '600' },
  slider: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  end: { fontSize: 12, lineHeight: 16, color: color.soft },
  stops: { flexDirection: 'row', alignItems: 'center' },
  track: { position: 'absolute', left: 14, right: 14, height: 2, borderRadius: 1, backgroundColor: color.line },
  stop: { width: 40, height: 32, alignItems: 'center', justifyContent: 'center' },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: '#c3c3cc' },
  dotOn: { width: 18, height: 18, borderRadius: 9, backgroundColor: color.ink },
});
