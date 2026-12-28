# The app

Expo and React Native change with every release, so check the docs for the SDK version in `package.json` before using an API: `https://docs.expo.dev/versions/v<major>.0.0/`.

- Screens are in `src/app/` (Expo Router). Everything else stays outside that folder.
- Install packages with `npx expo install <package>`, which picks matching versions.
- Before finishing: `npm run typecheck`, `npm test`, and `npx expo-doctor`.
- Decisions and traps are in `PROGRESS.md` at the root of the repository.
