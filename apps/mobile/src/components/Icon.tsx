import Svg, { Path } from 'react-native-svg';

const PATHS = {
  heart: 'M12 20.3C5.2 15.6 2.8 12.3 2.8 8.9C2.8 6.2 4.9 4.2 7.4 4.2C9.2 4.2 11 5.2 12 7C13 5.2 14.8 4.2 16.6 4.2C19.1 4.2 21.2 6.2 21.2 8.9C21.2 12.3 18.8 15.6 12 20.3Z',
  bookmark: 'M6 3.8H18V20.4L12 16L6 20.4Z',
  share: 'M12 15V3.6M7.6 7.6L12 3.4L16.4 7.6M5 12V20.2H19V12',
  more: 'M5.5 12H5.6M12 12H12.1M18.5 12H18.6',
  out: 'M8 5H19V16M19 5L6 18',
  back: 'M14.5 5L7.5 12L14.5 19',
  close: 'M6 6L18 18M18 6L6 18',
  feed: 'M4 5H20V11H4ZM4 15H20M4 19H14',
  shelf: 'M6 3.8H18V20.4L12 16L6 20.4Z',
  person: 'M12 11.4A3.9 3.9 0 1 0 12 3.6A3.9 3.9 0 0 0 12 11.4M4.4 20.4C5 16.5 8 14.4 12 14.4C16 14.4 19 16.5 19.6 20.4',
  down: 'M5.5 9L12 15.5L18.5 9',
  check: 'M5 12.5L10 17.5L19.5 7',
} as const;
export type IconName = keyof typeof PATHS;

export const Icon = ({ name, size = 22, color, fill = 'none' }: { name: IconName; size?: number; color: string; fill?: string }) => (
  <Svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
    <Path d={PATHS[name]} stroke={color} strokeWidth={name === 'more' ? 3 : 1.7} fill={fill} strokeLinecap="round" strokeLinejoin="round" />
  </Svg>
);
