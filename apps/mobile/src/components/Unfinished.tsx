import * as Linking from 'expo-linking';
import { Platform } from 'react-native';
import { start, useStore } from '@/data/store';
import { Button, Column, Note, Title } from './ui';

const PAGE = 'https://finis-africae.github.io/florilegium/';

/** Ratings first: the feed would show the same papers and spoil the comparison. */
export function Unfinished() {
  const left = useStore((s) => s.ratingsLeft);
  return (
    <Column style={{ flex: 1, justifyContent: 'center', gap: 12 }}>
      <Title>{left === 1 ? 'One paper left to rate' : `${left} papers left to rate`}</Title>
      <Note style={{ fontSize: 16, lineHeight: 23, marginBottom: 12 }}>Your feed opens as soon as you finish, already set up with what you told us.</Note>
      <Button label="Continue rating" onPress={() => (Platform.OS === 'web' ? location.assign('/florilegium/') : Linking.openURL(PAGE))} />
      <Button quiet label="I have finished" onPress={start} />
    </Column>
  );
}
