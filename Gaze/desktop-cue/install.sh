#!/usr/bin/env bash
# Install only the shared SurfaceCTL Gaze desktop cue.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/gaze
BINARY_REL=$CODE_REL/gaze-desktop-cue
UNIT_REL=usr/lib/systemd/user/surfacectl-gaze-cue.service
WANT_REL=etc/systemd/user/graphical-session.target.wants/surfacectl-gaze-cue.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-gaze-cue.service
MARKER=.surfacectl-gaze-cue-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in cmake ninja c++ systemctl loginctl install; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    build_dir=$(mktemp -d)
    if ! cmake -S "$SCRIPT_DIR" -B "$build_dir" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null; then
        rm -rf -- "$build_dir"
        refuse "Qt6, LayerShellQt or the C++ toolchain is incomplete"
    fi
    rm -rf -- "$build_dir"
}

build_binary() {
    local build_dir
    build_dir=$(mktemp -d)
    if ! cmake -S "$SCRIPT_DIR" -B "$build_dir/build" -G Ninja -DCMAKE_BUILD_TYPE=Release; then
        rm -rf -- "$build_dir"
        return 1
    fi
    if ! cmake --build "$build_dir/build" --parallel 2; then
        rm -rf -- "$build_dir"
        return 1
    fi
    install -m0755 "$build_dir/build/gaze-desktop-cue" "$1"
    rm -rf -- "$build_dir"
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    if [[ ! -e $code && ! -L $code ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL Gaze cue v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed module files were changed"
    return 0
}

install_into_root() {
    local root=$1
    local code=$root/$CODE_REL
    local unit=$root/$UNIT_REL
    local want=$root/$WANT_REL
    local already_installed=0

    if verify_existing_install "$root"; then
        already_installed=1
    fi
    if (( ! already_installed )); then
        for path in "$code" "$unit" "$want"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    install -d -m0755 -- "$code"
    build_binary "$code/gaze-desktop-cue"
    install -Dm644 "$SCRIPT_DIR/surfacectl-gaze-cue.service" "$unit"

    mkdir -p -- "$(dirname -- "$want")"
    ln -sfn "$LINK_TARGET" "$want"

    printf '%s\n' "SurfaceCTL Gaze cue v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$BINARY_REL" "$UNIT_REL" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "Gaze desktop-cue build dependencies are present."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "Gaze desktop cue staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        install_into_root /
        systemctl daemon-reload
        if [[ -n ${SUDO_USER:-} ]]; then
            home=$(getent passwd "$SUDO_USER" | cut -d: -f6)
            if [[ -e $home/.config/systemd/user/surfacectl-gaze-cue.service || \
                  -e $home/.config/autostart/surfacectl-gaze-cue.desktop ]]; then
                echo "Warning: the old per-user Gaze cue unit/autostart shadows or duplicates the global unit." >&2
            fi
        fi
        echo "Gaze desktop cue installed for graphical user sessions."
        echo "The external Gaze authentication daemon is unchanged."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "Gaze cue is not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing the shared Gaze cue." >&2; exit 1; }
        rm -f -- "/$WANT_REL" "/$UNIT_REL" "/$BINARY_REL" "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        systemctl daemon-reload
        echo "Gaze desktop cue removed. Gaze authentication and enrollment data were untouched."
        ;;
    *)
        usage
        exit 2
        ;;
esac
