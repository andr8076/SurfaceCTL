#!/usr/bin/env bash
# Apply only to the reviewed upstream applet; preserve existing user customizations.
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo "Run as your desktop user." >&2; exit 1; }
[[ $# -le 1 && ${1:-} != --help ]] || { echo "Usage: apply.sh [--check]"; exit 2; }
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
target=${XDG_DATA_HOME:-$HOME/.local/share}/plasma/plasmoids/KdeControlStation
python3 - "$target/metadata.json" <<'PY'
import json,sys
m=json.load(open(sys.argv[1]))["KPlugin"]
if m["Id"]!="KdeControlStation" or m["Version"]!="2.8.0":
    raise SystemExit("Unreviewed applet version; inspect the upstream changes instead of forcing the patch.")
PY
patchfile=$src/plasma6-compat.patch
if git -C "$target" apply --reverse --check "$patchfile" >/dev/null 2>&1; then
    echo "Control Station compatibility patch already applied."
    exit 0
fi
git -C "$target" apply --check "$patchfile"
if [[ ${1:-} == --check ]]; then exit 0; fi
[[ $# == 0 ]] || exit 2
backup=${XDG_STATE_HOME:-$HOME/.local/state}/surfacectl/control-station-backups/$(date +%Y%m%d-%H%M%S)
mkdir -p "$backup"
cp -a "$target" "$backup/"
git -C "$target" apply "$patchfile"
echo "Control Station patch applied. Backup: $backup/KdeControlStation"
echo "Plasma will load the revised files at the next login."
