#!/usr/bin/env bash
# Install only the shared SurfaceCTL Power module.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/power
UNIT_DIR_REL=usr/lib/systemd/user
UNIT_REL=$UNIT_DIR_REL/surfacectl-power.service
EXTRA_UNIT_REL=$UNIT_DIR_REL/surfacectl-extra-maintenance.service
WANT_REL=etc/systemd/user/graphical-session.target.wants/surfacectl-power.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-power.service
DESKTOP_REL=usr/share/applications/surfacectl-power.desktop
WRAPPER_REL=usr/bin/surfacectl-power
ONEDRIVE_DROPIN_REL=etc/systemd/user/onedrive.service.d/80-surface-background-priority.conf
MARKER=.surfacectl-power-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in python3 systemctl kreadconfig6 kwriteconfig6 qdbus6 kscreen-doctor pkexec; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    python3 -c 'import PySide6'
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    local unit=$root/$UNIT_REL
    local extra=$root/$EXTRA_UNIT_REL
    local want=$root/$WANT_REL

    if [[ ! -e $code && ! -L $code && ! -e $unit && ! -L $unit \
          && ! -e $extra && ! -L $extra && ! -e $want && ! -L $want ]]; then
        return 1
    fi

    if [[ ! -f $code/$MARKER || -L $code/$MARKER ]]; then
        # /usr/lib/surfacectl/power is a shared parent (Lid Display also lives
        # below it). Allow an existing normal directory, but never an
        # unmanaged file or unit collision.
        [[ ! -L $code && ( ! -e $code || -d $code ) ]] || \
            refuse "module code path is not a normal directory: $code"
        for path in "$unit" "$extra" "$want" "$root/$DESKTOP_REL" "$root/$WRAPPER_REL" \
                    "$root/$ONEDRIVE_DROPIN_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "existing path lacks the SurfaceCTL Power ownership marker: $path"
        done
        return 1
    fi

    [[ $(<"$code/$MARKER") == "SurfaceCTL Power module v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    [[ -f $unit && ! -L $unit ]] || refuse "unit file is missing or not a regular file"
    [[ -f $extra && ! -L $extra ]] || refuse "extra-maintenance unit is missing or not a regular file"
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
    local extra=$root/$EXTRA_UNIT_REL
    local want=$root/$WANT_REL
    local already_installed=0

    if verify_existing_install "$root"; then
        already_installed=1
    fi
    if (( ! already_installed )); then
        [[ ! -L $code && ( ! -e $code || -d $code ) ]] || \
            refuse "module code path is not a normal directory: $code"
        [[ ! -e $unit && ! -L $unit ]] || refuse "unit path already exists: $unit"
        [[ ! -e $extra && ! -L $extra ]] || refuse "extra unit path already exists: $extra"
        [[ ! -e $want && ! -L $want ]] || refuse "global enablement path already exists: $want"
        [[ ! -e $root/$DESKTOP_REL && ! -L $root/$DESKTOP_REL ]] || refuse "desktop launcher already exists: $root/$DESKTOP_REL"
        [[ ! -e $root/$WRAPPER_REL && ! -L $root/$WRAPPER_REL ]] || refuse "CLI wrapper already exists: $root/$WRAPPER_REL"
        [[ ! -e $root/$ONEDRIVE_DROPIN_REL && ! -L $root/$ONEDRIVE_DROPIN_REL ]] || \
            refuse "OneDrive priority drop-in already exists: $root/$ONEDRIVE_DROPIN_REL"
    fi

    install -d -m0755 -- "$code"
    for file in "$SCRIPT_DIR"/*.py; do
        install -Dm644 -- "$file" "$code/${file##*/}"
    done
    install -Dm755 "$SCRIPT_DIR/bin/surfacectl-power" "$root/$WRAPPER_REL"
    install -Dm644 "$SCRIPT_DIR/surfacectl-power.desktop" "$root/$DESKTOP_REL"
    install -Dm644 "$SCRIPT_DIR/surfacectl-power.service" "$unit"
    install -Dm644 "$SCRIPT_DIR/surfacectl-extra-maintenance.service" "$extra"
    install -Dm644 "$SCRIPT_DIR/onedrive-background-priority.conf" "$root/$ONEDRIVE_DROPIN_REL"
    printf '%s\n' "SurfaceCTL Power module v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"

    mkdir -p -- "$(dirname -- "$want")"
    if [[ ! -L $want ]]; then
        ln -s "$LINK_TARGET" "$want"
    fi

    (cd -- "$root" && sha256sum "$CODE_REL"/*.py "$UNIT_REL" "$EXTRA_UNIT_REL" \
        "$DESKTOP_REL" "$WRAPPER_REL" "$ONEDRIVE_DROPIN_REL" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

warn_shadow_units() {
    local owner=${SUDO_USER:-}
    [[ -n $owner ]] || return 0
    local home
    home=$(getent passwd "$owner" | cut -d: -f6) || return 0
    for name in surfacectl-power.service surfacectl-extra-maintenance.service; do
        if [[ -e $home/.config/systemd/user/$name || -L $home/.config/systemd/user/$name ]]; then
            echo "Warning: $home/.config/systemd/user/$name shadows the global unit; remove it after verifying the new install." >&2
        fi
    done
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        [[ -r $SCRIPT_DIR/onedrive-background-priority.conf ]] || \
            refuse "missing OneDrive background-priority drop-in"
        (cd -- "$SCRIPT_DIR" && python3 -B -m unittest discover -s tests -q)
        echo "Power user-interface dependencies and tests passed."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "Power staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        install_into_root /
        warn_shadow_units
        systemctl daemon-reload
        echo "Power installed for graphical user sessions."
        echo "Run 'systemctl --user daemon-reload' as each logged-in user, then restart surfacectl-power.service."
        echo "Administrator helpers are installed separately with install-admin.sh."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "Power is not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing the shared session agent." >&2; exit 1; }
        rm -f -- "/$WANT_REL" "/$UNIT_REL" "/$EXTRA_UNIT_REL" "/$DESKTOP_REL" "/$WRAPPER_REL" \
                 "/$ONEDRIVE_DROPIN_REL"
        rmdir -- "/${ONEDRIVE_DROPIN_REL%/*}" 2>/dev/null || true
        for file in /$CODE_REL/*.py "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"; do
            [[ -e $file || -L $file ]] && rm -f -- "$file"
        done
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        systemctl daemon-reload
        echo "Power module removed. Per-user settings and history were preserved."
        ;;
    *)
        usage
        exit 2
        ;;
esac
