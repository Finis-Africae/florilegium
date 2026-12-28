// Choosing among 149 categories, in plain words (DESIGN.md sections 3.2 and 3.3).
import { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import type { Category } from '@/data/api';
import { useStore } from '@/data/store';
import { Flower } from '@/flower/Flower';
import { color, pigmentOf } from '@/theme';
import { Icon } from './Icon';
import { Note, T, Tap } from './ui';

const GROUPS: [string, string, string][] = [ // arXiv's group, what we call it, what is inside
  ['Physics', 'Physics', 'Space, matter, light, and everything that moves'],
  ['Mathematics', 'Mathematics', 'Numbers, shapes, chance, and proof'],
  ['Computer Science', 'Computer science', 'Artificial intelligence, robots, security, and software'],
  ['Quantitative Biology', 'Biology', 'Cells, genes, brains, and evolution'],
  ['Statistics', 'Statistics', 'Learning from data without fooling yourself'],
  ['Economics', 'Economics', 'Choices, markets, and policy'],
  ['Electrical Engineering and Systems Science', 'Signals and engineering', 'Speech, images, and control'],
  ['Quantitative Finance', 'Finance', 'Prices, risk, and trading'],
];

export function Fields({ chosen, onChange }: { chosen: Set<string>; onChange: (chosen: Set<string>) => void }) {
  const categories = useStore((s) => s.categories);
  const [open, setOpen] = useState<string | null>(null);
  const inside = useMemo(() => {
    const m = new Map<string, Category[]>();
    for (const c of categories.values()) if (c.code === c.canonical) m.set(c.group_name, [...(m.get(c.group_name) ?? []), c]);
    return m;
  }, [categories]);
  const toggle = (code: string) => { const next = new Set(chosen); if (!next.delete(code)) next.add(code); onChange(next); };

  return (
    <View>
      {GROUPS.map(([group, name, about]) => {
        const all = inside.get(group) ?? [];
        const count = all.filter((c) => chosen.has(c.code)).length;
        const shown = open === group;
        return (
          <View key={group} style={s.group}>
            <Tap aria-expanded={shown} onPress={() => setOpen(shown ? null : group)} style={s.head}>
              <Flower id={group} category={all[0]?.code ?? group} group={group} classic={false} size={40} />
              <View style={{ flex: 1 }}>
                <T style={s.name}>{name}</T>
                <Note>{count ? `${count} chosen` : about}</Note>
              </View>
              <View style={shown && { transform: [{ rotate: '180deg' }] }}><Icon name="down" size={20} color={color.soft} /></View>
            </Tap>
            {shown && all.map((c) => {
              const on = chosen.has(c.code);
              return (
                <Tap key={c.code} role="checkbox" aria-checked={on} onPress={() => toggle(c.code)} style={s.field}>
                  <View style={[s.box, on && { backgroundColor: pigmentOf(group).petal, borderColor: pigmentOf(group).petal }]}>{on && <Icon name="check" size={16} color={color.paper} />}</View>
                  <View style={{ flex: 1 }}>
                    <T style={{ fontWeight: '600' }}>{c.friendly}</T>
                    <Note>{c.plain}. <Note style={{ fontStyle: 'italic', color: color.text }}>{c.question}</Note></Note>
                  </View>
                </Tap>
              );
            })}
          </View>
        );
      })}
    </View>
  );
}
const s = StyleSheet.create({
  group: { borderBottomWidth: 1, borderBottomColor: color.line },
  head: { flexDirection: 'row', alignItems: 'center', gap: 13, paddingVertical: 13 },
  name: { fontSize: 17, lineHeight: 23, fontWeight: '600' },
  field: { flexDirection: 'row', gap: 13, paddingVertical: 11, paddingLeft: 8 },
  box: { width: 24, height: 24, borderRadius: 7, borderWidth: 1.5, borderColor: '#b4b4be', alignItems: 'center', justifyContent: 'center', marginTop: 1 },
});
