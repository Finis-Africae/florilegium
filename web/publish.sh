#!/bin/sh
# Publish to GitHub Pages: the rating page at the top, the app under app/. Replaces the gh-pages
# branch, which holds nothing else. Does not touch your working branch.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
app="$here/../apps/mobile"
remote=$(git -C "$here" remote get-url origin)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
(cd "$here" && tar cf - --exclude publish.sh --exclude .DS_Store .) | tar xf - -C "$out"
[ -d "$app/node_modules" ] || (cd "$app" && npm ci)
(cd "$app" && npx expo export --platform web --output-dir "$out/app" --clear </dev/null)
cp "$out/app/index.html" "$out/404.html"   # links to a paper open the app
touch "$out/.nojekyll"                     # without it GitHub hides the folder _expo
cd "$out"
git init -q -b gh-pages
git add -A
git -c user.name="florilegium publish" -c user.email="noreply@github.com" commit -q -m "${1:-Publish}"
git push -q --force "$remote" gh-pages
echo "Published. Changes appear in about a minute."
