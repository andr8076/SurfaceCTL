#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Administrator authorization required"; exit 1; }
rm -f -- /etc/polkit-1/rules.d/49-surfacectl-hwp-profile.rules
systemctl disable --now surfacectl-hwp-profile.service
rm -f -- /etc/systemd/system/surfacectl-hwp-profile.service /usr/local/libexec/surfacectl-hwp-profile.py
systemctl daemon-reload
if [[ -e /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost ]]; then
    printf '0\n' > /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost
fi
echo "HWP integration removed and dynamic boost disabled."
