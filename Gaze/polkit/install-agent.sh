#!/usr/bin/env bash
# Install the shared Gaze polkit face-feedback override for all desktop users.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
DROPIN_REL=etc/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf
MARKER_REL=etc/systemd/user/plasma-polkit-agent.service.d/.surfacectl-face-feedback-managed
AGENT=/usr/local/libexec/surfacectl-polkit-kde-agent-6.8.4
MARKER="SurfaceCTL Gaze polkit v1"

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in pacman systemctl; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    [[ -x $AGENT ]] || refuse "missing version-matched polkit agent: $AGENT"
    [[ -r $SCRIPT_DIR/60-surfacectl-face-feedback.conf ]] || refuse "missing drop-in source"
}

verify_existing_install() {
    local root=$1
    local dropin=$root/$DROPIN_REL
    local marker=$root/$MARKER_REL
    if [[ ! -e $dropin && ! -L $dropin && ! -e $marker && ! -L $marker ]]; then
        return 1
    fi
    [[ -f $dropin && ! -L $dropin ]] || refuse "Gaze polkit drop-in is missing or not a regular file"
    [[ -f $marker && ! -L $marker ]] || refuse "Gaze polkit ownership marker is missing"
    [[ $(<"$marker") == "$MARKER" ]] || refuse "unexpected Gaze polkit ownership marker"
    grep -q '^ExecStart=/usr/bin/bash -c' "$dropin" || refuse "Gaze polkit drop-in is not the expected wrapper"
    return 0
}

install_into_root() {
    local root=$1
    local dropin=$root/$DROPIN_REL
    local marker=$root/$MARKER_REL
    local already_installed=0
    if verify_existing_install "$root"; then
        already_installed=1
    fi
    if (( ! already_installed )); then
        [[ ! -e $dropin && ! -L $dropin ]] || refuse "target path already exists: $dropin"
        [[ ! -e $marker && ! -L $marker ]] || refuse "target marker already exists: $marker"
    fi
    install -Dm644 "$SCRIPT_DIR/60-surfacectl-face-feedback.conf" "$dropin"
    printf '%s\n' "$MARKER" > "$marker"
    chmod 0644 "$marker"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "Gaze polkit agent and drop-in source are present."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        check_dependencies
        install_into_root "$root"
        echo "Gaze polkit override staged under $root."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        install_into_root /
        if [[ -n ${SUDO_USER:-} ]]; then
            home=$(getent passwd "$SUDO_USER" | cut -d: -f6)
            if [[ -e $home/.config/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf ]]; then
                echo "Warning: $home still has a private Gaze polkit drop-in; archive it." >&2
            fi
        fi
        echo "Gaze polkit face feedback installed for all desktop users."
        echo "Run 'systemctl --user daemon-reload && systemctl --user restart plasma-polkit-agent.service' in an open session."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "Gaze polkit override is not installed by this module." >&2; exit 1; }
        rm -f -- "/$DROPIN_REL" "/$MARKER_REL"
        rmdir -- "/${DROPIN_REL%/*}" 2>/dev/null || true
        echo "Gaze polkit override removed. The vendor agent will be used after the next login."
        ;;
    *)
        usage
        exit 2
        ;;
esac
