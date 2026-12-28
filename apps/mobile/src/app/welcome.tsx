// The first two minutes (DESIGN.md section 3.2). Every step after joining can be skipped, and each
// one is saved as you go, so closing the app in the middle loses nothing.
import { useEffect, useRef, useState } from 'react';
import { ScrollView, StyleSheet, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { AddTopics, field } from '@/components/AddTopics';
import { Fields } from '@/components/Fields';
import { Foot } from '@/components/Foot';
import { MathText } from '@/components/MathText';
import { Button, Column, Note, Slider, T, Tap, Title } from '@/components/ui';
import { api, type Paper, type Profile } from '@/data/api';
import { codeIn, forgetInvite, savedInvite } from '@/data/invite';
import { change, enter, removeStart, useStore } from '@/data/store';
import { abstractOf, LEVELS } from '@/data/words';
import { Flower, PaperFlower } from '@/flower/Flower';
import { toText } from '@/math/runs';
import { color, font, pigmentOf } from '@/theme';

export default function Welcome() {
  const me = useStore((s) => s.me);
  const [step, setStep] = useState(me ? 1 : 0);
  const { top } = useSafeAreaInsets();
  const page = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const [error, setError] = useState('');
  const go = (work: () => Promise<unknown>, next: number) => async () => {
    setError('');
    try { await work(); setStep(next); page.current?.scrollTo({ y: 0, animated: false }); } catch (e) { setError((e as Error).message); }
  };

  const [name, setName] = useState('');
  const [invite, setInvite] = useState('');
  const [linked, setLinked] = useState(true); // most people arrive with a link, so ask only when there is none
  useEffect(() => { void savedInvite().then((code) => { setInvite(code); setLinked(Boolean(code)); }); }, []);
  const [chosen, setChosen] = useState(() => new Set(me?.categories ?? []));
  const [picks, setPicks] = useState<Paper[]>([]);
  const [tapped, setTapped] = useState<Set<number>>(new Set());
  const pageOfPicks = useRef(0);
  const morePicks = async () => {
    const more = await api.call<Paper[]>('app_picks', { page: pageOfPicks.current++, shown: picks.map((p) => p.id) });
    setPicks((p) => [...p, ...more]);
  };

  const join = go(async () => {
    if (!name.trim()) throw new Error('Enter a name.');
    await api.signIn();
    try { enter(await api.call<Profile>('join_app', { invite: codeIn(invite) || invite.trim(), name })); } catch (e) {
      if (/invite/.test((e as Error).message)) setLinked(false); // let them paste another
      throw e;
    }
    void forgetInvite();
  }, 1);
  const toPicks = (fields: Set<string>) => go(async () => {
    setChosen(fields);
    await change({ categories: [...fields] });
    pageOfPicks.current = 0;
    setPicks(await api.call<Paper[]>('app_picks', { page: pageOfPicks.current++, shown: [] }));
    setTapped(new Set());
    api.call('warm_up').catch(() => {}); // not waited for: it only makes the first feed faster
  }, 2);

  return (
    <View style={{ flex: 1, paddingTop: top }}>
      <ScrollView ref={page} style={{ flex: 1 }} contentContainerStyle={{ paddingTop: step ? 20 : 0, paddingBottom: 36, ...(!step && { flexGrow: 1, justifyContent: 'center' }) }} keyboardShouldPersistTaps="handled">
        <Column>
          {step > 0 && <View style={s.steps} aria-label={`Step ${step} of 3`}>{[1, 2, 3].map((n) => <View key={n} style={[s.step, n <= step && { backgroundColor: color.ink }]} />)}</View>}

          {step === 0 && (
            <View style={{ gap: 10 }}>
              <View style={s.garden} aria-hidden>
                {([['cs.LG', 'Computer Science'], ['quant-ph', 'Physics'], ['q-fin.TR', 'Quantitative Finance'], ['math.NT', 'Mathematics'], ['q-bio.NC', 'Quantitative Biology']] as const).map(([c, g], i) => (
                  <View key={c} style={{ marginRight: -16, marginTop: [26, 6, 18, 0, 22][i] }}><Flower id={`welcome${i}`} category={c} group={g} classic={i % 2 === 1} size={74} stem /></View>
                ))}
              </View>
              <Title style={{ fontSize: 36, lineHeight: 41 }}>Florilegium</Title>
              <Note style={s.lead}>An endless feed of research papers, new and classic, chosen for what you are curious about.</Note>
              <TextInput style={field} value={name} onChangeText={setName} onSubmitEditing={join} placeholder="Your name" placeholderTextColor={color.soft} aria-label="Your name" maxLength={40} autoComplete="given-name" />
              {!linked && <TextInput style={field} value={invite} onChangeText={setInvite} onSubmitEditing={join} placeholder="Your invite link or code" placeholderTextColor={color.soft} aria-label="Your invite link or code" autoCapitalize="none" autoCorrect={false} />}
            </View>
          )}

          {step === 1 && (
            <View>
              <Title>What are you curious about?</Title>
              <Note style={s.lead}>Open a subject and choose as many fields as you like.</Note>
              <Fields chosen={chosen} onChange={setChosen} />
            </View>
          )}

          {step === 2 && (
            <View>
              <Title>Tap what looks interesting</Title>
              <Note style={s.lead}>Three or more, if you can. These papers matter more than the fields you chose.</Note>
              {picks.map((p) => <Pick key={p.id} paper={p} on={tapped.has(p.id)} onPress={() => setTapped((t) => { const next = new Set(t); if (!next.delete(p.id)) next.add(p.id); return next; })} />)}
              <Button quiet label="Show 12 more" style={{ marginTop: 16 }} onPress={() => morePicks().catch((e) => setError(e.message))} />
            </View>
          )}

          {step === 3 && (
            <View>
              <Title>Anything specific?</Title>
              <Note style={s.lead}>Add a topic such as “epigenetic memory”, or a link to a paper you love.</Note>
              <AddTopics />
              {me?.starts.filter((p) => p.kind !== 'paper').map((p) => (
                <View key={p.value} style={s.topic}><T style={{ flex: 1 }}>{toText(p.label)}</T><Tap onPress={() => removeStart(p).catch(() => {})} style={{ minHeight: 40, justifyContent: 'center' }}><T style={{ color: color.soft }}>Remove</T></Tap></View>
              ))}
              <Title style={{ marginTop: 40 }}>New papers or classics?</Title>
              <Note style={s.lead}>You can move this at any time, at the top of your feed.</Note>
              <Slider level={me?.classic_level ?? 2} onChange={(classic_level) => change({ classic_level }).catch((e) => setError(e.message))} />
              <Note style={{ marginTop: 4 }}>{LEVELS[(me?.classic_level ?? 2) - 1]}</Note>
            </View>
          )}
        </Column>
      </ScrollView>
      {step === 0 && <Foot label="Continue" onPress={join} error={error} />}
      {step === 1 && <Foot label="Continue" onPress={toPicks(chosen)} second={{ label: 'Surprise me', onPress: toPicks(new Set()) }} error={error} />}
      {step === 2 && <Foot label={tapped.size ? `Continue with ${tapped.size}` : 'Skip'} onPress={go(() => change({ add_papers: [...tapped] }), 3)} second={{ label: 'Back', onPress: () => setStep(1) }} error={error} />}
      {step === 3 && <Foot label="Start scrolling" onPress={go(async () => enter(await change({ ready: true })), 3)} error={error} />}
    </View>
  );
}

function Pick({ paper, on, onPress }: { paper: Paper; on: boolean; onPress: () => void }) {
  const category = useStore((s) => s.categories.get(paper.categories[0]));
  const c = pigmentOf(category?.group_name);
  return (
    <Tap role="checkbox" aria-checked={on} onPress={onPress} style={[s.pick, on && { borderColor: c.petal, backgroundColor: `${c.light}38` }]}>
      <PaperFlower paper={paper} group={category?.group_name} size={34} />
      <View style={{ flex: 1 }}>
        <MathText base={font.title} size={17.5} style={{ color: color.ink, lineHeight: 22 }}>{paper.title}</MathText>
        <MathText size={15.5} style={{ color: color.soft, marginTop: 4, lineHeight: 21 }} numberOfLines={2}>{abstractOf(paper)}</MathText>
      </View>
    </Tap>
  );
}

const s = StyleSheet.create({
  lead: { fontSize: 16, lineHeight: 23, marginTop: 4, marginBottom: 16 },
  steps: { flexDirection: 'row', gap: 6, marginBottom: 22 },
  step: { flex: 1, height: 3, borderRadius: 2, backgroundColor: color.line },
  garden: { flexDirection: 'row', height: 156, marginBottom: 8, marginLeft: -6 },
  pick: { flexDirection: 'row', gap: 12, padding: 14, borderRadius: 14, borderWidth: 1.5, borderColor: color.line, marginBottom: 10 },
  topic: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 6, borderBottomWidth: 1, borderBottomColor: color.line },
});
