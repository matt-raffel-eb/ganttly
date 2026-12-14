#!/usr/bin/env bash
# macOS: builds a release app and installs it in /Applications, replacing any older copy.
#   scripts/install.sh
source "$(dirname "$0")/_common.sh"

if [[ "$(host_platform)" != macos ]]; then
  echo "install.sh is for macOS. On other platforms use scripts/build.sh." >&2
  exit 1
fi

"$ROOT/scripts/build.sh" macos

built="$APP/build/macos/Build/Products/Release/Ganttly.app"
dest="/Applications/Ganttly.app"

# Quit a running copy so it can be replaced.
if pgrep -xq Ganttly; then
  echo "Quitting the running Ganttly..."
  osascript -e 'quit app "Ganttly"' || true
  for _ in {1..20}; do pgrep -xq Ganttly || break; sleep 0.5; done
  if pgrep -xq Ganttly; then
    echo "Ganttly is still running. Quit it, then run this again." >&2
    exit 1
  fi
fi

rm -rf "$dest"
ditto "$built" "$dest"

# Make Finder and the Dock pick up a changed icon.
touch "$dest"
killall Dock 2>/dev/null || true

echo
echo "Installed: $dest"
echo "Open it with: open \"$dest\""
