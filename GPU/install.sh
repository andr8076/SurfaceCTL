#!/usr/bin/env bash
# Install only the shared SurfaceCTL GPU control and Plasma widget.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/gpu
CONTROL_REL=usr/bin/surface-gpu-control
ENSURE_REL=usr/bin/surface-gpu-ensure-nodes
POLICY_REL=usr/share/polkit-1/actions/org.surfacectl.gpu.device-control.policy
CLEANUP_REL=etc/systemd/system/surface-gpu-block-cleanup@.service
KSYSTEMSTATS_HELPER_REL=usr/lib/surfacectl/gpu/ksystemstats-no-nvidia/nvidia-smi
KSYSTEMSTATS_DROPIN_REL=etc/systemd/user/plasma-ksystemstats.service.d/90-surface-no-nvidia.conf
PLASMOID_REL=usr/share/plasma/plasmoids/com.surface8076.gpucontrol
ICON_REL=usr/share/icons/hicolor/scalable/apps
BLOCK_REL=usr/local/libexec/surface-gpu-device-block
BLOCK_SOURCE="$SCRIPT_DIR/system/device-block.c"
MARKER=.surfacectl-gpu-managed
MANIFEST=.content.sha256

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in python3 systemctl pkexec busctl loginctl fuser cc pkg-config; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    pkg-config --exists libbpf || refuse "libbpf development files are missing"
    [[ -r /usr/include/bpf/bpf.h ]] || refuse "libbpf headers are missing"
    python3 -c 'import psutil'
}

build_block_helper() {
    local dest=$1
    local build_dir flags
    build_dir=$(mktemp -d)
    if ! read -r -a flags < <(pkg-config --cflags --libs libbpf); then
        rm -rf -- "$build_dir"
        return 1
    fi
    if ! cc -O2 -Wall -Wextra "${flags[@]}" "$BLOCK_SOURCE" -o "$build_dir/device-block"; then
        rm -rf -- "$build_dir"
        return 1
    fi
    install -Dm755 "$build_dir/device-block" "$dest"
    rm -rf -- "$build_dir"
}

check_power_module() {
    local root=$1
    [[ -r $root/usr/lib/surfacectl/power/gpu_reserve.py ]] || \
        refuse "install the shared Power module first; it provides /usr/lib/surfacectl/power/gpu_reserve.py"
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    local control=$root/$CONTROL_REL
    local policy=$root/$POLICY_REL
    local plasmoid=$root/$PLASMOID_REL
    if [[ ! -e $code && ! -L $code && ! -e $control && ! -L $control \
          && ! -e $policy && ! -L $policy && ! -e $plasmoid && ! -L $plasmoid ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL GPU module v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    [[ -f $root/$CLEANUP_REL && ! -L $root/$CLEANUP_REL ]] || refuse "block-cleanup unit is missing"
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
        for path in "$code" "$root/$CONTROL_REL" "$root/$ENSURE_REL" \
                    "$root/$POLICY_REL" "$root/$CLEANUP_REL" "$root/$PLASMOID_REL" \
                    "$root/$BLOCK_REL" "$root/$KSYSTEMSTATS_HELPER_REL" \
                    "$root/$KSYSTEMSTATS_DROPIN_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
    fi

    install -d -m0755 -- "$code"
    install -Dm755 "$SCRIPT_DIR/bin/surface-gpu-control" "$code/surface-gpu-control"
    install -Dm755 "$SCRIPT_DIR/bin/surface-gpu-ensure-nodes" "$root/$ENSURE_REL"
    install -Dm755 "$SCRIPT_DIR/system/surface-gpu-device-control" "$code/surface-gpu-device-control"
    install -Dm644 "$SCRIPT_DIR/system/org.surfacectl.gpu.device-control.policy" "$root/$POLICY_REL"
    install -Dm644 "$SCRIPT_DIR/system/surface-gpu-block-cleanup@.service" "$root/$CLEANUP_REL"
    install -Dm755 "$SCRIPT_DIR/system/ksystemstats-no-nvidia/nvidia-smi" "$root/$KSYSTEMSTATS_HELPER_REL"
    install -Dm644 "$SCRIPT_DIR/system/90-surface-no-nvidia.conf" "$root/$KSYSTEMSTATS_DROPIN_REL"
    build_block_helper "$root/$BLOCK_REL" || refuse "could not build the GPU BPF blocker"

    mkdir -p -- "$(dirname -- "$root/$CONTROL_REL")"
    ln -sfn "../lib/surfacectl/gpu/surface-gpu-control" "$root/$CONTROL_REL"

    install -Dm644 "$SCRIPT_DIR/plasmoid/metadata.json" "$root/$PLASMOID_REL/metadata.json"
    install -Dm644 "$SCRIPT_DIR/plasmoid/contents/ui/main.qml" "$root/$PLASMOID_REL/contents/ui/main.qml"
    install -d -m0755 -- "$root/$ICON_REL"
    local installed_icons=()
    for icon in "$SCRIPT_DIR"/icons/*.svg; do
        install -Dm644 "$icon" "$root/$ICON_REL/${icon##*/}"
        installed_icons+=("$ICON_REL/${icon##*/}")
    done

    printf '%s\n' "SurfaceCTL GPU module v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$CODE_REL/surface-gpu-control" \
        "$CODE_REL/surface-gpu-device-control" "$ENSURE_REL" "$POLICY_REL" \
        "$CLEANUP_REL" "$BLOCK_REL" "$KSYSTEMSTATS_HELPER_REL" \
        "$KSYSTEMSTATS_DROPIN_REL" "$PLASMOID_REL/metadata.json" \
        "$PLASMOID_REL/contents/ui/main.qml" "${installed_icons[@]}" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        [[ -r $BLOCK_SOURCE ]] || refuse "missing GPU BPF blocker source: $BLOCK_SOURCE"
        [[ -r $SCRIPT_DIR/system/ksystemstats-no-nvidia/nvidia-smi ]] || \
            refuse "missing KSystemStats NVIDIA helper source"
        [[ -r $SCRIPT_DIR/system/90-surface-no-nvidia.conf ]] || \
            refuse "missing KSystemStats drop-in source"
        echo "GPU dependencies are present."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        check_power_module "$root"
        install_into_root "$root"
        echo "GPU staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        [[ -r $BLOCK_SOURCE ]] || refuse "missing GPU BPF blocker source: $BLOCK_SOURCE"
        check_power_module /
        install_into_root /
        systemctl daemon-reload
        echo "GPU control, widget, BPF blocker and global KSystemStats NVIDIA guard installed."
        echo "Run 'systemctl --user daemon-reload && systemctl --user restart plasma-ksystemstats.service' in an open session."
        echo "The existing root GPU recovery services were left unchanged."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "GPU is not installed by this module." >&2; exit 1; }
        sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active sessions." >&2; exit 1; }
        [[ -z $sessions ]] || { echo "Log out of all sessions before removing the shared GPU widget and helper." >&2; exit 1; }
        rm -f -- "/$CONTROL_REL" "/$ENSURE_REL" "/$POLICY_REL" "/$CLEANUP_REL" "/$BLOCK_REL" \
                 "/$KSYSTEMSTATS_HELPER_REL" "/$KSYSTEMSTATS_DROPIN_REL"
        rmdir -- "/${KSYSTEMSTATS_HELPER_REL%/*}" 2>/dev/null || true
        rmdir -- "/${KSYSTEMSTATS_DROPIN_REL%/*}" 2>/dev/null || true
        rm -rf -- "/${PLASMOID_REL:?}"
        for icon in /$ICON_REL/surface-gpu-*.svg; do
            [[ -e $icon || -L $icon ]] && rm -f -- "$icon"
        done
        for file in "/$CODE_REL/surface-gpu-control" "/$CODE_REL/surface-gpu-device-control" \
                    "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"; do
            [[ -e $file || -L $file ]] && rm -f -- "$file"
        done
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        systemctl daemon-reload
        echo "GPU module removed. Existing root recovery services and the BPF blocker were preserved."
        ;;
    *)
        usage
        exit 2
        ;;
esac
