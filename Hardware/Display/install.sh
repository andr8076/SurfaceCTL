#!/usr/bin/env bash
# Install only the shared display-recovery module and its global user-session unit.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_DIR=/usr/lib/surfacectl/display-recovery
UNIT=/usr/lib/systemd/user/surfacectl-display-recovery.service
WANT=/etc/systemd/user/graphical-session.target.wants/surfacectl-display-recovery.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-display-recovery.service
MARKER=.surfacectl-display-recovery-managed

usage() {
    echo "Usage: $0 --check | --install"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in python3 wayland-scanner cc pkg-config loginctl install; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    [[ -r /usr/share/plasma-wayland-protocols/kde-output-device-v2.xml ]] || refuse "Plasma Wayland protocols are not installed"
    [[ -r /usr/share/plasma-wayland-protocols/kde-output-management-v2.xml ]] || refuse "Plasma Wayland protocols are not installed"
    pkg-config --exists wayland-client || refuse "wayland-client development files are missing"
}

[[ $# -ge 1 ]] || { usage; exit 2; }
case "$1" in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "Display-recovery build dependencies are present."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        if [[ -e $CODE_DIR || -L $CODE_DIR ]]; then
            [[ -d $CODE_DIR && ! -L $CODE_DIR && -f $CODE_DIR/$MARKER && ! -L $CODE_DIR/$MARKER ]] || refuse "code path exists without this module's marker"
            [[ $(<"$CODE_DIR/$MARKER") == "SurfaceCTL display-recovery v1" ]] || refuse "unexpected ownership marker"
        else
            [[ ! -e $UNIT && ! -L $UNIT ]] || refuse "unit path already exists"
            [[ ! -e $WANT && ! -L $WANT ]] || refuse "global enablement path already exists"
        fi
        if [[ -L $WANT ]]; then
            [[ $(readlink -- "$WANT") == "$LINK_TARGET" ]] || refuse "global enablement link points elsewhere"
        elif [[ -e $WANT ]]; then
            refuse "global enablement path is not a symlink"
        fi
        if [[ -e $UNIT || -L $UNIT ]]; then
            [[ -f $UNIT && ! -L $UNIT && -f $CODE_DIR/$MARKER ]] || refuse "unit path exists without this module's installation"
        fi
        build_dir=$(mktemp -d)
        trap 'rm -rf -- "$build_dir"' EXIT
        "$SCRIPT_DIR/build.sh" "$build_dir"
        install -Dm644 "$SCRIPT_DIR/watch.py" "$CODE_DIR/watch.py"
        install -Dm755 "$build_dir/recovery" "$CODE_DIR/recovery"
        printf '%s\n' "SurfaceCTL display-recovery v1" > "$CODE_DIR/$MARKER"
        chmod 0644 "$CODE_DIR/$MARKER"
        install -Dm644 "$SCRIPT_DIR/surfacectl-display-recovery.service" "$UNIT"
        mkdir -p -- "$(dirname -- "$WANT")"
        if [[ ! -L $WANT ]]; then
            ln -s "$LINK_TARGET" "$WANT"
        fi
        echo "Display recovery installed and globally enabled for graphical sessions."
        echo "No active user service was restarted; new or reloaded sessions will use the shared unit."
        ;;
    *)
        usage
        exit 2
        ;;
esac
