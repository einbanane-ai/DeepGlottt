#!/usr/bin/env bash
# Builds DeepGlottt for Mac, for Apple Silicon and Intel in one app:
# apps/desktop/src-tauri/target/universal-apple-darwin/release/bundle/{macos,dmg}/.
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
(cd "$ROOT/web" && DEEPGLOTTT_NEXT_DIST_DIR=$DIST DEEPGLOTTT_DESKTOP_BUILD=1 npm run build)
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
# Image optimization is off in this build (see web/next.config.js), so sharp, the one package
# with native code for a single processor, is not needed.
rm -rf "$PAYLOAD/web/node_modules/sharp" "$PAYLOAD/web/node_modules/@img"
if find "$PAYLOAD/web" -name '*.node' -o -name '*.dylib' | grep -q .; then
  echo "Native code in the web payload would tie the app to one processor:" >&2
  find "$PAYLOAD/web" -name '*.node' -o -name '*.dylib' >&2
  exit 1
fi
# Next.js writes this computer's folder names into the build; they're nobody else's business.
{ grep -rlF "$ROOT" "$PAYLOAD/web" || true; } | while IFS= read -r file; do
  FROM="$ROOT" perl -pi -e 's/\Q$ENV{FROM}\E/\/deepglottt/g' "$file"
done
if grep -rlF "$HOME/" "$PAYLOAD"; then
  echo "These files still name this computer's home folder." >&2
  exit 1
fi
for address in $( (ifconfig 2>/dev/null || ip -4 addr) | awk '$1 == "inet" && $2 !~ /^127\./ { sub("/.*", "", $2); print $2 }'); do
  if grep -rlF "\"$address\"" "$PAYLOAD"; then
    echo "These files name this computer's network address." >&2
    exit 1
  fi
done
du -sh "$PAYLOAD"
[ "${1:-}" = "--stage" ] && exit 0

say "3/3  Bundling"
rustup target list --installed | grep -q x86_64-apple-darwin || rustup target add x86_64-apple-darwin
(cd "$HERE/src-tauri" && RUSTFLAGS="--remap-path-prefix=$HOME=/build" cargo tauri build --target universal-apple-darwin --bundles app,dmg)
ls -lh "$HERE"/src-tauri/target/universal-apple-darwin/release/bundle/dmg/*.dmg
