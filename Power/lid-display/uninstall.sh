#!/usr/bin/env bash
# Remove only the shared Lid Display module.
set -euo pipefail

CODE_DIR=/usr/lib/surfacectl/power/lid-display
UNIT=/usr/lib/systemd/user/surfacectl-lid-display.service
WANT=/etc/systemd/user/graphical-session.target.wants/surfacectl-lid-display.service
LINK_TARGET=../../../../usr/lib/systemd/user/surfacectl-lid-display.service
MARKER=.surfacectl-lid-display-managed

[[ $# == 1 && $1 == --uninstall && $EUID == 0 ]] || {
    echo "Usage: sudo $0 --uninstall" >&2
    exit 2
}
[[ -d $CODE_DIR && ! -L $CODE_DIR && -f $CODE_DIR/$MARKER && ! -L $CODE_DIR/$MARKER ]] || {
    echo "Lid Display is not installed by this module." >&2
    exit 1
}
[[ $(<"$CODE_DIR/$MARKER") == "SurfaceCTL lid-display v1" ]] || {
    echo "Refusing removal: unexpected ownership marker." >&2
    exit 1
}
if [[ -L $WANT ]]; then
    [[ $(readlink -- "$WANT") == "$LINK_TARGET" ]] || { echo "Refusing removal: global enablement link points elsewhere." >&2; exit 1; }
elif [[ -e $WANT ]]; then
    echo "Refusing removal: global enablement path is not our symlink." >&2
    exit 1
fi
command -v loginctl >/dev/null || { echo "Cannot confirm that user sessions are closed." >&2; exit 1; }
sessions=$(loginctl list-sessions --no-legend --no-pager) || { echo "Cannot inspect active user sessions." >&2; exit 1; }
[[ -z $sessions ]] || { echo "Log out of all sessions before removing the shared session agent." >&2; exit 1; }
rm -f -- "$WANT" "$UNIT" "$CODE_DIR/surface-lid-display" "$CODE_DIR/$MARKER"
rmdir -- "$CODE_DIR" 2>/dev/null || true
echo "Lid Display module removed. Per-user settings were untouched."
