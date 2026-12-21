#!/usr/bin/env bash
# Builds the Linux app on a Linux machine with Docker:
#   apps/desktop/build.sh --stage        (on any machine: builds the web interface and the payload)
#   apps/desktop/linux/build.sh          (here: compiles and bundles; the .deb lands in dist/)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DESKTOP="$(cd "$HERE/.." && pwd)"
[ -d "$DESKTOP/src-tauri/resources/app/web" ] || { echo "Stage the payload first: apps/desktop/build.sh --stage" >&2; exit 1; }
docker build -t deepglottt-desktop-linux "$HERE"
mkdir -p "$HERE/dist" "$HERE/cache/cargo" "$HERE/cache/target"
docker run --rm --cpus "${DEEPGLOTTT_BUILD_CPUS:-3}" \
  -v "$DESKTOP:/src" \
  -v "$HERE/cache/cargo:/root/.cargo/registry" \
  -v "$HERE/cache/target:/src/src-tauri/target" \
  -w /src/src-tauri deepglottt-desktop-linux \
  sh -c 'cargo tauri build --bundles deb && cp target/release/bundle/deb/*.deb /src/linux/dist/ && cargo build --release --example headless && cp target/release/examples/headless /src/linux/dist/'
ls -lh "$HERE/dist"
