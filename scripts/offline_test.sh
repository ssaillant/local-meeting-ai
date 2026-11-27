#!/bin/sh
# Offline-operation verification. Run AFTER turning Wi-Fi off (and unplugging
# any network cable). Processes the bundled synthetic meeting with the real
# local model in a throwaway data folder, then removes that folder.
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
MODEL="${1:-}"

echo "1. Checking that this Mac is offline…"
if /usr/bin/curl -s -m 5 -o /dev/null https://www.apple.com 2>/dev/null; then
  echo "   ✗ The internet is reachable. Turn Wi-Fi off and run this again."; exit 1
fi
if /sbin/route -n get default >/dev/null 2>&1; then
  echo "   (a default route still exists, but the internet is not reachable)"
fi
echo "   ✓ no internet connection"

TMP="$(/usr/bin/mktemp -d "${TMPDIR:-/tmp}/lma-offline.XXXXXX")"
export LMA_DATA_DIR="$TMP"
mkdir -p "$TMP/transcripts"
cp "$HERE/tests/fixtures/2026-11-18 14-02-11 Call Recording.md" "$TMP/transcripts/"
/usr/bin/touch -t 202611181425 "$TMP/transcripts/"*.md

echo "2. Processing the synthetic meeting with the local model…"
if [ -n "$MODEL" ]; then "$HERE/bin/lma" latest --model "$MODEL"; else "$HERE/bin/lma" latest; fi
RC=$?
NOTES="$(ls "$TMP"/notes/*.md 2>/dev/null | head -1)"
echo
if [ $RC -eq 0 ] && [ -n "$NOTES" ] && grep -q "## 12. Uncertain" "$NOTES"; then
  echo "3. ✓ PASS: complete notes were produced with no network connection."
  RESULT=0
else
  echo "3. ✗ FAIL (exit code $RC): notes were not produced offline."
  RESULT=1
fi
rm -rf "$TMP"
exit $RESULT
