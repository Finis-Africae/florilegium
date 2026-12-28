import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { ActivityIndicator, Platform, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { Button, Column, Note, Title } from '@/components/ui';
import { Toast } from '@/components/Toast';
import { Unfinished } from '@/components/Unfinished';
import '@/data/invite'; // first: it reads the address before the router changes it
import { start, useStore } from '@/data/store';
import { fonts } from '@/fonts';
import { color } from '@/theme';

// On the web a screen under a see-through one stays laid out, which keeps your place in the feed.
const over = Platform.OS === 'web' ? { presentation: 'transparentModal' as const, animation: 'none' as const } : {};
SplashScreen.preventAutoHideAsync().catch(() => {});

export default function Layout() {
  const [loaded, failed] = useFonts(fonts); // if the fonts fail, the system's own are fine
  const status = useStore((s) => s.status);
  const error = useStore((s) => s.error);
  useEffect(() => { void start(); }, []);
  const waiting = !(loaded || failed) || status === 'loading';
  useEffect(() => { if (!waiting) SplashScreen.hideAsync().catch(() => {}); }, [waiting]);

  return (
    <SafeAreaProvider style={{ backgroundColor: color.paper }}>
      <StatusBar style="dark" />
      {waiting ? <View style={{ flex: 1, justifyContent: 'center' }}><ActivityIndicator color={color.soft} aria-label="Loading" /></View>
        : status === 'rating' ? <Unfinished />
        : status === 'error' ? (
          <Column style={{ flex: 1, justifyContent: 'center', gap: 12 }}>
            <Title>Florilegium could not open</Title><Note>{error}</Note><Button label="Try again" onPress={start} />
          </Column>
        ) : (
          <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: color.paper } }}>
            <Stack.Protected guard={status === 'ready'}>
              <Stack.Screen name="(tabs)" />
              <Stack.Screen name="paper/[...id]" options={over} />
              <Stack.Screen name="fields" options={over} />
            </Stack.Protected>
            <Stack.Protected guard={status === 'welcome'}><Stack.Screen name="welcome" /></Stack.Protected>
          </Stack>
        )}
      <Toast />
    </SafeAreaProvider>
  );
}
