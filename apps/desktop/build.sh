#!/usr/bin/env bash
# Builds DeepGlottt for Mac: apps/desktop/src-tauri/target/release/bundle/{macos,dmg}/.
#
#   apps/desktop/build.sh            # build the web interface, stage it with the code, bundle
#   apps/desktop/build.sh --stage    # only stage the payload (for `cargo tauri dev` or tests)
#
# The bundle carries the DeepGlottt code and the built web interface; everything else
# (Python, packages, Node.js, models) is downloaded by the app's setup on the learner's Mac.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PAYLOAD="$HERE/src-tauri/resources/app"
DIST=.next-desktop

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

say "1/3  Web interface"
(cd "$ROOT/web" && [ -d node_modules ] || npm ci --legacy-peer-deps)
(cd "$ROOT/web" && DEEPGLOTTT_NEXT_DIST_DIR=$DIST npm run build)
git -C "$ROOT" checkout -- web/next-env.d.ts 2>/dev/null || true

say "2/3  Staging the payload"
[ -d "$PAYLOAD" ] && chmod -R u+w "$PAYLOAD"
rm -rf "$PAYLOAD"
mkdir -p "$PAYLOAD/desktop"
rsync -a --exclude __pycache__ --exclude '*.pyc' "$ROOT/deepglottt" "$PAYLOAD/"
rsync -a "$ROOT/requirements" "$ROOT/requirements.txt" "$PAYLOAD/"
cp "$ROOT/LICENSE" "$ROOT/NOTICE" "$ROOT/pyproject.toml" "$PAYLOAD/"
# The module catalog treats a folder holding these two as a full install (every module on).
mkdir -p "$PAYLOAD/scripts" && cp "$ROOT/scripts/build_modules.py" "$PAYLOAD/scripts/"
cp "$HERE/configure.py" "$PAYLOAD/desktop/"
rsync -a "$ROOT/web/$DIST/standalone/" "$PAYLOAD/web/"
mkdir -p "$PAYLOAD/web/$DIST"
rsync -a "$ROOT/web/$DIST/static" "$PAYLOAD/web/$DIST/"
rsync -a "$ROOT/web/public/" "$PAYLOAD/web/public/"
# The build's cache and the dev-only copy of next.config are not needed at run time.
rm -rf "$PAYLOAD/web/$DIST/cache"
du -sh "$PAYLOAD"
[ "${1:-}" = "--stage" ] && exit 0

say "3/3  Bundling"
(cd "$HERE/src-tauri" && cargo tauri build --bundles app,dmg)
ls -lh "$HERE"/src-tauri/target/release/bundle/dmg/*.dmg
