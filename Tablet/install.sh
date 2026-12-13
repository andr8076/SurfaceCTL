#!/usr/bin/env bash
# Install only the SurfaceCTL Tablet module; no umbrella installer or live replacement.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/tablet
UNIT_REL=usr/lib/systemd/user/surfacectl-tablet.service
WANT_REL=etc/systemd/user/graphical-session.target.wants/surfacectl-tablet.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-tablet.service
MARKER=.surfacectl-tablet-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_runtime_dependencies() {
    for cmd in python3 kreadconfig6 kwriteconfig6 kscreen-doctor loginctl; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    python3 -c 'import dbus; from gi.repository import GLib, Gio'
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    local unit=$root/$UNIT_REL
    local want=$root/$WANT_REL

    if [[ ! -e $code && ! -L $code && ! -e $unit && ! -L $unit && ! -e $want && ! -L $want ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL Tablet module v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    [[ -f $unit && ! -L $unit ]] || refuse "unit file is missing or not a regular file"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed module files were changed"
    if [[ -L $want ]]; then
        [[ $(readlink -- "$want") == "$LINK_TARGET" ]] || refuse "global enablement link points elsewhere"
    elif [[ -e $want ]]; then
        refuse "global enablement path is not our symlink"
    fi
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
        [[ ! -e $code && ! -L $code ]] || refuse "module code path already exists: $code"
        [[ ! -e $unit && ! -L $unit ]] || refuse "unit path already exists: $unit"
        [[ ! -e $want && ! -L $want ]] || refuse "global enablement path already exists: $want"
    fi

    install -Dm644 "$SCRIPT_DIR/layout.py" "$code/layout.py"
    install -Dm644 "$SCRIPT_DIR/orientation.py" "$code/orientation.py"
    install -Dm644 "$SCRIPT_DIR/surfacectl-tablet.service" "$unit"
    printf '%s\n' "SurfaceCTL Tablet module v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"

    mkdir -p -- "$(dirname -- "$want")"
    if [[ ! -L $want ]]; then
        ln -s "$LINK_TARGET" "$want"
    fi

    (cd -- "$root" && sha256sum "$CODE_REL/layout.py" "$CODE_REL/orientation.py" "$UNIT_REL" > "$CODE_REL/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_runtime_dependencies
        (cd -- "$SCRIPT_DIR" && python3 -B -m unittest discover -s . -q)
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "Tablet staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_runtime_dependencies
        install_into_root /
        echo "Tablet installed for graphical user sessions. No active service was stopped or replaced."
        echo "Existing user-local units still take precedence; new logins without an override will use this module."
        ;;
    *)
        usage
        exit 2
        ;;
esac
