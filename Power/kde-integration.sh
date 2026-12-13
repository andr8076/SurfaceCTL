#!/usr/bin/env bash
set -euo pipefail
mode="${1:-status}"
for profile in AC Battery LowBattery; do
    case "$mode" in
      enable)
        kwriteconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction 0
        ;;
      restore)
        # Original settings had no explicit AutoSuspendAction in any profile.
        kwriteconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction --delete
        ;;
      status) ;;
      *) echo "Use enable, restore, or status" >&2; exit 2 ;;
    esac
    printf '%s: ' "$profile"
    kreadconfig6 --file powerdevilrc --group "$profile" --group SuspendAndShutdown --key AutoSuspendAction --default unset
done
if [ "$mode" != status ]; then
    qdbus6 org.kde.Solid.PowerManagement /org/kde/Solid/PowerManagement org.kde.Solid.PowerManagement.reparseConfiguration
fi
