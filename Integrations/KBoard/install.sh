#!/usr/bin/env bash
# Install the shared SurfaceCTL KBoard launch wrapper.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/integrations/kboard
WRAPPER_REL=usr/bin/kboard-intel
APP_DIR_REL=usr/share/applications
APP_REL=$APP_DIR_REL/org.devl0rd.kboard.desktop
SETTINGS_REL=$APP_DIR_REL/org.devl0rd.kboard.settings.desktop
MARKER=.surfacectl-kboard-managed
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
    if [[ ! -e $code && ! -L $code ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL KBoard integration v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed module files were changed"
    return 0
}

install_into_root() {
    local root=$1
    local code=$root/$CODE_REL
    local already_installed=0

    if verify_existing_install "$root"; then
        already_installed=1
    fi
    if (( ! already_installed )); then
        for path in "$code" "$root/$WRAPPER_REL" "$root/$APP_REL" "$root/$SETTINGS_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    install -d -m0755 -- "$code"
    install -Dm755 "$SCRIPT_DIR/kboard-intel" "$code/kboard-intel"
    install -Dm755 "$SCRIPT_DIR/kboard-intel" "$root/$WRAPPER_REL"
    install -Dm644 "$SCRIPT_DIR/org.devl0rd.kboard.desktop" "$root/$APP_REL"
    install -Dm644 "$SCRIPT_DIR/org.devl0rd.kboard.settings.desktop" "$root/$SETTINGS_REL"
    printf '%s\n' "SurfaceCTL KBoard integration v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$CODE_REL/kboard-intel" "$WRAPPER_REL" \
        "$APP_REL" "$SETTINGS_REL" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        [[ -x /opt/surface-sddm-kboard/bin/kboard ]] || refuse "KBoard is not installed under /opt/surface-sddm-kboard"
        [[ -x /opt/surface-sddm-kboard/bin/kboard-settings ]] || refuse "KBoard settings binary is missing"
        echo "KBoard installation is present."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "KBoard wrapper staged under $root."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        [[ -x /opt/surface-sddm-kboard/bin/kboard ]] || refuse "KBoard is not installed under /opt/surface-sddm-kboard"
        install_into_root /
        echo "KBoard wrapper installed at /usr/bin/kboard-intel."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "KBoard integration is not installed by this module." >&2; exit 1; }
        rm -f -- "/$WRAPPER_REL" "/$APP_REL" "/$SETTINGS_REL" \
            "/$CODE_REL/kboard-intel" "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        echo "KBoard wrapper removed. /opt KBoard binaries were untouched."
        ;;
    *)
        usage
        exit 2
        ;;
esac
