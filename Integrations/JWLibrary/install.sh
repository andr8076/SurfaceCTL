#!/usr/bin/env bash
# Install only the shared SurfaceCTL JW Library / Waydroid integration.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/integrations/jw-library
UNIT_DIR_REL=usr/lib/systemd/user
WRAPPER_REL=usr/bin/jw-library
KWIN_REL=usr/share/kwin/scripts/jw-library-lifecycle
LAUNCHER_WANT_REL=etc/systemd/user/default.target.wants/jw-library-launcher.path
LAUNCHER_LINK_TARGET=../../../../usr/lib/systemd/user/jw-library-launcher.path
PREFLIGHT_REL=usr/local/sbin/waydroid-intel-preflight
WAYDROID_DROPIN_REL=etc/systemd/system/waydroid-container.service.d/intel.conf
MARKER=.surfacectl-jw-library-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in python3 systemctl loginctl notify-send install; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    command -v waydroid >/dev/null || refuse "Waydroid is not installed"
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    if [[ ! -e $code && ! -L $code ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL JW Library integration v1" ]] || refuse "unexpected ownership marker"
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
        for path in "$code" "$root/$WRAPPER_REL" "$root/$KWIN_REL" \
                    "$root/$UNIT_DIR_REL/jw-library-launcher.path" \
                    "$root/$UNIT_DIR_REL/jw-library-launcher.service" \
                    "$root/$UNIT_DIR_REL/jw-library-stop.service" \
                    "$root/$UNIT_DIR_REL/jw-library-stop.timer" \
                    "$root/$UNIT_DIR_REL/jw-library-immersive.service" \
                    "$root/$UNIT_DIR_REL/jw-library-immersive.timer" \
                    "$root/$LAUNCHER_WANT_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    install -d -m0755 -- "$code"
    for file in jw-library jw-library-launcher.py jw-library-stop.py jw-library-immersive.py; do
        install -Dm755 "$SCRIPT_DIR/$file" "$code/$file"
    done
    install -Dm755 "$SCRIPT_DIR/jw-library" "$root/$WRAPPER_REL"
    for unit in "$SCRIPT_DIR"/systemd/user/*; do
        install -Dm644 "$unit" "$root/$UNIT_DIR_REL/${unit##*/}"
    done

    install -Dm644 "$SCRIPT_DIR/kwin/metadata.json" "$root/$KWIN_REL/metadata.json"
    install -Dm644 "$SCRIPT_DIR/kwin/contents/code/main.js" "$root/$KWIN_REL/contents/code/main.js"

    install -Dm755 "$SCRIPT_DIR/waydroid-intel-preflight" "$root/$PREFLIGHT_REL"
    install -Dm644 "$SCRIPT_DIR/systemd/system/waydroid-container.service.d/intel.conf" \
        "$root/$WAYDROID_DROPIN_REL"

    mkdir -p -- "$(dirname -- "$root/$LAUNCHER_WANT_REL")"
    ln -sfn "$LAUNCHER_LINK_TARGET" "$root/$LAUNCHER_WANT_REL"

    printf '%s\n' "SurfaceCTL JW Library integration v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$CODE_REL"/* "$UNIT_DIR_REL"/jw-library-* \
        "$WRAPPER_REL" "$KWIN_REL/metadata.json" "$KWIN_REL/contents/code/main.js" \
        "$PREFLIGHT_REL" "$WAYDROID_DROPIN_REL" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        (cd -- "$SCRIPT_DIR" && python3 - <<'PY'
import ast
from pathlib import Path
for name in ("jw-library-launcher.py", "jw-library-stop.py", "jw-library-immersive.py"):
    ast.parse(Path(name).read_text(), filename=name)
PY
        )
        echo "JW Library integration dependencies and scripts are valid."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "JW Library integration staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        install_into_root /
        systemctl daemon-reload
        echo "JW Library integration installed for all users."
        echo "The KWin lifecycle script still has to be enabled per user; existing users already have it enabled."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "JW Library integration is not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing shared integration files." >&2; exit 1; }
        rm -f -- "/$WRAPPER_REL" "/$LAUNCHER_WANT_REL" "/$PREFLIGHT_REL" "/$WAYDROID_DROPIN_REL"
        for unit in /$UNIT_DIR_REL/jw-library-*; do
            [[ -e $unit || -L $unit ]] && rm -f -- "$unit"
        done
        rm -rf -- "/${KWIN_REL:?}" "/${CODE_REL:?}"
        systemctl daemon-reload
        echo "JW Library integration removed. Per-user Waydroid data and desktop files were preserved."
        ;;
    *)
        usage
        exit 2
        ;;
esac
