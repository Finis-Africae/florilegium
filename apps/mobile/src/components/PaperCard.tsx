import { router } from 'expo-router';
import { memo, useState } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';
import { openPdf, share } from '@/data/actions';
import type { Paper } from '@/data/api';
import { dismiss, expand, mark, useStore } from '@/data/store';
import { abstractOf, because, byline, when } from '@/data/words';
import { PaperFlower } from '@/flower/Flower';
import { toText } from '@/math/runs';
import { color, COLUMN, font, pigmentOf } from '@/theme';
import { Icon, type IconName } from './Icon';
import { MathText } from './MathText';
import { Column, Note, T, Tap } from './ui';

const LINES = 8;
export const openPaper = (p: Paper) => router.push({ pathname: '/paper/[...id]', params: { id: p.arxiv_id.split('/') } });

export function Action({ icon, label, on = false, tint = color.soft, onPress }: { icon: IconName; label: string; on?: boolean; tint?: string; onPress: () => void }) {
  return (
    <Tap onPress={onPress} aria-pressed={on} aria-label={label} style={s.action}>
      <Icon name={icon} size={21} color={on ? tint : color.soft} fill={on ? tint : 'none'} />
      <T style={[s.actionText, on && { color: color.ink }]}>{label}</T>
    </Tap>
  );
}

export function Actions({ paper }: { paper: Paper }) {
  const group = useStore((st) => st.categories.get(paper.categories[0])?.group_name);
  const tint = pigmentOf(group).petal;
  return (
    <View style={s.actions}>
      <Action icon="heart" label={paper.liked ? 'Liked' : 'Like'} on={paper.liked} tint={tint} onPress={() => mark(paper.id, 'liked')} />
      <Action icon="bookmark" label={paper.saved ? 'Saved' : 'Save'} on={paper.saved} tint={tint} onPress={() => mark(paper.id, 'saved')} />
      <Action icon="share" label="Share" onPress={() => share(paper)} />
      <View style={{ flex: 1 }} />
      <Action icon="out" label="PDF" onPress={() => openPdf(paper)} />
    </View>
  );
}

export const PaperCard = memo(function PaperCard({ id, inFeed = false }: { id: number; inFeed?: boolean }) {
  const paper = useStore((st) => st.papers[id]);
  const category = useStore((st) => st.categories.get(paper.categories[0]));
  const nameOf = useStore((st) => st.categories);
  const full = useStore((st) => st.open[id]);
  const gone = useStore((st) => st.gone[id]);
  const [menuFor, setMenuFor] = useState(0); // the list reuses cards, so remember which paper the menu is for
  const { width } = useWindowDimensions();

  if (gone && inFeed) {
    return (
      <Column style={[s.card, s.folded]}>
        <Note style={{ flex: 1 }}>{gone === 'known' ? 'You know this one, so it will not come back.' : 'You will see fewer papers like this.'}</Note>
        <Tap onPress={() => dismiss(id, null)} style={s.undo}><T style={{ fontWeight: '600' }}>Undo</T></Tap>
      </Column>
    );
  }
  const abstract = abstractOf(paper);
  const why = inFeed ? because(paper.reason, (c) => nameOf.get(c)?.friendly ?? c) : null;
  const long = abstract.length > LINES * (Math.min(width, COLUMN) - 40) / 7.9;
  const menu = menuFor === id;
  return (
    <Column style={s.card}>
      <View style={s.top}>
        <PaperFlower paper={paper} group={category?.group_name} size={38} />
        <View style={{ flex: 1 }}>
          <T style={s.category} numberOfLines={1}>{category?.friendly ?? paper.categories[0]}</T>
          <Note style={s.date}>{when(paper)}{paper.withdrawn ? ' · Withdrawn' : ''}</Note>
        </View>
        {inFeed && (
          <Tap aria-label="More" aria-expanded={menu} onPress={() => setMenuFor(menu ? 0 : id)} style={s.more}><Icon name="more" color={color.soft} /></Tap>
        )}
      </View>
      {menu && (
        <View style={s.menu}>
          <Tap onPress={() => { setMenuFor(0); dismiss(id, 'not_interested'); }} style={s.menuItem}><T style={s.menuText}>Not interested</T></Tap>
          <Tap onPress={() => { setMenuFor(0); dismiss(id, 'known'); }} style={s.menuItem}><T style={s.menuText}>I already know this one</T></Tap>
        </View>
      )}
      <Tap role="link" onPress={() => openPaper(paper)} aria-label={toText(paper.title)}>
        <MathText base={font.title} size={23} style={s.title}>{paper.title}</MathText>
      </Tap>
      <Note style={s.authors}>{byline(paper)}</Note>
      <Tap onPress={() => (long ? expand(id) : openPaper(paper))} role={undefined} aria-expanded={long ? Boolean(full) : undefined}>
        <MathText size={17.5} style={s.abstract} numberOfLines={full ? undefined : LINES}>{abstract}</MathText>
        {long && <T style={s.readMore}>{full ? 'Show less' : 'Read more'}</T>}
      </Tap>
      {why && (
        <T style={s.why} numberOfLines={1}>{why[0]}{why[1] ? <T style={s.whyWhat}>{toText(why[1])}</T> : null}</T>
      )}
      <Actions paper={paper} />
    </Column>
  );
});

const s = StyleSheet.create({
  card: { paddingTop: 26, paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: color.line },
  folded: { flexDirection: 'row', alignItems: 'center', paddingTop: 12, gap: 12 },
  undo: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 8 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 11, marginBottom: 14 },
  category: { fontSize: 14.5, lineHeight: 19, fontWeight: '600' },
  date: { fontSize: 13.5, lineHeight: 18 },
  more: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', marginRight: -10 },
  menu: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  menuItem: { backgroundColor: color.wash, borderRadius: 20, minHeight: 40, justifyContent: 'center', paddingHorizontal: 16 },
  menuText: { fontSize: 14.5, fontWeight: '500' },
  title: { color: color.ink, lineHeight: 29, letterSpacing: -0.2 },
  authors: { marginTop: 7 },
  abstract: { color: color.text, marginTop: 12 },
  readMore: { color: color.soft, fontWeight: '600', fontSize: 14, marginTop: 6 },
  why: { fontSize: 13.5, lineHeight: 19, color: color.soft, marginTop: 16 },
  whyWhat: { fontFamily: font.italic, fontSize: 15, lineHeight: 19, color: color.text },
  actions: { flexDirection: 'row', alignItems: 'center', marginTop: 10, marginHorizontal: -8 },
  action: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 44, paddingHorizontal: 8 },
  actionText: { fontSize: 14, color: color.soft, fontWeight: '500', minWidth: 38 },
});
