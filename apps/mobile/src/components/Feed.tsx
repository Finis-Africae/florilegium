// The endless list. New papers are asked for eight cards before the end, so scrolling never waits.
import { FlashList, type FlashListRef, type ViewToken } from '@shopify/flash-list';
import { useNavigation } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Animated, Easing, Platform, StyleSheet, useWindowDimensions, View, type NativeScrollEvent, type NativeSyntheticEvent } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { get, mark, more, sawPaper, say, setLevel, useStore } from '@/data/store';
import { LEVELS } from '@/data/words';
import { Flower } from '@/flower/Flower';
import { color, COLUMN, font } from '@/theme';
import { openPaper, PaperCard } from './PaperCard';
import { Screen } from './Screen';
import { Button, Column, Note, Slider, T } from './ui';

const BAR = 54;
const AHEAD = 8;
// A card counts as seen after a second on screen (DESIGN.md section 7.4).
const viewability = { minimumViewTime: 1000, viewAreaCoveragePercentThreshold: 45 };
const renderItem = ({ item }: { item: number }) => <PaperCard id={item} inFeed />;

export function Feed() {
  const feed = useStore((s) => s.feed);
  const loading = useStore((s) => s.loadingFeed);
  const error = useStore((s) => s.feedError);
  const level = useStore((s) => s.me?.classic_level ?? 2);
  const { top } = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const list = useRef<FlashListRef<number>>(null);

  // The bar slides away while you read down and returns when you scroll back up.
  const [bar] = useState(() => new Animated.Value(0));
  const last = useRef({ y: 0, hidden: false });
  const onScroll = useCallback((e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const y = e.nativeEvent.contentOffset.y, by = y - last.current.y;
    if (Math.abs(by) < 6) return;
    const hidden = by > 0 && y > BAR * 2;
    if (hidden !== last.current.hidden) Animated.timing(bar, { toValue: hidden ? 1 : 0, duration: 190, easing: Easing.out(Easing.cubic), useNativeDriver: Platform.OS !== 'web' }).start();
    last.current = { y, hidden };
  }, [bar]);

  const onView = useCallback(({ viewableItems }: { viewableItems: ViewToken<number>[] }) => {
    for (const v of viewableItems) sawPaper(v.item);
  }, []);
  // Tapping Feed while in the feed goes back to the top.
  const navigation = useNavigation();
  useEffect(() => navigation.addListener('tabPress' as never, () => { if (navigation.isFocused()) list.current?.scrollToOffset({ offset: 0, animated: true }); }), [navigation]);
  useKeys(list);

  return (
    <Screen>
      <FlashList
        ref={list} data={feed} renderItem={renderItem} keyExtractor={String}
        onScroll={onScroll} scrollEventThrottle={32}
        onViewableItemsChanged={onView} viewabilityConfig={viewability}
        onEndReached={more} onEndReachedThreshold={2.5} drawDistance={900}
        maintainVisibleContentPosition={{ disabled: true }}
        contentContainerStyle={{ paddingTop: BAR }}
        ListFooterComponent={<Foot loading={loading} error={error} empty={!feed.length} />}
        testID="feed"
      />
      <Watch />
      <Animated.View style={[s.bar, { paddingTop: top, height: BAR + top, transform: [{ translateY: bar.interpolate({ inputRange: [0, 1], outputRange: [0, -BAR - top] }) }] }]}>
        <View style={s.inside}>
          <Flower id="florilegium" category="quant-ph" group="Computer Science" classic size={30} />
          {width > 420 && <T style={s.name}>Florilegium</T>}
          <View style={{ flex: 1 }} />
          <Slider compact level={level} onChange={(n) => { if (n !== level) { say(`Next papers: ${LEVELS[n - 1].toLowerCase()}`); void setLevel(n); } }} />
        </View>
      </Animated.View>
    </Screen>
  );
}

/** Asks for more once fewer than eight cards are left below the furthest one you have seen. */
function Watch() {
  const left = useStore((st) => st.feed.length - 1 - st.feed.findLastIndex((id) => st.seenMark[id]));
  const stuck = useStore((st) => st.loadingFeed || Boolean(st.feedError));
  useEffect(() => { if (left <= AHEAD && !stuck) void more(); }, [left, stuck]);
  return null;
}

function Foot({ loading, error, empty }: { loading: boolean; error: string; empty: boolean }) {
  if (error) return <Column style={s.foot}><Note style={{ textAlign: 'center' }}>{error}</Note><Button quiet label="Try again" onPress={more} /></Column>;
  if (!loading && !empty) return <View style={{ height: 120 }} />;
  return <Column style={s.foot}><ActivityIndicator color={color.soft} /><Note>{empty ? 'Choosing papers for you' : 'Finding more papers'}</Note></Column>;
}

/** On a computer: J and K move between papers, L likes, S saves, Enter opens. */
function useKeys(list: React.RefObject<FlashListRef<number> | null>) {
  const navigation = useNavigation();
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const press = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || !navigation.isFocused() || (e.target as HTMLElement).closest?.('input, textarea, a, button, [role=button], [role=link], [role=radio]')) return;
      const { feed, papers } = get();
      const y = (list.current?.getAbsoluteLastScrollOffset() ?? 0) + 8;
      let at = 0;
      while (at + 1 < feed.length && (list.current?.getLayout(at + 1)?.y ?? Infinity) <= y) at++;
      const go = (i: number) => { const to = list.current?.getLayout(i); if (to) list.current?.scrollToOffset({ offset: Math.max(0, i ? to.y : 0), animated: true }); };
      const paper = papers[feed[at]];
      const action = { j: () => go(at + 1), k: () => go(Math.max(0, at - 1)), l: () => mark(paper.id, 'liked'), s: () => mark(paper.id, 'saved'), Enter: () => openPaper(paper) }[e.key];
      if (action && paper) { e.preventDefault(); action(); }
    };
    addEventListener('keydown', press);
    return () => removeEventListener('keydown', press);
  }, [list, navigation]);
}

const s = StyleSheet.create({
  bar: { position: 'absolute', top: 0, left: 0, right: 0, backgroundColor: color.paper, borderBottomWidth: 1, borderBottomColor: color.line },
  inside: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8, width: '100%', maxWidth: COLUMN, alignSelf: 'center', paddingHorizontal: 20 },
  name: { fontFamily: font.title, fontSize: 19, lineHeight: 26, letterSpacing: -0.2 },
  foot: { alignItems: 'center', gap: 14, paddingVertical: 56, minHeight: 240 },
});
