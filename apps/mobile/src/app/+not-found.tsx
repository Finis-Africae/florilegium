import { Redirect } from 'expo-router';

/** An address that leads nowhere opens the feed. */
export default function NotFound() { return <Redirect href="/" />; }
