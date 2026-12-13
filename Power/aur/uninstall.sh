#!/bin/bash
set -euo pipefail
[[ $EUID -eq 0 ]] || exit 1
if systemctl is-active --quiet surfacectl-aur-maintenance.service; then
    echo 'Wait for maintenance to finish; do not interrupt package transactions.'
    exit 1
fi
rm -f -- /etc/systemd/system/surfacectl-aur-maintenance.service \
    /etc/polkit-1/rules.d/49-surfacectl-aur.rules \
    /usr/local/libexec/surfacectl-aur-maintenance.py /usr/local/libexec/surfacectl-aur-build.py \
    /etc/sysusers.d/surfacectl-aur.conf
systemctl daemon-reload
echo 'AUR helper removed. Non-login account and maintenance logs retained.'
