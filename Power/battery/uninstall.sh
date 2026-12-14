#!/bin/bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Administrator authorization required'; exit 1; }
# Restore before removing the interface. Do not remove recovery support if restoration fails.
if [[ -x /usr/local/libexec/surfacectl-battery.py ]]; then
    systemctl start surfacectl-battery@release.service
fi
systemctl disable --now surfacectl-battery-session-cleanup.timer
systemctl disable --now surfacectl-battery-shutdown.service
systemctl disable surfacectl-battery-sleep.service
rm -f -- /etc/systemd/system/surfacectl-battery@.service \
    /etc/systemd/system/surfacectl-battery-sleep.service \
    /etc/systemd/system/surfacectl-battery-shutdown.service \
    /etc/systemd/system/surfacectl-battery-session-cleanup.service \
    /etc/systemd/system/surfacectl-battery-session-cleanup.timer \
    /etc/polkit-1/rules.d/49-surfacectl-battery.rules \
    /etc/systemd/user/surfacectl-power.service.d/90-battery.conf \
    /usr/local/libexec/surfacectl-battery.py
systemctl daemon-reload
echo 'Battery helper removed; original preference restored if managed.'
