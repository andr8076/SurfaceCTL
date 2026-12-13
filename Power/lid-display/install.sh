#!/usr/bin/env bash
# Install only the shared Lid Display module and its global user-session unit.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_DIR=/usr/lib/surfacectl/power/lid-display
UNIT=/usr/lib/systemd/user/surfacectl-lid-display.service
WANT=/etc/systemd/user/graphical-session.target.wants/surfacectl-lid-display.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-lid-display.service
MARKER=.surfacectl-lid-display-managed

usage() {
    echo "Usage: $0 --check | --install"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in cmake ninja c++ pkg-config loginctl install; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    pkg-config --exists Qt6Core Qt6DBus wayland-client || refuse "Qt6 DBus or Wayland development files are missing"
}

[[ $# -ge 1 ]] || { usage; exit 2; }
case "$1" in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "Lid Display build dependencies are present."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        if [[ -e $CODE_DIR || -L $CODE_DIR ]]; then
            [[ -d $CODE_DIR && ! -L $CODE_DIR && -f $CODE_DIR/$MARKER && ! -L $CODE_DIR/$MARKER ]] || refuse "code path exists without this module's marker"
            [[ $(<"$CODE_DIR/$MARKER") == "SurfaceCTL lid-display v1" ]] || refuse "unexpected ownership marker"
        else
            [[ ! -e $UNIT && ! -L $UNIT ]] || refuse "unit path already exists"
            [[ ! -e $WANT && ! -L $WANT ]] || refuse "global enablement path already exists"
        fi
        if [[ -L $WANT ]]; then
            [[ $(readlink -- "$WANT") == "$LINK_TARGET" ]] || refuse "global enablement link points elsewhere"
        elif [[ -e $WANT ]]; then
            refuse "global enablement path is not a symlink"
        fi
        build_dir=$(mktemp -d)
        trap 'rm -rf -- "$build_dir"' EXIT
        cmake -S "$SCRIPT_DIR" -B "$build_dir/build" -G Ninja -DCMAKE_BUILD_TYPE=Release
        cmake --build "$build_dir/build" --parallel 2
        install -Dm755 "$build_dir/build/surface-lid-display" "$CODE_DIR/surface-lid-display"
        printf '%s\n' "SurfaceCTL lid-display v1" > "$CODE_DIR/$MARKER"
        chmod 0644 "$CODE_DIR/$MARKER"
        install -Dm644 "$SCRIPT_DIR/surfacectl-lid-display.service" "$UNIT"
        mkdir -p -- "$(dirname -- "$WANT")"
        if [[ ! -L $WANT ]]; then
            ln -s "$LINK_TARGET" "$WANT"
        fi
        echo "Lid Display installed and globally enabled for graphical sessions."
        echo "No active user service was restarted; new or reloaded sessions will use the shared unit."
        ;;
    *)
        usage
        exit 2
        ;;
esac
