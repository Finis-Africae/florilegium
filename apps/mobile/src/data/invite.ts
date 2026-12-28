// The invite in the link that opened the app. The router changes the address as soon as it starts,
// so this is read first, when the file loads, and kept until the person has joined.
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Linking from 'expo-linking';
import { Platform } from 'react-native';

const SAVED = 'florilegium-invite';
/** Accepts a whole link or just the code. */
export const codeIn = (text: string) => /[#?&]invite=([\w-]+)/.exec(text)?.[1] ?? '';
const here = Platform.OS === 'web' ? codeIn(location.href) : '';
if (here) void AsyncStorage.setItem(SAVED, here);

export async function savedInvite() {
  return here || codeIn((Platform.OS !== 'web' && (await Linking.getInitialURL())) || '') || (await AsyncStorage.getItem(SAVED)) || '';
}
export const forgetInvite = () => AsyncStorage.removeItem(SAVED);
