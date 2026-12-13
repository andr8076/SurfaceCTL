#!/usr/bin/env bash
# Remove only the machine-wide Surface RTC sync module.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_DIR=/usr/lib/surfacectl/rtc-sync
MARKER=.surfacectl-rtc-sync-managed
UNIT_DIR=/usr/lib/systemd/system
SYSTEM_DIR=/etc/systemd/system
CLOCK_UNITS=(systemd-suspend.service systemd-suspend-then-hibernate.service systemd-hybrid-sleep.service systemd-hibernate.service)

[[ $# == 1 && $1 == --uninstall && $EUID == 0 ]] || {
    echo "Usage: sudo $0 --uninstall" >&2
    exit 2
}
[[ -d $CODE_DIR && ! -L $CODE_DIR && -f $CODE_DIR/$MARKER && ! -L $CODE_DIR/$MARKER ]] || {
    echo "RTC sync is not installed by this module." >&2
    exit 1
}
[[ $(<"$CODE_DIR/$MARKER") == "SurfaceCTL RTC sync v1" ]] || {
    echo "Refusing removal: unexpected ownership marker." >&2
    exit 1
}
systemctl is-active --quiet surface-rtc-sync.service && {
    echo "RTC correction is active; wait for it to finish before removal." >&2
    exit 1
}
cmp -s "$SCRIPT_DIR/surface-rtc-sync.py" "$CODE_DIR/surface-rtc-sync.py" || {
    echo "Refusing removal: installed RTC helper was modified." >&2
    exit 1
}
cmp -s "$SCRIPT_DIR/system/surface-rtc-sync.service" "$UNIT_DIR/surface-rtc-sync.service" || {
    echo "Refusing removal: installed service unit was modified." >&2
    exit 1
}
cmp -s "$SCRIPT_DIR/system/surface-rtc-sync.path" "$UNIT_DIR/surface-rtc-sync.path" || {
    echo "Refusing removal: installed path unit was modified." >&2
    exit 1
}
for unit in "${CLOCK_UNITS[@]}"; do
    cmp -s "$SCRIPT_DIR/system/90-surface-clock-resume.conf" "$SYSTEM_DIR/$unit.d/90-surface-clock-resume.conf" || {
        echo "Refusing removal: clock-resume drop-in was modified for $unit." >&2
        exit 1
    }
done
systemctl disable --now surface-rtc-sync.path
rm -f -- "$UNIT_DIR/surface-rtc-sync.service" "$UNIT_DIR/surface-rtc-sync.path"
for unit in "${CLOCK_UNITS[@]}"; do
    rm -f -- "$SYSTEM_DIR/$unit.d/90-surface-clock-resume.conf"
    rmdir -- "$SYSTEM_DIR/$unit.d" 2>/dev/null || true
done
rm -f -- "$CODE_DIR/surface-rtc-sync.py" "$CODE_DIR/$MARKER"
rmdir -- "$CODE_DIR" 2>/dev/null || true
systemctl daemon-reload
echo "RTC-sync module removed."
