import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, FlatList, StyleSheet, View } from 'react-native';
import { openPaper } from '@/components/PaperCard';
import { Screen } from '@/components/Screen';
import { MathText } from '@/components/MathText';
import { Button, Column, Note, T, Tap, Title } from '@/components/ui';
import type { Paper } from '@/data/api';
import { loadMine, useStore } from '@/data/store';
import { byline, when } from '@/data/words';
import { PaperFlower } from '@/flower/Flower';
import { color, font } from '@/theme';

type Kind = 'saved' | 'liked';

export default function Library() {
  const [kind, setKind] = useState<Kind>('saved');
  const [lists, setLists] = useState<Partial<Record<Kind, Paper[]>>>({});
  const [error, setError] = useState('');
  const load = useCallback((k: Kind) => loadMine(k).then((p) => { setLists((l) => ({ ...l, [k]: p })); setError(''); }, (e) => setError(e.message)), []);
  useFocusEffect(useCallback(() => { void load('saved'); void load('liked'); }, [load]));

  const list = lists[kind];
  const older = async () => {
    if (!list || list.length % 50 || !list.length) return;
    const next = await loadMine(kind, list.at(-1)!.at).catch(() => []);
    if (next.length) setLists((l) => ({ ...l, [kind]: [...list, ...next] }));
  };
  return (
    <Screen><FlatList
      style={{ flex: 1 }} data={list ?? []} keyExtractor={(p) => String(p.id)} renderItem={({ item }) => <Row id={item.id} />}
      onEndReached={older} contentContainerStyle={{ paddingBottom: 40 }}
      ListHeaderComponent={(
        <Column style={{ paddingTop: 24 }}>
          <Title>Your florilegium</Title>
          <View style={s.tabs} role="tablist">
            {(['saved', 'liked'] as const).map((k) => (
              <Tap key={k} role="tab" aria-selected={k === kind} onPress={() => setKind(k)} style={[s.tab, k === kind && s.tabOn]}>
                <T style={[s.tabText, k === kind && { color: color.ink }]}>{k === 'saved' ? 'Saved' : 'Liked'}</T>
              </Tap>
            ))}
          </View>
          {list && list.length > 0 && <Bouquet papers={list.slice(0, 24)} />}
        </Column>
      )}
      ListEmptyComponent={(
        <Column style={{ paddingVertical: 40, gap: 14 }}>
          {error && !list ? <><Note>{error}</Note><Button quiet label="Try again" onPress={() => load(kind)} /></>
            : !list ? <ActivityIndicator color={color.soft} />
            : <Note style={{ fontSize: 16, lineHeight: 23 }}>{kind === 'saved' ? 'Save a paper in the feed and its flower is kept here.' : 'Papers you like appear here. Each one teaches the feed what to look for.'}</Note>}
        </Column>
      )}
    /></Screen>
  );
}

/** The gathered flowers, standing side by side. */
function Bouquet({ papers }: { papers: Paper[] }) {
  const categories = useStore((st) => st.categories);
  return (
    <View style={s.bouquet} aria-hidden>
      {papers.map((p, i) => (
        <View key={p.id} style={{ marginRight: -14, marginTop: (i * 7) % 17 }}>
          <PaperFlower paper={p} group={categories.get(p.categories[0])?.group_name} size={50} stem />
        </View>
      ))}
    </View>
  );
}

function Row({ id }: { id: number }) {
  const paper = useStore((st) => st.papers[id]);
  const category = useStore((st) => st.categories.get(paper.categories[0]));
  return (
    <Tap role="link" onPress={() => openPaper(paper)}>
      <Column style={s.row}>
        <PaperFlower paper={paper} group={category?.group_name} size={38} />
        <View style={{ flex: 1 }}>
          <MathText base={font.title} size={18} style={{ color: color.ink, lineHeight: 23 }} numberOfLines={3}>{paper.title}</MathText>
          <Note style={{ marginTop: 4 }} numberOfLines={1}>{byline(paper, 2)}</Note>
          <Note numberOfLines={1}>{category?.friendly}, {when(paper).replace('Classic, ', '')}</Note>
        </View>
      </Column>
    </Tap>
  );
}

const s = StyleSheet.create({
  tabs: { flexDirection: 'row', gap: 22, marginTop: 14, borderBottomWidth: 1, borderBottomColor: color.line },
  tab: { minHeight: 44, justifyContent: 'center', borderBottomWidth: 2, borderBottomColor: 'transparent', marginBottom: -1 },
  tabOn: { borderBottomColor: color.ink },
  tabText: { fontWeight: '600', fontSize: 16, color: color.soft },
  bouquet: { flexDirection: 'row', flexWrap: 'wrap', paddingTop: 22, paddingRight: 14 },
  row: { flexDirection: 'row', gap: 13, paddingVertical: 16, borderBottomWidth: 1, borderBottomColor: color.line },
});
