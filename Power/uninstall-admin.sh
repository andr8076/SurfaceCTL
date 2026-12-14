#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }
if systemctl is-active --quiet surfacectl-maintenance.service; then
    echo "Maintenance is active; refusing to remove its service."; exit 1
fi
rm -f -- /etc/systemd/sleep.conf.d/90-surfacectl-power.conf \
    /etc/systemd/system/surfacectl-maintenance.service \
    /etc/systemd/system/surfacectl-maintenance.service.d/80-surface-background-priority.conf \
    /etc/polkit-1/rules.d/49-surfacectl-maintenance.rules \
    /usr/local/libexec/surfacectl-maintenance.py \
    /usr/local/libexec/surfacectl-sleep-config \
    /usr/share/polkit-1/actions/org.surfacectl.power.sleep-config.policy
systemctl daemon-reload
echo "Administrator integration removed. Maintenance history retained."
echo "No GPU, kernel, Secure Boot or swap configuration changed."
