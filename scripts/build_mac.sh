#!/usr/bin/env bash
# Build "Expedition.app" into dist/.  Pass --install to also copy it to /Applications.
set -euo pipefail
cd "$(dirname "$0")/.."                 # the repo root

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt pyinstaller

[ -f assets/icon.icns ] || .venv/bin/python scripts/make_icon.py

.venv/bin/pyinstaller --noconfirm --clean --log-level WARN \
    --windowed \
    --name "Expedition" \
    --icon "$PWD/assets/icon.icns" \
    --osx-bundle-identifier com.vitalbio.expedition \
    --add-data "$PWD/assets/icon.png:assets" \
    --add-data "$PWD/CHANGELOG.md:." \
    --paths src \
    --specpath build \
    src/expedition.py

# Stamp the version from src/app_info.py into the app (shown in Finder -> Get Info),
# then re-sign, since editing Info.plist invalidates the signature.
VERSION="$(sed -n 's/^APP_VERSION *= *"\([^"]*\)".*/\1/p' src/app_info.py)"
PLIST="dist/Expedition.app/Contents/Info.plist"
for key in CFBundleShortVersionString CFBundleVersion; do
    /usr/libexec/PlistBuddy -c "Set :$key $VERSION" "$PLIST" 2>/dev/null ||
        /usr/libexec/PlistBuddy -c "Add :$key string $VERSION" "$PLIST"
done
codesign --force --deep --sign - "dist/Expedition.app" 2>/dev/null || true

echo "✓ Built dist/Expedition.app (version $VERSION)"

if [ "${1:-}" = "--install" ]; then
    DEST="/Applications"
    [ -w "$DEST" ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
    pkill -f "Expedition.app/Contents/MacOS" 2>/dev/null || true
    rm -rf "$DEST/Expedition.app"
    cp -R "dist/Expedition.app" "$DEST/"
    xattr -dr com.apple.quarantine "$DEST/Expedition.app" 2>/dev/null || true
    echo "✓ Installed to $DEST — open it from Launchpad or Spotlight"
fi
