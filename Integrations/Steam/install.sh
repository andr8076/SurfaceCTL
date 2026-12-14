#!/usr/bin/env bash
# Install only the shared SurfaceCTL Steam GPU launcher.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/integrations/steam
WRAPPER_REL=usr/bin/surface-steam-game-shell
MARKER=.surfacectl-steam-managed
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
    [[ $(<"$code/$MARKER") == "SurfaceCTL Steam integration v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed module files were changed"
    return 0
}

check_dependencies() {
    local root=$1
    for cmd in python3 logger notify-send; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    [[ -r $root/usr/lib/surfacectl/power/gpu_reserve.py ]] || \
        refuse "install the shared Power module first"
    [[ -x $root/usr/bin/surface-gpu-ensure-nodes ]] || \
        refuse "install the shared GPU module first"
}

install_into_root() {
    local root=$1
    local code=$root/$CODE_REL
    local already_installed=0

    if verify_existing_install "$root"; then
        already_installed=1
    fi
    if (( ! already_installed )); then
        for path in "$code" "$root/$WRAPPER_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    install -d -m0755 -- "$code"
    install -Dm755 "$SCRIPT_DIR/surface-steam-game-shell" "$code/surface-steam-game-shell"
    install -Dm755 "$SCRIPT_DIR/surface-steam-game-shell" "$root/$WRAPPER_REL"
    printf '%s\n' "SurfaceCTL Steam integration v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$CODE_REL/surface-steam-game-shell" "$WRAPPER_REL" \
        > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        for cmd in logger notify-send; do
            command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
        done
        echo "Steam launch helper dependencies are present."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        check_dependencies "$root"
        install_into_root "$root"
        echo "Steam integration staged under $root."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies /
        install_into_root /
        echo "Steam GPU launcher installed at /usr/bin/surface-steam-game-shell."
        echo "Each user must set Steam launch options to: /usr/bin/surface-steam-game-shell %command%"
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "Steam integration is not installed by this module." >&2; exit 1; }
        rm -f -- "/$WRAPPER_REL" "/$CODE_REL/surface-steam-game-shell" "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        echo "Steam launch helper removed. Steam preferences and games were untouched."
        ;;
    *)
        usage
        exit 2
        ;;
esac
