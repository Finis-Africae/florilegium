import { StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { color } from '@/theme';
import { Button, Column, T } from './ui';

/** The main button of a step, always in reach. */
export function Foot({ label, onPress, second, error }: { label: string; onPress: () => unknown; second?: { label: string; onPress: () => unknown }; error?: string }) {
  const { bottom } = useSafeAreaInsets();
  return (
    <View style={[s.foot, { paddingBottom: bottom + 12 }]}>
      <Column style={{ gap: 8 }}>
        {error ? <T role="alert" style={{ color: color.alarm }}>{error}</T> : null}
        <View style={{ flexDirection: 'row', gap: 8 }}>
          {second && <Button quiet label={second.label} onPress={second.onPress} style={{ flex: 1 }} />}
          <Button label={label} onPress={onPress} style={{ flex: 1.4 }} />
        </View>
      </Column>
    </View>
  );
}
const s = StyleSheet.create({ foot: { paddingTop: 12, borderTopWidth: 1, borderTopColor: color.line, backgroundColor: color.paper } });
