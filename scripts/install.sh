#!/bin/sh
# Set up the local data folder, default config and the `lma` command.
# Safe to re-run. Installs no software, needs no sudo, deletes nothing,
# and does not overwrite an existing config.
set -eu
umask 077
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${LMA_DATA_DIR:-$HOME/LocalMeetingAI}"

echo "Code:  $HERE"
echo "Data:  $DATA"

case "$DATA/" in
  *"/Library/Mobile Documents/"*|*"/Library/CloudStorage/"*|*Dropbox*|*OneDrive*|*"Google Drive"*)
    echo "ERROR: $DATA is inside a cloud-synchronised folder. Choose another location." >&2; exit 1;;
esac

for d in "" transcripts voice-memos notes originals state state/work logs config; do
  mkdir -p "$DATA/$d"; chmod 700 "$DATA/$d"
done

# Keep the data folder out of Time Machine backups and the Spotlight index.
/usr/bin/tmutil addexclusion "$DATA" 2>/dev/null && echo "Excluded from Time Machine." || echo "NOTE: could not set Time Machine exclusion."
[ -e "$DATA/.metadata_never_index" ] || : > "$DATA/.metadata_never_index"

if [ ! -e "$DATA/config/config.json" ]; then
  cp "$HERE/config/config.example.json" "$DATA/config/config.json"
  chmod 600 "$DATA/config/config.json"
  echo "Wrote default config: $DATA/config/config.json"
else
  echo "Kept existing config: $DATA/config/config.json"
fi
for t in "$HERE"/templates/*.md; do
  [ -e "$DATA/config/$(basename "$t")" ] || cp "$t" "$DATA/config/"
done

# Put `lma` on the PATH without sudo.
mkdir -p "$HOME/.local/bin"
ln -sf "$HERE/bin/lma" "$HOME/.local/bin/lma"
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) echo "NOTE: add this line to ~/.zshrc, then open a new terminal:"
     echo '      export PATH="$HOME/.local/bin:$PATH"';;
esac

# Point HushScribe at the data folder, but only for settings it has not stored yet.
if [ -d /Applications/HushScribe.app ]; then
  D=com.drcursor.hushscribe
  /usr/bin/defaults read $D vaultMeetingsPath >/dev/null 2>&1 || /usr/bin/defaults write $D vaultMeetingsPath -string "$DATA/transcripts"
  /usr/bin/defaults read $D vaultVoicePath    >/dev/null 2>&1 || /usr/bin/defaults write $D vaultVoicePath    -string "$DATA/voice-memos"
  /usr/bin/defaults read $D transcriptionModel >/dev/null 2>&1 || /usr/bin/defaults write $D transcriptionModel -string parakeet
  /usr/bin/defaults read $D autoMeetingDetect >/dev/null 2>&1 || /usr/bin/defaults write $D autoMeetingDetect -bool false
  echo "HushScribe transcript folder: $(/usr/bin/defaults read $D vaultMeetingsPath)"
else
  echo "NOTE: HushScribe is not installed in /Applications (see README)."
fi

command -v ollama >/dev/null 2>&1 || echo "NOTE: Ollama is not installed (see README)."
echo
echo "Done. Next:  lma models   then   lma verify"
