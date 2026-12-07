#!/bin/bash
# Installs or updates Expedition on this Mac. Run in Terminal:
#   curl -fsSL https://raw.githubusercontent.com/shivthakar-vital/swqa-timeoff-tracker/main/install.sh | bash
set -euo pipefail

URL="${EXPEDITION_ZIP_URL:-https://github.com/shivthakar-vital/swqa-timeoff-tracker/releases/latest/download/Expedition-mac.zip}"
DEST="${EXPEDITION_INSTALL_DIR:-/Applications}"
APP="Expedition.app"

if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" != "1" ]; then
    echo "Sorry, Expedition needs a Mac with Apple Silicon (M1 or newer)."
    exit 1
fi
if [ ! -w "$DEST" ]; then                 # not an admin: install just for this user
    DEST="$HOME/Applications"
    mkdir -p "$DEST"
fi

echo "Downloading Expedition…"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fL --progress-bar "$URL" -o "$TMP/app.zip"
ditto -x -k "$TMP/app.zip" "$TMP/unzipped"
[ -d "$TMP/unzipped/$APP" ] || { echo "The download didn't contain $APP."; exit 1; }

pkill -f "$APP/Contents/MacOS" 2>/dev/null || true     # close it if it's running (update)
rm -rf "${DEST:?}/$APP"
mv "$TMP/unzipped/$APP" "$DEST/"
xattr -dr com.apple.quarantine "$DEST/$APP" 2>/dev/null || true

echo "✓ Installed Expedition in $DEST. Opening it now…"
open "$DEST/$APP"
