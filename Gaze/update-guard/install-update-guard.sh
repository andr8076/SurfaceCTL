#!/usr/bin/env bash
set -euo pipefail
umask 022
[[ $EUID -eq 0 ]] || { echo "Run with administrator privileges."; exit 1; }
base="$(dirname "$(readlink -f "$0")")"
bundle=/var/lib/surfacectl/gaze-ui
q=/usr/share/plasma/shells/org.kde.plasma.desktop/contents/lockscreen
[[ $(pacman -Q gaze-bin) == "gaze-bin 0.6.1-1" ]]
[[ $(pacman -Q plasma-desktop) == "plasma-desktop 6.8.4-1" ]]
printf '%s\n' \
 "7d03389693f475ea5b0287e339be85e379269166e764bde507f8247468d589bd  /usr/bin/gazed" \
 "23205f29dea4a370f4eebe3245db5fffb68b81f9cd7c638ddfc5dd11aa23f163  /usr/lib/security/pam_gaze.so" \
 "6ec017f044e56533ef8ca6ddac1b1f5b8d690e12efbdc3e05fcb21171bce2776  $q/MainBlock.qml" \
 "535cebcec4ce337afc56f00dfac725a0c5fa6201eb4dba4a0f86b7096335af19  $q/GazeIndicator.qml" | sha256sum -c
for f in "$bundle" /usr/local/libexec/surfacectl/gaze-ui-update-guard /etc/pacman.d/hooks/95-surfacectl-gaze-ui.hook; do
    [[ ! -e "$f" && ! -L "$f" ]] || { echo "Already exists: $f; stop rather than overwrite."; exit 1; }
done
install -d -m755 "$bundle"
install -m644 /usr/bin/gazed "$bundle/gazed"
install -m644 /usr/lib/security/pam_gaze.so "$bundle/pam_gaze.so"
install -m644 "$q/MainBlock.qml" "$q/GazeIndicator.qml" "$bundle/"
install -m644 "$base/gaze-0.6.1-surfacectl.patch" "$bundle/"
install -Dm755 "$base/gaze-ui-update-guard" /usr/local/libexec/surfacectl/gaze-ui-update-guard
/usr/local/libexec/surfacectl/gaze-ui-update-guard
test ! -e "$bundle/update-review-needed"
install -Dm644 "$base/95-surfacectl-gaze-ui.hook" /etc/pacman.d/hooks/95-surfacectl-gaze-ui.hook
echo "Version-aware Gaze UI update protection installed; no running authentication code changed."
