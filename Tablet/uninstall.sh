#!/usr/bin/env bash
# Remove only the independently installed SurfaceCTL Tablet module.
set -euo pipefail

CODE_REL=usr/lib/surfacectl/tablet
UNIT_REL=usr/lib/systemd/user/surfacectl-tablet.service
WANT_REL=etc/systemd/user/graphical-session.target.wants/surfacectl-tablet.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-tablet.service
MARKER=.surfacectl-tablet-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --stage ABSOLUTE_DIRECTORY | --uninstall"
}

refuse() {
    echo "Refusing removal: $1" >&2
    exit 1
}

remove_from_root() {
    local root=$1
    local code=$root/$CODE_REL
    local unit=$root/$UNIT_REL
    local want=$root/$WANT_REL

    if [[ ! -e $code && ! -L $code && ! -e $unit && ! -L $unit && ! -e $want && ! -L $want ]]; then
        echo "Tablet is not installed under $root."
        return 0
    fi

    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "ownership marker is missing"
    [[ $(<"$code/$MARKER") == "SurfaceCTL Tablet module v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "module manifest is missing"
    [[ -f $unit && ! -L $unit ]] || refuse "unit file is missing or not a regular file"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed module files were changed"

    if [[ -L $want ]]; then
        [[ $(readlink -- "$want") == "$LINK_TARGET" ]] || refuse "global enablement link points elsewhere"
    elif [[ -e $want ]]; then
        refuse "global enablement path is not our symlink"
    fi

    if [[ $root == / ]]; then
        command -v loginctl >/dev/null || refuse "cannot confirm that user sessions are closed"
        sessions=$(loginctl list-sessions --no-legend --no-pager) || refuse "cannot inspect active user sessions"
        [[ -z $sessions ]] || refuse "log out of all sessions before removing the shared session agent"
    fi

    rm -f -- "$want" "$unit" "$code/layout.py" "$code/orientation.py" "$code/$MANIFEST" "$code/$MARKER"
    rmdir -- "$code" 2>/dev/null || true
    echo "Tablet module removed from $root. Per-user preferences and state were retained."
}

case ${1:-} in
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        remove_from_root "$root"
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        remove_from_root /
        ;;
    *)
        usage
        exit 2
        ;;
esac
