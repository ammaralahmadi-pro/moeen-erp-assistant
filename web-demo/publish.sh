#!/bin/sh
# Builds the live demo site (Pyodide runtime + the app code from this checkout) and pushes it to gh-pages.
# Usage: web-demo/publish.sh PYODIDE_DIR   (an unpacked Pyodide 314.0.8 release)
set -e
root=$(git rev-parse --show-toplevel); tmp=$(mktemp -d)
git -C "$root" worktree add "$tmp" gh-pages
find "$tmp" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
python3 "$root/web-demo/build_site.py" "$1" "$tmp"
printf '# Moeen live demo\n\nBuilt by web-demo/build_site.py from main. Do not edit here.\n' > "$tmp/README.md"
git -C "$tmp" add -A && git -C "$tmp" commit -m "Update live demo" || true
git -C "$tmp" push origin gh-pages
git -C "$root" worktree remove "$tmp"
