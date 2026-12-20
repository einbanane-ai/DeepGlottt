#!/usr/bin/env bash
# Publish site/ to the gh-pages branch (served by GitHub Pages).
# Usage: scripts/publish_site.sh [remote]   (default: origin)
set -euo pipefail
cd "$(dirname "$0")/.."
remote="${1:-origin}"
# One fresh commit with only the site, so no history goes along.
commit=$(git commit-tree "HEAD:site" -m "Website")
git push --force "$remote" "$commit:refs/heads/gh-pages"
echo "Published $commit to $remote/gh-pages."
