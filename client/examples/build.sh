#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
revision=81a9f3aa223391c22fc56289734bfc2e73143d9c
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
curl -fsSL "https://codeload.github.com/bilalgursen/liquid-glass/tar.gz/$revision" |
  tar xz -C "$work" --strip-components=1
cp "$root"/gallery.{tsx,css} "$root"/controls.{tsx,css} "$root"/workbench.{tsx,css} "$root"/sweep.ts "$root"/vite.config.mjs "$root"/package.json "$work/"
cp "$root/index.template.html" "$work/index.html"
if [ -f "$root/package-lock.json" ]; then cp "$root/package-lock.json" "$work/"; fi
cd "$work"
export npm_config_cache="$work/cache"
if [ -f package-lock.json ]; then
  npm ci --no-audit --no-fund
else
  npm install --no-audit --no-fund
fi
./node_modules/.bin/vite build
cp dist/index.html "$root/index.html"
cp dist/LICENSES.txt "$root/LICENSES.txt"
cp "$root/controls.template.html" "$work/index.html"
./node_modules/.bin/vite build --outDir controls-dist
cp controls-dist/index.html "$root/controls.html"
cp package-lock.json "$root/package-lock.json"
cp "$root/sweep.template.html" "$work/index.html"
./node_modules/.bin/vite build --outDir sweep-dist
cp sweep-dist/index.html "$root/sweep.html"
