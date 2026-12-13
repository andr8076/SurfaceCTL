#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
base="$(pwd -P)"
[[ "$base" =~ ^/[a-zA-Z0-9_./-]+$ ]] || exit 1
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/surfacectl-extra-maintenance.service" <<EOF
[Unit]
Description=SurfaceCTL Flatpak, AUR and Steam maintenance
[Service]
Type=oneshot
WorkingDirectory=$base
ExecStart=/usr/bin/systemd-inhibit --what=sleep:shutdown --mode=block --who=SurfaceCTL-Power --why=Additional-maintenance /usr/bin/python3 -u $base/extra_maintenance.py
TimeoutStartSec=2h
UMask=0077
NoNewPrivileges=yes
EOF
systemctl --user daemon-reload
