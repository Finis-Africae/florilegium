import * as Linking from 'expo-linking';
import { router } from 'expo-router';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Icon } from '@/components/Icon';
import { Button, Column, Heading, Note, Slider, T, Tap, Title } from '@/components/ui';
import { Screen } from '@/components/Screen';
import { AddTopics } from '@/components/AddTopics';
import { removeStart, say, setLevel, useStore } from '@/data/store';
import { LEVELS } from '@/data/words';
import { toText } from '@/math/runs';
import { color } from '@/theme';

export default function You() {
  const me = useStore((s) => s.me)!;
  const categories = useStore((s) => s.categories);
  return (
    <Screen><ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingTop: 24, paddingBottom: 60 }} keyboardShouldPersistTaps="handled">
      <Column>
        <Title>{me.name}</Title>
        <Note style={{ marginTop: 6 }}>What you like and save also shapes your feed. Unlike a paper and its effect is gone.</Note>

        <Heading>New papers or classics</Heading>
        <Slider level={me.classic_level} onChange={setLevel} />
        <Note style={{ marginTop: 4 }}>{LEVELS[me.classic_level - 1]}: about {[2, 5, 8, 12, 17][me.classic_level - 1]} classics in every 20 papers.</Note>

        <Heading>Topics and papers you chose</Heading>
        <AddTopics />
        {me.starts.map((p) => (
          <View key={p.kind + p.value} style={s.row}>
            <T style={{ flex: 1 }} numberOfLines={2}>{toText(p.label)}</T>
            <Tap aria-label={`Remove ${toText(p.label)}`} style={s.remove} onPress={() => removeStart(p).catch((e: Error) => say(e.message))}><Icon name="close" size={18} color={color.soft} /></Tap>
          </View>
        ))}
        {!me.starts.length && <Note>Nothing yet. Add a topic above, or like papers in the feed.</Note>}

        <Heading>Fields</Heading>
        <Note>{me.categories.length ? me.categories.map((c) => categories.get(c)?.friendly ?? c).join(', ') : 'Every field. You asked to be surprised.'}</Note>
        <Button quiet label="Change fields" style={{ marginTop: 12, alignSelf: 'flex-start' }} onPress={() => router.push('/fields')} />

        <Heading>About</Heading>
        <Note>Your account lives only on this device for now. If you clear this browser or delete the app, it is gone. Signing in with Google or GitHub will come later and keep what you have.</Note>
        <Note style={{ marginTop: 10 }}>Thank you to arXiv for use of its open access interoperability. Florilegium is not affiliated with arXiv. Citation counts come from OpenAlex.</Note>
        <Tap role="link" onPress={() => Linking.openURL('https://github.com/Finis-Africae/florilegium')} style={{ minHeight: 44, justifyContent: 'center' }}><T style={{ textDecorationLine: 'underline' }}>Florilegium is open source</T></Tap>
      </Column>
    </ScrollView></Screen>
  );
}
const s = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: color.line },
  remove: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', marginRight: -12 },
});
