import AsyncStorage from '@react-native-async-storage/async-storage';

/** Something saved on the device, or null if it is missing or damaged. */
export async function stored<T>(key: string): Promise<T | null> {
  try { return JSON.parse((await AsyncStorage.getItem(key)) ?? 'null'); } catch { return null; }
}
