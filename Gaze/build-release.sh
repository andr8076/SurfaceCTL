#!/usr/bin/env bash
# Build the pinned Gaze source with the upstream static OpenCV recipe.
# Does not install software, modify PAM, or restart the live daemon.
set -euo pipefail
if (( EUID == 0 )); then
    echo "Run this build as your normal user, without sudo." >&2
    exit 1
fi
export GIT_PAGER=cat
cd "$(dirname "$(readlink -f "$0")")"
project="$PWD"
cd source
test "$(git rev-parse HEAD)" = e075276208656ca46771a91548b9262bcb369d34
git --no-pager diff --check
opencv="$project/build-deps/opencv-static-4.14.0"
bash scripts/build-opencv.sh 4.14.0 "$opencv"
export OPENCV_DISABLE_PROBES=pkg_config,cmake,vcpkg_cmake,vcpkg
export OPENCV_LINK_LIBS=static=opencv_imgproc,static=opencv_core,dylib=z
export OPENCV_LINK_PATHS="$opencv/lib"
export OPENCV_INCLUDE_PATHS="$opencv/include/opencv4"
export ORT_DYLIB_PATH=/usr/lib/gaze/libonnxruntime.so
export CARGO_BUILD_JOBS=4
cargo test --locked --release -p gazed orientation::tests --no-fail-fast
cargo build --locked --release -p gazed
if objdump -p target/release/gazed | grep -q 'NEEDED.*libopencv_'; then
    echo 'Unexpected dynamic OpenCV dependency; refusing to stage.' >&2
    exit 1
fi
ldd -r target/release/gazed > "$project/release-linkage.log"
if grep -E 'not found|undefined symbol' "$project/release-linkage.log"; then
    echo 'Unresolved dependency; refusing to stage.' >&2
    exit 1
fi
mkdir -p "$project/release"
install -m755 target/release/gazed "$project/release/gazed"
sha256sum "$project/release/gazed"
echo 'Release staged; live daemon unchanged.'
