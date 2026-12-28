// Things that leave the app: opening arXiv and sharing.
import { Platform, Share } from 'react-native';
import * as Linking from 'expo-linking';
import { toText } from '@/math/runs';
import type { Paper } from './api';
import { did, say } from './store';
import { linkTo, pdfOf } from './words';

export function openPdf(p: Paper) { did('open', p.id); return Linking.openURL(pdfOf(p)); }
export function openArxiv(p: Paper) { did('open', p.id); return Linking.openURL(linkTo(p)); }

export async function share(p: Paper) {
  const title = toText(p.title), url = linkTo(p);
  try {
    if (Platform.OS !== 'web') { if ((await Share.share({ message: `${title}\n${url}` })).action === Share.dismissedAction) return; }
    else if (navigator.share) await navigator.share({ title, url });
    else { await navigator.clipboard.writeText(`${title}\n${url}`); say('Link copied'); }
    did('share', p.id);
  } catch { /* they closed the share sheet */ }
}
