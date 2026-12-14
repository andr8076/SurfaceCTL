#!/usr/bin/env bash
# Install only the shared SurfaceCTL TouchSwipe KWin effect.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
PLUGIN_REL=usr/lib/qt6/plugins/kwin/effects/plugins/surface_touchswipe.so
MARKER=.surfacectl-touchswipe-managed
BACKUP_DIR=/var/backups/surfacectl

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install [--replace] | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in cmake ninja c++ pkg-config systemctl loginctl install; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    build_dir=$(mktemp -d)
    if ! cmake -S "$SCRIPT_DIR" -B "$build_dir" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSURFACE_TEST=OFF >/dev/null; then
        rm -rf -- "$build_dir"
        refuse "Qt6, KF6CoreAddons or KWin development files are missing"
    fi
    rm -rf -- "$build_dir"
}

build_plugin() {
    local dest=$1
    local build_dir
    build_dir=$(mktemp -d)
    if ! cmake -S "$SCRIPT_DIR" -B "$build_dir/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSURFACE_TEST=OFF; then
        rm -rf -- "$build_dir"
        return 1
    fi
    if ! cmake --build "$build_dir/build" --parallel 2; then
        rm -rf -- "$build_dir"
        return 1
    fi
    install -Dm0755 "$build_dir/build/surface_touchswipe.so" "$dest"
    rm -rf -- "$build_dir"
}

verify_existing_install() {
    local root=$1
    local marker=$root/usr/lib/surfacectl/touchswipe/.surfacectl-touchswipe-managed
    [[ -f $marker ]] || return 1
    [[ $(<"$marker") == "SurfaceCTL TouchSwipe v1" ]] || return 1
    [[ -f $root/usr/lib/surfacectl/touchswipe/plugin.sha256 ]] || return 1
    (cd -- "$root" && sha256sum --status -c usr/lib/surfacectl/touchswipe/plugin.sha256) || return 1
    return 0
}

install_into_root() {
    local root=$1
    local plugin=$root/$PLUGIN_REL
    local state=$root/usr/lib/surfacectl/touchswipe
    local replace=${2:-0}

    if [[ -e $plugin && ! -L $plugin ]] && ! verify_existing_install "$root"; then
        (( replace )) || refuse "an unmanaged TouchSwipe plugin already exists; rerun with --replace to back it up"
        if [[ $root == / ]]; then
            install -d -m0700 -- "$BACKUP_DIR"
            existing_plugin=$BACKUP_DIR/touchswipe-$(date +%Y%m%d-%H%M%S).so
            cp -a -- "$plugin" "$existing_plugin"
            echo "Backed up existing plugin to $existing_plugin"
        fi
    fi

    install -d -m0755 -- "$state"
    build_plugin "$plugin"
    printf '%s\n' "SurfaceCTL TouchSwipe v1" > "$state/$MARKER"
    chmod 0644 "$state/$MARKER"
    (cd -- "$root" && sha256sum "$PLUGIN_REL" > "$state/plugin.sha256")
    chmod 0644 "$state/plugin.sha256"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "TouchSwipe build dependencies are present."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "TouchSwipe staged under $root."
        ;;
    --install)
        [[ $# == 1 || ( $# == 2 && $2 == --replace ) ]] || { usage; exit 2; }
        [[ $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install [--replace]" >&2; exit 2; }
        check_dependencies
        if [[ $# == 2 ]]; then
            install_into_root / 1
        else
            install_into_root / 0
        fi
        echo "TouchSwipe installed globally. Restart KWin or log in again to load it."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "TouchSwipe is not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing the loaded KWin plugin." >&2; exit 1; }
        rm -f -- "/$PLUGIN_REL" \
            /usr/lib/surfacectl/touchswipe/.surfacectl-touchswipe-managed \
            /usr/lib/surfacectl/touchswipe/plugin.sha256
        rmdir -- /usr/lib/surfacectl/touchswipe 2>/dev/null || true
        echo "TouchSwipe plugin removed. KWin effect settings were left untouched."
        ;;
    *)
        usage
        exit 2
        ;;
esac
