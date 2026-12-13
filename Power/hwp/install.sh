#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Administrator authorization required"; exit 1; }
owner="${1:-}"
[[ $# -eq 1 && "$owner" =~ ^[a-z_][a-z0-9_-]*$ && "$owner" != root ]] || { echo "Specify the local account name"; exit 2; }
id "$owner" >/dev/null
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
test -e /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost
install -Dm755 surfacectl-hwp-profile.py /usr/local/libexec/surfacectl-hwp-profile.py
install -Dm644 surfacectl-hwp-profile.service /etc/systemd/system/surfacectl-hwp-profile.service
tmp="$(mktemp)"
trap 'rm -f -- "$tmp"' EXIT
sed "s/@SURFACECTL_OWNER@/$owner/g" 49-surfacectl-hwp-profile.rules > "$tmp"
install -Dm644 "$tmp" /etc/polkit-1/rules.d/49-surfacectl-hwp-profile.rules
systemctl daemon-reload
systemctl enable --now surfacectl-hwp-profile.service
echo "HWP integration installed; current value:"
cat /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost
