#!/usr/bin/env bash
# Build as the desktop user, never as root or from an ALPM hook.
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo "Run the rebuild as a regular user." >&2; exit 1; }
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
version=$(pacman -Q konsole | awk '{print $2}' | sed -E 's/^[0-9]+://;s/-[^-]+$//')
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
work=${XDG_STATE_HOME:-$HOME/.local/state}/surfacectl/konsole-build
tree=$work/konsole-$version
mkdir -p "$work"
if [[ ! -d $tree ]]; then
    git clone --depth 1 --branch "v$version" https://invent.kde.org/utilities/konsole.git "$tree"
fi
cmake -S "$tree" -B "$tree/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
python3 -B "$src/build.py" "$tree" --output "$work/surfacectl_konsole_enter.so"
echo "Build complete. Review, then install:"
printf 'pkexec /usr/bin/bash %q %q\n' "$src/install.sh" "$work/surfacectl_konsole_enter.so"
