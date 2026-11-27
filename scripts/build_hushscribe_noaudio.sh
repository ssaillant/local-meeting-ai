#!/bin/sh
# Build HushScribe from source with two local changes (vendor/hushscribe-local-meeting-ai.patch):
#   1. the system-audio buffer file is removed, so call audio is never written to disk;
#   2. the Meeting Notes window (app/MeetingNotes) is built in and replaces the
#      Transcript Viewer, so recording and notes live in one app.
#
#   scripts/build_hushscribe_noaudio.sh            build only -> vendor/dist/HushScribe.app (delete it afterwards)
#   scripts/build_hushscribe_noaudio.sh --install  build, then replace /Applications/HushScribe.app
#
# Needs: Xcode command-line tools (swift), network access to GitHub for the
# Swift package dependencies, and the notarised HushScribe.app already in
# /Applications (its precompiled mlx.metallib and icon are reused, because
# compiling Metal shaders would require full Xcode).
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
V="$HERE/vendor"
# The build uses its own copy of the source (vendor/hushscribe-build, pinned to the
# local-meeting-ai changes) so that work going on in vendor/hushscribe-src, such as preparing
# branches to offer upstream, can never change what gets installed.
SRC="${HUSHSCRIBE_SRC:-$V/hushscribe-build}"
[ -d "$SRC" ] || SRC="$V/hushscribe-src"
PATCH="$V/hushscribe-local-meeting-ai.patch"
OUT="$V/dist/HushScribe.app"
REF="${HUSHSCRIBE_REF:-51103f0c8f97344ec7ecdf6480a2ee53cd9a0e92}"   # v3.5.0 source

if [ ! -d "$SRC/.git" ]; then
  git clone https://github.com/drcursor/HushScribe "$SRC"
  git -C "$SRC" checkout -q "$REF"
  git -C "$SRC" apply "$PATCH"
fi
# The patch must be in place: no code path may write captured call audio.
if grep -q 'hushscribe_sys_audio_' "$SRC/HushScribe/Sources/HushScribe/Audio/SystemAudioCapture.swift"; then
  echo "ERROR: the source still writes the system-audio buffer; patch not applied." >&2; exit 1
fi

( cd "$SRC/HushScribe" && swift build -c release )
BIN="$SRC/HushScribe/.build/release/HushScribe"
[ -x "$BIN" ] || { echo "ERROR: build produced no binary" >&2; exit 1; }

REFAPP="${HUSHSCRIBE_REFERENCE_APP:-/Applications/HushScribe.app}"
rm -rf "$OUT"; mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources"
cp "$BIN" "$OUT/Contents/MacOS/HushScribe"
cp "$SRC/HushScribe/Sources/HushScribe/Info.plist" "$OUT/Contents/Info.plist"
# Where the embedded Meeting Notes window finds the notes engine. Written into the built
# app only, so the source tree carries no machine-specific path.
/usr/libexec/PlistBuddy -c "Add :LMAPath string $HERE/bin/lma" "$OUT/Contents/Info.plist" 2>/dev/null \
  || /usr/libexec/PlistBuddy -c "Set :LMAPath $HERE/bin/lma" "$OUT/Contents/Info.plist"
cp "$SRC/HushScribe/Sources/HushScribe/Assets/AppIcon.icns" "$SRC/HushScribe/Sources/HushScribe/Assets/logo.svg" "$OUT/Contents/Resources/"
if [ -f "$REFAPP/Contents/MacOS/mlx.metallib" ]; then
  cp "$REFAPP/Contents/MacOS/mlx.metallib" "$OUT/Contents/MacOS/mlx.metallib"
elif [ -f "$V/mlx.metallib" ]; then
  cp "$V/mlx.metallib" "$OUT/Contents/MacOS/mlx.metallib"
else
  echo "NOTE: mlx.metallib not found; HushScribe's own LLM summary models will not work (transcription is unaffected)."
fi

# Sign with the local certificate "Local Meeting AI Signing" (self-made, kept in its
# own keychain). A stable signature lets macOS keep Microphone and Screen Recording
# permission across rebuilds. Falls back to an ad-hoc signature if it is missing,
# in which case Screen Recording must be reset and granted again after the build.
KC="$HOME/Library/Keychains/local-meeting-ai-signing.keychain-db"
IDENTITY="-"
if [ -f "$KC" ] && [ -f "$V/.signing-keychain-pass" ]; then
  security unlock-keychain -p "$(cat "$V/.signing-keychain-pass")" "$KC" && IDENTITY="Local Meeting AI Signing"
fi
[ -f "$OUT/Contents/MacOS/mlx.metallib" ] && codesign --force --sign "$IDENTITY" "$OUT/Contents/MacOS/mlx.metallib"
codesign --force --options runtime --entitlements "$SRC/HushScribe/Sources/HushScribe/HushScribe.entitlements" --sign "$IDENTITY" "$OUT"
[ "$IDENTITY" = "-" ] && echo "NOTE: ad-hoc signed; Screen Recording must be reset and granted again."
codesign --verify --strict "$OUT" && echo "Built: $OUT"

if [ "${1:-}" = "--install" ]; then
  if pgrep -x HushScribe >/dev/null; then echo "Quit HushScribe first." >&2; exit 1; fi
  [ -f "$V/mlx.metallib" ] || cp "$OUT/Contents/MacOS/mlx.metallib" "$V/mlx.metallib" 2>/dev/null || true
  rm -rf /Applications/HushScribe.app
  ditto "$OUT" /Applications/HushScribe.app
  # Leave exactly one copy of the app on disk: a second bundle with the same
  # identifier can make macOS attach Screen Recording permission to the wrong one.
  rm -rf "$V/dist"
  echo "Installed."
fi
