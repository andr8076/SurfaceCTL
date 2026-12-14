#!/usr/bin/env bash
# Install the globally shared, notification-patched Surface DTX user daemon.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
CODE_REL=usr/lib/surfacectl/dtx
BIN_REL=$CODE_REL/surface-dtx-userd
DROPIN_REL=etc/systemd/user/surface-dtx-userd.service.d/90-surfacectl-notifications.conf
WANT_REL=etc/systemd/user/default.target.wants/surface-dtx-userd.service
WANT_TARGET=../../../../usr/lib/systemd/user/surface-dtx-userd.service
MARKER=.surfacectl-dtx-managed
MANIFEST=.content.sha256
PATCH=$SCRIPT_DIR/surface-dtx-userd-notifications.patch
DTX_REPO=https://github.com/linux-surface/surface-dtx-daemon.git
DTX_COMMIT=95e6f1419ee04d85e05ad20211e45bb97d8ef2d8
DTX_TAG=v0.3.12-1
build_dir=
cleanup() {
    if [[ -n $build_dir ]]; then
        rm -rf -- "$build_dir"
    fi
    return 0
}
trap cleanup EXIT

usage() {
    echo "Usage: $0 --check | --stage ABSOLUTE_DIRECTORY | --install | --uninstall"
    echo "Set SURFACECTL_DTX_SOURCE_DIR to build from a local source tree."
}

refuse() {
    echo "Refusing installation: $1" >&2
    exit 1
}

check_dependencies() {
    for cmd in cargo rustc git patch strings systemctl; do
        command -v "$cmd" >/dev/null || refuse "missing dependency: $cmd"
    done
    [[ -r $PATCH ]] || refuse "missing patch: $PATCH"
    grep -q 'Tablet can be detached' "$PATCH" || refuse "patch does not contain the tablet wording"
    grep -q 'transient' "$PATCH" || refuse "patch does not contain the transient notification hint"
}

verify_existing_install() {
    local root=$1
    local code=$root/$CODE_REL
    if [[ ! -e $code && ! -L $code ]]; then
        return 1
    fi
    [[ ! -L $code && -d $code ]] || refuse "module code path is not a normal directory: $code"
    [[ -f $code/$MARKER && ! -L $code/$MARKER ]] || refuse "existing paths lack the SurfaceCTL DTX ownership marker"
    [[ $(<"$code/$MARKER") == "SurfaceCTL DTX v1" ]] || refuse "unexpected ownership marker"
    [[ -f $code/$MANIFEST && ! -L $code/$MANIFEST ]] || refuse "missing module manifest"
    (cd -- "$root" && sha256sum --status -c "$code/$MANIFEST") || refuse "installed DTX files were changed"
    local dropin=$root/$DROPIN_REL
    [[ -f $dropin && ! -L $dropin ]] || refuse "DTX user unit drop-in is missing"
    grep -q '^ExecStart=/usr/lib/surfacectl/dtx/surface-dtx-userd --no-log-time$' "$dropin" || \
        refuse "DTX user unit drop-in does not use the global daemon"
    local want=$root/$WANT_REL
    if [[ -L $want ]]; then
        [[ $(readlink -- "$want") == "$WANT_TARGET" ]] || refuse "DTX global enablement link points elsewhere"
    elif [[ -e $want ]]; then
        refuse "DTX global enablement path is not a symlink"
    fi
    return 0
}

build_userd() {
    local build_dir=$1
    local source=${SURFACECTL_DTX_SOURCE_DIR:-}
    if [[ -n $source ]]; then
        [[ -d $source && ! -L $source ]] || refuse "SURFACECTL_DTX_SOURCE_DIR is not a normal directory"
        [[ -f $source/Cargo.toml && -f $source/surface-dtx-userd/Cargo.toml ]] || \
            refuse "SURFACECTL_DTX_SOURCE_DIR is not a surface-dtx-daemon checkout"
        tar -C "$source" --exclude=.git --exclude=target -cf - . | tar -C "$build_dir" -xf -
    else
        git -C "$build_dir" init -q
        git -C "$build_dir" remote add origin "$DTX_REPO"
        git -C "$build_dir" fetch -q --depth 1 origin "$DTX_COMMIT"
        git -C "$build_dir" checkout -q FETCH_HEAD
    fi
    if ! grep -q 'Tablet can be detached' "$build_dir/surface-dtx-userd/src/logic/core.rs"; then
        patch -p1 -d "$build_dir" < "$PATCH" >/dev/null
    fi
    # The upstream workspace enables LTO/codegen-units=1, which drops the
    # transient hint keys from this crate's final binary. Build the same
    # non-LTO profile as the known-good daemon so the hints survive.
    (cd -- "$build_dir" && \
        CARGO_PROFILE_RELEASE_LTO=false \
        CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
        cargo build --quiet --release -p surface-dtx-userd)
    local binary=$build_dir/target/release/surface-dtx-userd
    [[ -x $binary ]] || refuse "cargo did not produce surface-dtx-userd"
    grep -aq 'You can disconnect the tablet now.' "$binary" || \
        refuse "built daemon does not contain the tablet wording"
    grep -aq 'transient' "$binary" || \
        refuse "built daemon does not contain the transient notification hint"
    printf '%s\n' "$binary"
}

install_into_root() {
    local root=$1
    local code=$root/$CODE_REL
    local already_installed=0
    local binary

    if verify_existing_install "$root"; then
        already_installed=1
    fi
    if (( ! already_installed )); then
        for path in "$code" "$root/$BIN_REL" "$root/$DROPIN_REL"; do
            [[ ! -e $path && ! -L $path ]] || refuse "target path already exists: $path"
        done
        if [[ -L $root/$WANT_REL ]]; then
            [[ $(readlink -- "$root/$WANT_REL") == "$WANT_TARGET" ]] || \
                refuse "DTX global enablement link points elsewhere"
        elif [[ -e $root/$WANT_REL ]]; then
            refuse "DTX global enablement path is not a symlink"
        fi
    fi

    build_dir=$(mktemp -d)
    binary=$(build_userd "$build_dir")

    install -d -m0755 -- "$code"
    install -Dm755 "$binary" "$root/$BIN_REL"
    install -Dm644 "$SCRIPT_DIR/90-surfacectl-notifications.conf" "$root/$DROPIN_REL"
    mkdir -p -- "$(dirname -- "$root/$WANT_REL")"
    if [[ ! -L $root/$WANT_REL ]]; then
        ln -s "$WANT_TARGET" "$root/$WANT_REL"
    fi
    printf '%s\n' "SurfaceCTL DTX v1" > "$code/$MARKER"
    chmod 0644 "$code/$MARKER"
    (cd -- "$root" && sha256sum "$BIN_REL" "$DROPIN_REL" > "$code/$MANIFEST")
    chmod 0644 "$code/$MANIFEST"
}

case ${1:-} in
    --check)
        [[ $# == 1 ]] || { usage; exit 2; }
        check_dependencies
        echo "DTX build dependencies and notification patch are present (base $DTX_TAG)."
        ;;
    --stage)
        [[ $# == 2 && $2 == /* && $2 != / && -d $2 && ! -L $2 ]] || { usage; exit 2; }
        root=$(realpath -- "$2")
        [[ $root != / ]] || exit 2
        check_dependencies
        install_into_root "$root"
        echo "DTX staged under $root; no services were started."
        ;;
    --install)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module installer as root: $0 --install" >&2; exit 2; }
        check_dependencies
        [[ -f /usr/lib/systemd/user/surface-dtx-userd.service ]] || \
            refuse "install the surface-dtx-daemon package first"
        install_into_root /
        echo "Global DTX user daemon installed from $DTX_TAG plus the SurfaceCTL notification patch."
        echo "Run 'systemctl --user daemon-reload && systemctl --user restart surface-dtx-userd.service' in an open session."
        ;;
    --uninstall)
        [[ $# == 1 && $EUID == 0 ]] || { echo "Run this module uninstaller as root: $0 --uninstall" >&2; exit 2; }
        verify_existing_install / || { echo "DTX is not installed by this module." >&2; exit 1; }
        rm -f -- "/$BIN_REL" "/$DROPIN_REL" "/$CODE_REL/$MARKER" "/$CODE_REL/$MANIFEST"
        rmdir -- "/$CODE_REL" 2>/dev/null || true
        rmdir -- "/${DROPIN_REL%/*}" 2>/dev/null || true
        echo "Global DTX user daemon override removed. The packaged daemon will be used after the next login."
        ;;
    *)
        usage
        exit 2
        ;;
esac
