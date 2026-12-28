import { useLocalSearchParams } from 'expo-router';
import { lazy, Suspense, useEffect, useState } from 'react';
import { ActivityIndicator, Platform, ScrollView, StyleSheet, View } from 'react-native';
import { Actions } from '@/components/PaperCard';
import { Screen } from '@/components/Screen';
import { Back } from '@/components/Back';
import { MathText } from '@/components/MathText';
import { Button, Column, Heading, Note, T, Title } from '@/components/ui';
import { openArxiv, openPdf } from '@/data/actions';
import { did, findPaper, useStore } from '@/data/store';
import { abstractOf, because, byline, when } from '@/data/words';
import { PaperFlower } from '@/flower/Flower';
import { color, font } from '@/theme';

const Exact = lazy(() => import('@/math/Exact'));
const dom = Platform.OS === 'web' ? undefined : { matchContents: true, scrollEnabled: false };

/** Quick text at once, exact math as soon as it is ready. */
const Reading = ({ text, size, bold = false }: { text: string; size: number; bold?: boolean }) => (
  <Suspense fallback={<MathText size={size} base={bold ? font.title : font.read} style={{ color: bold ? color.ink : color.text, lineHeight: size * (bold ? 1.28 : 1.55) }}>{text}</MathText>}>
    <Exact text={text} size={size} bold={bold} color={bold ? color.ink : color.text} dom={dom} />
  </Suspense>
);

export default function PaperPage() {
  const params = useLocalSearchParams<{ id: string[] }>();
  const arxiv = [params.id].flat().join('/');
  const paper = useStore((s) => Object.values(s.papers).find((p) => p.arxiv_id === arxiv));
  const categories = useStore((s) => s.categories);
  const [error, setError] = useState('');
  useEffect(() => { findPaper(arxiv).then((p) => (p ? did('open', p.id) : setError('This paper is not in Florilegium yet.')), (e) => setError(e.message)); }, [arxiv]);

  if (!paper) {
    return <Screen><Back /><Column style={{ gap: 12, paddingTop: 20 }}>{error ? <Title>{error}</Title> : <ActivityIndicator color={color.soft} />}</Column></Screen>;
  }
  const main = categories.get(paper.categories[0]);
  const why = because(paper.reason, (c) => categories.get(c)?.friendly ?? c);
  return (
    <Screen><ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 60 }}>
      <Back />
      <Column>
        <View style={s.top}>
          <View style={{ flex: 1 }}>
            <T style={{ fontWeight: '600' }}>{main?.friendly ?? paper.categories[0]}</T>
            <Note>{when(paper)}{paper.withdrawn ? ' · Withdrawn by the authors' : ''}</Note>
          </View>
          <PaperFlower paper={paper} group={main?.group_name} size={64} stem />
        </View>
        <Reading bold size={28} text={paper.title} />
        <Note style={{ marginTop: 12, fontSize: 15, lineHeight: 22 }}>{byline(paper, 10)}</Note>
        <Actions paper={paper} />
        <View style={{ marginTop: 14 }}><Reading size={18.5} text={abstractOf(paper)} /></View>
        <View style={s.buttons}>
          <Button label="Read the PDF" onPress={() => openPdf(paper)} style={{ flex: 1 }} />
          <Button quiet label="arXiv page" onPress={() => openArxiv(paper)} style={{ flex: 1 }} />
        </View>
        {why && <><Heading>Why you see this</Heading><T style={{ color: color.text }}>{why[0]}{why[1] ? <T style={{ fontFamily: font.italic, fontSize: 17 }}>{why[1]}</T> : null}</T></>}
        <Heading>{paper.categories.length > 1 ? 'Its fields' : 'Its field'}</Heading>
        {paper.categories.map((code) => {
          const c = categories.get(code);
          return <View key={code} style={s.field}><T style={{ fontWeight: '600' }}>{c?.friendly ?? code}</T>{c && <Note>{c.plain}</Note>}</View>;
        })}
        <Note style={{ marginTop: 20 }}>arXiv:{paper.arxiv_id}v{paper.version}</Note>
      </Column>
    </ScrollView></Screen>
  );
}
const s = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', gap: 16, marginBottom: 14, height: 92, overflow: 'visible' },
  buttons: { flexDirection: 'row', gap: 8, marginTop: 26 },
  field: { paddingVertical: 8 },
});
