import { StyleSheet, View } from 'react-native';
import { useStore } from '@/data/store';
import { color } from '@/theme';
import { T } from './ui';

export function Toast() {
  const text = useStore((s) => s.toast);
  return (
    <View style={s.place} pointerEvents="none" aria-live="polite">
      {text ? <View style={s.toast}><T style={{ color: color.paper, fontWeight: '500' }}>{text}</T></View> : null}
    </View>
  );
}
const s = StyleSheet.create({
  place: { position: 'absolute', left: 20, right: 20, bottom: 104, alignItems: 'center' },
  toast: { backgroundColor: color.ink, borderRadius: 22, paddingHorizontal: 18, paddingVertical: 11 },
});
