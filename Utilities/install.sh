#!/usr/bin/env bash
# Install only the shared SurfaceCTL QR scanner and quick controls.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/utilities
QR_REL=usr/bin/surface-qr-scanner
QUICK_REL=usr/bin/surface-quick-controls
VERIFY_REL=usr/local/bin/surfacectl-verify
LIBCAMERA_REL=usr/lib/surfacectl/qr-scanner/libcamera
WIREPLUMBER_REL=etc/systemd/user/wireplumber.service.d/95-surface-camera.conf
MARKER=.surfacectl-utilities-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
    echo "Set SURFACECTL_LIBCAMERA_DIR to copy a patched libcamera directory during install."
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in python3 gst-inspect-1.0 zbarimg kscreen-doctor kreadconfig6 \
               kwriteconfig6 qdbus6 systemd-run xdg-open loginctl; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    python3 -c 'import gi; gi.require_version("Gtk", "3.0"); gi.require_version("Gst", "1.0"); from gi.repository import Gtk, Gst'
    gst-inspect-1.0 zbar >/dev/null 2>&1 || refuse "GStreamer zbar element is missing"
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    if [[ ! -e $code && ! -L $code ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL utilities v1" ]] || refuse "unexpected ownership marker"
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
        for path in "$code" "$root/$QR_REL" "$root/$QUICK_REL" "$root/$VERIFY_REL" "$root/$WIREPLUMBER_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    install -d -m0755 -- "$code"
    install -Dm755 "$SCRIPT_DIR/QRScanner/surface-qr-scanner" "$code/surface-qr-scanner"
    install -Dm755 "$SCRIPT_DIR/QuickControls/surface-quick-controls" "$code/surface-quick-controls"
    install -Dm755 "$SCRIPT_DIR/verify-global-install.sh" "$root/$VERIFY_REL"
    install -Dm644 "$SCRIPT_DIR/wireplumber-95-surface-camera.conf" "$root/$WIREPLUMBER_REL"

    mkdir -p -- "$(dirname -- "$root/$QR_REL")"
    ln -sfn "../lib/surfacectl/utilities/surface-qr-scanner" "$root/$QR_REL"
    ln -sfn "../lib/surfacectl/utilities/surface-quick-controls" "$root/$QUICK_REL"

    if [[ -n ${SURFACECTL_LIBCAMERA_DIR:-} ]]; then
        [[ -d $SURFACECTL_LIBCAMERA_DIR && ! -L $SURFACECTL_LIBCAMERA_DIR ]] || \
            refuse "SURFACECTL_LIBCAMERA_DIR is not a normal directory"
        install -d -m0755 -- "$root/$LIBCAMERA_REL"
        for file in "$SURFACECTL_LIBCAMERA_DIR"/*; do
            [[ -f $file && ! -L $file ]] || continue
            install -Dm755 "$file" "$root/$LIBCAMERA_REL/${file##*/}"
        done
    fi

    printf '%s\n' "SurfaceCTL utilities v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$CODE_REL/surface-qr-scanner" \
        "$CODE_REL/surface-quick-controls" "$VERIFY_REL" "$WIREPLUMBER_REL" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        (cd -- "$SCRIPT_DIR" && python3 - <<'PY'
import ast
from pathlib import Path
for name in ("QRScanner/surface-qr-scanner", "QuickControls/surface-quick-controls"):
    ast.parse(Path(name).read_text(), filename=name)
PY
        )
        echo "Utility dependencies and scripts are valid."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        install_into_root "$root"
        echo "Utilities staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        install_into_root /
        if [[ -z ${SURFACECTL_LIBCAMERA_DIR:-} && ! -d /$LIBCAMERA_REL ]]; then
            echo "Warning: patched libcamera was not installed; QR scanning will use the system library." >&2
        fi
        echo "QR scanner and quick controls installed for all users."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "Utilities are not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing shared utilities." >&2; exit 1; }
        rm -f -- "/$QR_REL" "/$QUICK_REL" "/$VERIFY_REL" "/$WIREPLUMBER_REL"
        rm -rf -- "/${LIBCAMERA_REL:?}" "/${CODE_REL:?}"
        echo "Utilities module removed. Per-user scan history was not stored."
        ;;
    *)
        usage
        exit 2
        ;;
esac
