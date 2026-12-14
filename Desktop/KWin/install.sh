#!/usr/bin/env bash
# Install only the shared SurfaceCTL KWin scripts.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/share/kwin/scripts
KWIN_ENV_REL=usr/bin/surface-kwin-gpu-env
KWIN_SERVICE_REL=usr/lib/systemd/user/surface-kwin-gpu-env.service
KWIN_DROPIN_DIR_REL=etc/systemd/user/plasma-kwin_wayland.service.d
KWIN_DROPINS=(90-surface-intel-only.conf 91-surface-mesa-egl.conf 92-surface-intel-render.conf)
KWIN_WANT_REL=etc/systemd/user/plasma-kwin_wayland.service.wants/surface-kwin-gpu-env.service
KWIN_WANT_TARGET=../../../../usr/lib/systemd/user/surface-kwin-gpu-env.service
MARKER=.surfacectl-kwin-scripts-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    if [[ ! -e $code ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "script path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || return 1
    [[ $(<"$code/$MARKER") == "SurfaceCTL KWin scripts v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed scripts were changed"
    local want=$root/$KWIN_WANT_REL
    if [[ -L $want ]]; then
        [[ $(readlink -- "$want") == "$KWIN_WANT_TARGET" ]] || refuse "KWin GPU enablement link points elsewhere"
    elif [[ -e $want ]]; then
        refuse "KWin GPU enablement path is not a symlink"
    fi
    return 0
}

install_into_root() {
    local root=$1
    local code=$root/$CODE_REL
    local already_installed=0

    if verify_existing_install "$root"; then
        already_installed=1
    fi
    for name in surface8076-desktop-shortcuts surface8076-quickaccess; do
        if (( ! already_installed )); then
            [[ ! -e $code/$name && ! -L $code/$name ]] || refuse "target path already exists: $code/$name"
        fi
    done
    if (( ! already_installed )); then
        for path in "$root/$KWIN_ENV_REL" "$root/$KWIN_SERVICE_REL" "$root/$KWIN_WANT_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
        for name in "${KWIN_DROPINS[@]}"; do
            path=$root/$KWIN_DROPIN_DIR_REL/$name
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    for name in surface8076-desktop-shortcuts surface8076-quickaccess; do
        install -Dm644 "$SCRIPT_DIR/$name/metadata.json" "$code/$name/metadata.json"
        install -Dm644 "$SCRIPT_DIR/$name/contents/code/main.js" "$code/$name/contents/code/main.js"
    done
    install -Dm755 "$SCRIPT_DIR/surface-kwin-gpu-env" "$root/$KWIN_ENV_REL"
    install -Dm644 "$SCRIPT_DIR/surface-kwin-gpu-env.service" "$root/$KWIN_SERVICE_REL"
    for name in "${KWIN_DROPINS[@]}"; do
        install -Dm644 "$SCRIPT_DIR/$name" "$root/$KWIN_DROPIN_DIR_REL/$name"
    done
    mkdir -p -- "$(dirname -- "$root/$KWIN_WANT_REL")"
    if [[ ! -L $root/$KWIN_WANT_REL ]]; then
        ln -s "$KWIN_WANT_TARGET" "$root/$KWIN_WANT_REL"
    fi
    printf '%s\n' "SurfaceCTL KWin scripts v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    manifest_files=(
        "$CODE_REL/surface8076-desktop-shortcuts/metadata.json"
        "$CODE_REL/surface8076-desktop-shortcuts/contents/code/main.js"
        "$CODE_REL/surface8076-quickaccess/metadata.json"
        "$CODE_REL/surface8076-quickaccess/contents/code/main.js"
        "$KWIN_ENV_REL"
        "$KWIN_SERVICE_REL"
    )
    for name in "${KWIN_DROPINS[@]}"; do
        manifest_files+=("$KWIN_DROPIN_DIR_REL/$name")
    done
    (cd -- "$root" && sha256sum "${manifest_files[@]}" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        for name in surface8076-desktop-shortcuts surface8076-quickaccess; do
            [[ -f $SCRIPT_DIR/$name/metadata.json && -f $SCRIPT_DIR/$name/contents/code/main.js ]] || \
                refuse "missing script source: $name"
        done
        for name in surface-kwin-gpu-env surface-kwin-gpu-env.service "${KWIN_DROPINS[@]}"; do
            [[ -f $SCRIPT_DIR/$name ]] || refuse "missing KWin GPU environment source: $name"
        done
        sh -n "$SCRIPT_DIR/surface-kwin-gpu-env"
        command -v node >/dev/null || refuse "missing dependency: node"
        node --check "$SCRIPT_DIR/surface8076-desktop-shortcuts/contents/code/main.js"
        node --check "$SCRIPT_DIR/surface8076-quickaccess/contents/code/main.js"
        echo "KWin scripts and GPU environment are present and syntactically valid."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "KWin scripts staged under $root."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        install_into_root /
        if [[ -n ${SUDO_USER:-} ]]; then
            home=$(getent passwd "$SUDO_USER" | cut -d: -f6)
            for name in surface8076-desktop-shortcuts surface8076-quickaccess; do
                if [[ -e $home/.local/share/kwin/scripts/$name ]]; then
                    echo "Warning: $home/.local/share/kwin/scripts/$name shadows the global script." >&2
                fi
            done
        fi
        echo "KWin scripts and the global Intel-only KWin environment installed for all users."
        echo "The KWin environment applies on next login. Run 'systemctl --user daemon-reload' in each open session."
        echo "Each user must still enable the scripts once under System Settings → Window Management → KWin Scripts."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "KWin scripts are not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing shared KWin scripts." >&2; exit 1; }
        rm -rf -- "/$CODE_REL/surface8076-desktop-shortcuts" "/$CODE_REL/surface8076-quickaccess"
        rm -f -- "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        rm -f -- "/$KWIN_ENV_REL" "/$KWIN_SERVICE_REL" "/$KWIN_WANT_REL"
        for name in "${KWIN_DROPINS[@]}"; do
            rm -f -- "/$KWIN_DROPIN_DIR_REL/$name"
        done
        rmdir -- "/$KWIN_DROPIN_DIR_REL" 2>/dev/null || true
        echo "SurfaceCTL KWin scripts and global GPU environment removed. Per-user enablement entries were left untouched."
        ;;
    *)
        usage
        exit 2
        ;;
esac
