#!/usr/bin/env bash
# Run on a build machine (needs Node 20+). Produces esocial-release.tar.gz with the built front end
# and a list of file fingerprints that install.sh checks on the server. The server needs no Node.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$(mktemp -d)/esocial-release"
(cd frontend && npm ci && npm run build)
mkdir -p "$OUT/frontend"
cp -r backend deploy README.md "$OUT/"
cp -r frontend/dist "$OUT/frontend/dist"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} + ; rm -rf "$OUT/backend/.pytest_cache" "$OUT"/backend/*.db "$OUT/backend/media"
git rev-parse HEAD > "$OUT/VERSION" 2>/dev/null || date +%Y%m%d%H%M > "$OUT/VERSION"
(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
tar -C "$(dirname "$OUT")" -czf esocial-release.tar.gz esocial-release
echo "Built esocial-release.tar.gz ($(cat "$OUT/VERSION"))"
echo "Copy it to the server:  scp esocial-release.tar.gz administrator@<server>:/tmp/"
echo "Then on the server:     sudo bash -c 'cd /tmp && tar xzf esocial-release.tar.gz && bash esocial-release/deploy/install.sh'"
