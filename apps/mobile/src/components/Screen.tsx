import { useIsFocused } from 'expo-router';
import { useEffect, useRef, type ReactNode } from 'react';
import { Platform, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { color } from '@/theme';

/**
 * Browsers forget how far you scrolled when a screen is hidden, so on the web covered screens stay in
 * place underneath (see the two layouts). `inert` keeps keyboards and screen readers out of them.
 */
export function Screen({ children }: { children: ReactNode }) {
  const focused = useIsFocused();
  const view = useRef<React.ComponentRef<typeof View>>(null);
  const { top } = useSafeAreaInsets();
  useEffect(() => { if (Platform.OS === 'web' && view.current) (view.current as unknown as HTMLElement).inert = !focused; }, [focused]);
  return <View ref={view} style={{ flex: 1, paddingTop: top, backgroundColor: color.paper }}>{children}</View>;
}
