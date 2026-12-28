import { router } from 'expo-router';
import { useState } from 'react';
import { ScrollView } from 'react-native';
import { Fields } from '@/components/Fields';
import { Screen } from '@/components/Screen';
import { Foot } from '@/components/Foot';
import { Back } from '@/components/Back';
import { Column, Note, Title } from '@/components/ui';
import { change, say, useStore } from '@/data/store';

export default function ChangeFields() {
  const me = useStore((s) => s.me)!;
  const [chosen, setChosen] = useState(() => new Set(me.categories));
  const save = async () => {
    try { await change({ categories: [...chosen] }, true); router.back(); } catch (e) { say((e as Error).message); }
  };
  return (
    <Screen>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 40 }}>
        <Back />
        <Column style={{ gap: 6 }}>
          <Title>Your fields</Title>
          <Note style={{ marginBottom: 8 }}>Papers you choose, like, and save shape your feed the most. Fields decide what counts as something different.</Note>
          <Fields chosen={chosen} onChange={setChosen} />
        </Column>
      </ScrollView>
      <Foot label="Save" onPress={save} />
    </Screen>
  );
}
