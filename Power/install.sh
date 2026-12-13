#!/usr/bin/env bash
# Install user-level files from this retained source directory.
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo "Run without sudo"; exit 1; }
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
base="$(pwd -P)"
[[ "$base" =~ ^/[a-zA-Z0-9_./-]+$ ]] || { echo "Use a source directory without spaces or special characters"; exit 1; }
for cmd in python3 systemctl kreadconfig6 kwriteconfig6 qdbus6 kscreen-doctor pkexec; do
    command -v "$cmd" >/dev/null || { echo "Missing dependency: $cmd"; exit 1; }
done
python3 -c 'import PySide6'
python3 -m unittest discover -s tests -q
if [[ "${1:-}" == --check ]]; then
    echo "User installation preflight passed. No changes made."
    exit 0
fi
[[ $# -eq 0 ]] || { echo "Usage: $0 [--check]"; exit 2; }
state="${XDG_STATE_HOME:-$HOME/.local/state}/surfacectl-power"
mkdir -p "$state" "$HOME/.config/systemd/user" "$HOME/.local/share/applications"
if [[ ! -e "$state/kde-original.tsv" ]]; then
    for profile in AC Battery LowBattery; do
        printf '%s\t%s\n' "$profile" "$(kreadconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction --default __unset__)"
    done > "$state/kde-original.tsv"
fi
cat > "$HOME/.config/systemd/user/surfacectl-power.service" <<EOF
[Unit]
Description=SurfaceCTL background policy
After=graphical-session.target
PartOf=graphical-session.target
[Service]
Type=simple
WorkingDirectory=$base
ExecStart=/usr/bin/python3 -u $base/daemon.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
UMask=0077
[Install]
WantedBy=graphical-session.target
EOF
cat > "$HOME/.local/share/applications/surfacectl-power.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=SurfaceCTL
Comment=Surface Book power and performance management
Exec=/usr/bin/python3 $base/main.py
Icon=preferences-system
Terminal=false
Categories=System;Settings;
EOF
python3 -c 'from configuration import load,save; from sleep_setup import generate; generate(save(load()))'
./extra-service.sh
systemctl --user daemon-reload
./kde-integration.sh enable
systemctl --user enable --now surfacectl-power.service
systemctl --user restart surfacectl-power.service
echo "User installation complete. Retain the source directory at $base."
echo "If root helpers are missing, run sudo ./install-admin.sh $(id -un)"
