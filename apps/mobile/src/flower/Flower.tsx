import { memo } from 'react';
import Svg, { Circle, G, Path } from 'react-native-svg';
import type { Paper } from '@/data/api';
import { pigmentOf } from '@/theme';
import { flowerShape } from './shape';

/** The flower of one paper. `stem` draws it as a pressed specimen, for large sizes. */
export const Flower = memo(function Flower({ id, category, group, classic, size, stem = false }: {
  id: string; category: string; group?: string; classic: boolean; size: number; stem?: boolean;
}) {
  const f = flowerShape(id, category, classic);
  const c = pigmentOf(group);
  const lean = (f.petals[0].turn % 24) - 12;
  return (
    <Svg width={size} height={stem ? size * 1.7 : size} viewBox={stem ? '-50 -50 100 170' : '-50 -50 100 100'} aria-hidden>
      {stem && (
        <G>
          <Path d={`M0 8C${lean} 50 ${-lean / 2} 80 ${lean / 3} 118`} stroke="#4d7a52" strokeWidth={3} fill="none" strokeLinecap="round" />
          <Path d={`M${lean * 0.35} 66C22 48 38 52 44 40C46 66 26 78 ${lean * 0.2} 76Z`} fill="#7fa883" />
          <Path d={`M${lean * 0.1} 92C-18 78 -32 82 -40 72C-40 94 -22 102 ${lean * 0.15} 100Z`} fill="#5f9065" />
        </G>
      )}
      {f.petals.map((p, i) => <Path key={i} d={p.d} fill={c.petal} fillOpacity={i % 2 ? 0.86 : 1} transform={`rotate(${p.turn})`} />)}
      {f.inner.map((p, i) => <Path key={`i${i}`} d={p.d} fill={c.light} transform={`rotate(${p.turn})`} />)}
      <Circle r={f.heart} fill={group === 'Quantitative Finance' ? '#6b3f12' : '#f3c33c'} />
      {f.seeds.map(([x, y], i) => <Circle key={`s${i}`} cx={x} cy={y} r={1.3} fill={group === 'Quantitative Finance' ? '#f3c33c' : '#8a5a00'} />)}
    </Svg>
  );
});

export const PaperFlower = ({ paper, group, ...rest }: { paper: Paper; group?: string; size: number; stem?: boolean }) => (
  <Flower id={paper.arxiv_id} category={paper.categories[0]} group={group} classic={paper.layer === 'classic'} {...rest} />
);
