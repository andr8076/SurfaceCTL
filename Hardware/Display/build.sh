#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "$0")" && pwd -P)
[[ $# == 1 && $1 == /* && $1 != / && -d $1 && ! -L $1 ]] || {
    echo "Usage: $0 ABSOLUTE_BUILD_DIRECTORY" >&2
    exit 2
}
BUILD_DIR=$(realpath -- "$1")
for cmd in wayland-scanner python3 cc pkg-config; do
    command -v "$cmd" >/dev/null || { echo "Missing build dependency: $cmd" >&2; exit 1; }
done
protocols=/usr/share/plasma-wayland-protocols
[[ -r $protocols/kde-output-device-v2.xml && -r $protocols/kde-output-management-v2.xml ]] || {
    echo "Missing Plasma Wayland protocol XML files" >&2
    exit 1
}
install -m0644 "$SCRIPT_DIR/recovery.c" "$SCRIPT_DIR/generate.py" "$BUILD_DIR/"
cd -- "$BUILD_DIR"
for pair in "kde-output-device-v2 device" "kde-output-management-v2 management"; do
    set -- $pair
    wayland-scanner client-header "$protocols/$1.xml" "$2.h"
    wayland-scanner private-code "$protocols/$1.xml" "$2.c"
done
python3 generate.py
# Word splitting is required so pkg-config's flags become separate arguments.
# shellcheck disable=SC2046
cc -std=c11 -O2 -Wall -Wextra -Wno-unused-parameter recovery.c device.c management.c $(pkg-config --cflags --libs wayland-client) -lm -o recovery.new
./recovery.new --self-test
mv recovery.new recovery
