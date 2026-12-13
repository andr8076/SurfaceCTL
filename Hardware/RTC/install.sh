#!/usr/bin/env bash
# Install only the machine-wide Surface RTC sync module.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_DIR=/usr/lib/surfacectl/rtc-sync
MARKER=.surfacectl-rtc-sync-managed
UNIT_DIR=/usr/lib/systemd/system
SYSTEM_DIR=/etc/systemd/system
CLOCK_UNITS=(systemd-suspend.service systemd-suspend-then-hibernate.service systemd-hybrid-sleep.service systemd-hibernate.service)

usage() {
    echo "Usage: $0 --check | --install"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in python3 busctl timedatectl hwclock systemctl install; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    [[ -d /sys/class/rtc/rtc0 ]] || refuse "RTC device is unavailable"
}

[[ $# -ge 1 ]] || { usage; exit 2; }
case "$1" in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "RTC-sync dependencies are present."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        if [[ -e $CODE_DIR || -L $CODE_DIR ]]; then
            [[ -d $CODE_DIR && ! -L $CODE_DIR && -f $CODE_DIR/$MARKER && ! -L $CODE_DIR/$MARKER ]] || refuse "code path exists without this module's marker"
            [[ $(<"$CODE_DIR/$MARKER") == "SurfaceCTL RTC sync v1" ]] || refuse "unexpected ownership marker"
        else
            [[ ! -e $UNIT_DIR/surface-rtc-sync.service && ! -L $UNIT_DIR/surface-rtc-sync.service ]] || refuse "RTC service path already exists"
            [[ ! -e $UNIT_DIR/surface-rtc-sync.path && ! -L $UNIT_DIR/surface-rtc-sync.path ]] || refuse "RTC path-unit path already exists"
            for unit in "${CLOCK_UNITS[@]}"; do
                dropin=$SYSTEM_DIR/$unit.d/90-surface-clock-resume.conf
                [[ ! -e $dropin && ! -L $dropin ]] || refuse "clock-resume drop-in already exists: $dropin"
            done
        fi

        install -Dm644 "$SCRIPT_DIR/surface-rtc-sync.py" "$CODE_DIR/surface-rtc-sync.py"
        printf '%s\n' "SurfaceCTL RTC sync v1" > "$CODE_DIR/$MARKER"
        chmod 0644 "$CODE_DIR/$MARKER"
        install -Dm644 "$SCRIPT_DIR/system/surface-rtc-sync.service" "$UNIT_DIR/surface-rtc-sync.service"
        install -Dm644 "$SCRIPT_DIR/system/surface-rtc-sync.path" "$UNIT_DIR/surface-rtc-sync.path"
        for unit in "${CLOCK_UNITS[@]}"; do
            install -Dm644 "$SCRIPT_DIR/system/90-surface-clock-resume.conf" "$SYSTEM_DIR/$unit.d/90-surface-clock-resume.conf"
        done
        systemctl daemon-reload
        systemctl enable --now surface-rtc-sync.path
        echo "RTC sync installed as a machine-wide service."
        ;;
    *)
        usage
        exit 2
        ;;
esac
