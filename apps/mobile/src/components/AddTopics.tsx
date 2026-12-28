import { useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';
import { addTopics } from '@/data/store';
import { color } from '@/theme';
import { Button, T } from './ui';

export function AddTopics() {
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const add = async () => {
    if (!text.trim()) return;
    setError('');
    try {
      const missing = await addTopics(text);
      setText('');
      if (missing.length) setError(`Not found on arXiv: ${missing.join(', ')}`);
    } catch (e) { setError((e as Error).message); }
  };
  return (
    <View style={{ marginBottom: 6 }}>
      <View style={s.row}>
        <TextInput style={s.input} value={text} onChangeText={setText} onSubmitEditing={add} placeholder="A topic, or an arXiv link" placeholderTextColor={color.soft}
          aria-label="A topic, or an arXiv link" maxLength={300} returnKeyType="done" autoCapitalize="none" />
        <Button quiet label="Add" onPress={add} disabled={!text.trim()} />
      </View>
      {error ? <T role="alert" style={{ color: color.alarm, marginTop: 8 }}>{error}</T> : null}
    </View>
  );
}
export const field = { minHeight: 48, borderRadius: 12, borderWidth: 1, borderColor: '#c3c3cc', paddingHorizontal: 14, fontSize: 16, color: color.ink, backgroundColor: color.paper } as const;
const s = StyleSheet.create({ row: { flexDirection: 'row', gap: 8 }, input: { ...field, flex: 1 } });
