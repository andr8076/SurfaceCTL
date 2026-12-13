#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo "Run without sudo"; exit 1; }
state="${XDG_STATE_HOME:-$HOME/.local/state}/surfacectl-power"
if [[ "${1:-}" == --check ]]; then
    echo "Would disable SurfaceCTL, remove user launcher/service and restore captured KDE idle actions."
    exit 0
fi
[[ $# -eq 0 ]] || exit 2
if systemctl --user is-active --quiet surfacectl-extra-maintenance.service; then
    echo "Additional maintenance is active; try again once it completes."; exit 1
fi
systemctl --user disable --now surfacectl-power.service
rm -f -- "$HOME/.config/systemd/user/surfacectl-extra-maintenance.service"
rm -f -- "$HOME/.config/systemd/user/surfacectl-power.service" "$HOME/.local/share/applications/surfacectl-power.desktop"
systemctl --user daemon-reload
if [[ -f "$state/kde-original.tsv" ]]; then
    while IFS=$'\t' read -r profile value; do
        case "$profile" in AC|Battery|LowBattery) ;; *) continue;; esac
        current="$(kreadconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction --default __unset__)"
        [[ "$current" == 0 ]] || continue
        if [[ "$value" == __unset__ ]]; then
            kwriteconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction --delete
        elif [[ "$value" =~ ^[0-9]+$ ]]; then
            kwriteconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction "$value"
        fi
    done < "$state/kde-original.tsv"
    qdbus6 org.kde.Solid.PowerManagement /org/kde/Solid/PowerManagement org.kde.Solid.PowerManagement.reparseConfiguration || true
else
    echo "No captured KDE baseline; restore idle sleep manually in System Settings."
fi
echo "User integration removed. Source and settings retained."
echo "Run sudo ./uninstall-admin.sh to remove system integration."
