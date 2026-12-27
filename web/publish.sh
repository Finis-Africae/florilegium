#!/bin/sh
# Publish the rating page to GitHub Pages: copies this folder to the gh-pages branch, which holds
# nothing else. Does not touch your working branch.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
remote=$(git -C "$here" remote get-url origin)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
(cd "$here" && tar cf - --exclude publish.sh --exclude .DS_Store .) | tar xf - -C "$out"
touch "$out/.nojekyll"
cd "$out"
git init -q -b gh-pages
git add -A
git -c user.name="florilegium publish" -c user.email="noreply@github.com" commit -q -m "${1:-Publish rating page}"
git push -q --force "$remote" gh-pages
echo "Published. Changes appear in about a minute."
