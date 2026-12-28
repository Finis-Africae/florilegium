import { Tabs } from 'expo-router';
import { Platform } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Icon, type IconName } from '@/components/Icon';
import { color } from '@/theme';

const icon = (name: IconName) => function TabIcon({ focused }: { focused: boolean }) {
  const c = focused ? color.ink : color.soft;
  return <Icon name={name} size={24} color={c} fill={focused && name !== 'person' ? c : 'none'} />;
};

export default function TabsLayout() {
  const { bottom } = useSafeAreaInsets();
  return (
    <Tabs detachInactiveScreens={Platform.OS !== 'web'} screenOptions={{
      headerShown: false, tabBarActiveTintColor: color.ink, tabBarInactiveTintColor: color.soft,
      tabBarStyle: { backgroundColor: color.paper, borderTopColor: color.line, elevation: 0, height: 60 + bottom, paddingTop: 5, paddingBottom: bottom }, sceneStyle: { backgroundColor: color.paper },
      tabBarLabelStyle: { fontSize: 11.5, fontWeight: '600' }, tabBarLabelPosition: 'below-icon',
    }}>
      <Tabs.Screen name="index" options={{ title: 'Feed', tabBarIcon: icon('feed') }} />
      <Tabs.Screen name="library" options={{ title: 'Library', tabBarIcon: icon('shelf') }} />
      <Tabs.Screen name="you" options={{ title: 'You', tabBarIcon: icon('person') }} />
    </Tabs>
  );
}
