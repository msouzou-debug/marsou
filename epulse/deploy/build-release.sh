#!/usr/bin/env bash
# Run on a build machine (needs Node 20+). Produces epulse-release.tar.gz with the built front end
# and a list of file fingerprints that install.sh checks on the server. The server needs no Node.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$(mktemp -d)/epulse-release"
(cd frontend && npm ci && npm run build)
mkdir -p "$OUT/frontend"
cp -r backend deploy README.md "$OUT/"
cp -r frontend/dist "$OUT/frontend/dist"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} + ; rm -rf "$OUT/backend/.pytest_cache" "$OUT"/backend/*.db
git rev-parse HEAD > "$OUT/VERSION" 2>/dev/null || date +%Y%m%d%H%M > "$OUT/VERSION"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
tar -C "$(dirname "$OUT")" -czf epulse-release.tar.gz epulse-release
echo "Built epulse-release.tar.gz ($(cat "$OUT/VERSION"))"
echo "Copy it to the server:  scp epulse-release.tar.gz administrator@<server>:/tmp/"
echo "Then on the server:     sudo bash -c 'cd /tmp && tar xzf epulse-release.tar.gz && bash epulse-release/deploy/install.sh'"
