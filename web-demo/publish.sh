#!/bin/sh
# Copies the demo page and its service worker to the gh-pages branch (GitHub Pages serves that branch).
# The Python code is not copied: the page loads it from the main branch, so pushing to main updates the demo.
set -e
root=$(git rev-parse --show-toplevel); tmp=$(mktemp -d)
git -C "$root" worktree add "$tmp" gh-pages
cp "$root/web-demo/index.html" "$root/web-demo/sw.js" "$tmp/" && touch "$tmp/.nojekyll"
git -C "$tmp" add -A && git -C "$tmp" commit -m "Update live demo page" || true
git -C "$tmp" push origin gh-pages
git -C "$root" worktree remove "$tmp"
