#!/usr/bin/env bash
set -euo pipefail

here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
link="$HOME/.local/bin/gw2-launcher"
entry="$data/applications/gw2-launcher.desktop"
icon="$data/icons/hicolor/512x512/apps/gw2-launcher.png"
desktop="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
shortcut="$desktop/gw2-launcher.desktop"

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$link" "$entry" "$icon" "$shortcut"
    rm -f "$desktop"/gw2-launcher-account-*.desktop "$desktop"/gw2-launcher-group-*.desktop
    echo "removed. settings (~/.config/gw2-launcher) and account prefixes were not touched"
    exit 0
fi

if ! /usr/bin/python3 -c 'import PyQt6.QtWidgets' 2>/dev/null; then
    echo "PyQt6 is missing, install it first:"
    echo "  Debian/Ubuntu:  sudo apt install python3-pyqt6"
    echo "  Arch:           sudo pacman -S python-pyqt6"
    exit 1
fi

chmod +x "$here/gw2-launcher"
mkdir -p "$(dirname "$link")" "$(dirname "$entry")" "$(dirname "$icon")"
cp "$here/gw2_launcher/assets/icon.png" "$icon"
ln -sfn "$here/gw2-launcher" "$link"

cat > "$entry" <<ENTRY
[Desktop Entry]
Type=Application
Name=Linux GW2 Launcher by tenga
Comment=Start several Guild Wars 2 accounts
Exec="$here/gw2-launcher"
Icon=gw2-launcher
Categories=Game;
Terminal=false
ENTRY

if [ -d "$desktop" ]; then
    install -m 755 "$entry" "$shortcut"
    gio set "$shortcut" metadata::trusted true 2>/dev/null || true
fi

echo "installed: 'Linux GW2 Launcher by tenga' on the desktop and in the menu, 'gw2-launcher' in the terminal"
