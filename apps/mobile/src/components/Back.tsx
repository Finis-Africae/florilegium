import { router } from 'expo-router';
import { StyleSheet } from 'react-native';
import { color } from '@/theme';
import { Icon } from './Icon';
import { Column, Tap } from './ui';

export const Back = () => (
  <Column><Tap aria-label="Back" onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} style={s.back}><Icon name="back" size={26} color={color.ink} /></Tap></Column>
);
const s = StyleSheet.create({ back: { width: 48, height: 52, justifyContent: 'center', marginLeft: -7 } });
