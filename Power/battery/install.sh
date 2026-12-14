#!/bin/bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Administrator authorization required'; exit 1; }
[[ $(cat /sys/class/dmi/id/product_sku) == Surface_Book_3_1899 && $(cat /sys/bus/serial/devices/serial0-0/sam/firmware_version) == 10.600.139 ]] || { echo 'Unsupported hardware or firmware'; exit 1; }
owner="${1:-}"
[[ $# -eq 1 && "$owner" =~ ^[a-z_][a-z0-9_-]*$ && "$owner" != root ]] || { echo "Usage: sudo $0 username"; exit 2; }
id "$owner" >/dev/null
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
# Installation does not issue controller requests or set a battery preference.
for name in surfacectl-battery@.service surfacectl-battery-sleep.service \
            surfacectl-battery-shutdown.service \
            surfacectl-battery-session-cleanup.service \
            surfacectl-battery-session-cleanup.timer; do
    install -Dm644 "$name" "/etc/systemd/system/$name"
done
install -Dm755 surfacectl-battery.py /usr/local/libexec/surfacectl-battery.py
sed "s/@SURFACECTL_OWNER@/$owner/g" 49-surfacectl-battery.rules > "$tmp/49-surfacectl-battery.rules"
install -Dm644 "$tmp/49-surfacectl-battery.rules" /etc/polkit-1/rules.d/49-surfacectl-battery.rules
install -Dm644 90-battery.conf /etc/systemd/user/surfacectl-power.service.d/90-battery.conf
systemctl daemon-reload
systemctl enable surfacectl-battery-sleep.service
systemctl enable --now surfacectl-battery-shutdown.service
# Release firmware arbitration when seat0 has no active local user left.
systemctl enable --now surfacectl-battery-session-cleanup.timer
echo 'Battery arbitration helper installed. Default policy remains unmanaged.'
echo 'Reload and restart the user SurfaceCTL Power service normally.'
