#!/usr/bin/env bash
# Install the hardware-specific RTD3 transaction guard, separately from GPU UI.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run as administrator"; exit 1; }
[[ $# == 0 ]] || exit 2
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
gpu=/usr/lib/surfacectl/gpu
manifest=$gpu/.content.sha256
widget=/usr/share/plasma/plasmoids/com.surface8076.gpucontrol/contents/ui/main.qml
pre=/etc/pacman.d/hooks/05-surface-gpu-safe-update.hook
post=/etc/pacman.d/hooks/zzzz-surface-gpu-verify-update.hook
helper=/usr/local/libexec/surface-gpu-update-policy
[[ -x /usr/local/libexec/surface-gpu-disarm-update && -f $pre && -f $manifest ]]
[[ $(uname -r) == 7.3.6-arch1-1-surface ]]
mountpoint -q /boot
[[ ! -e /var/lib/pacman/db.lck ]]
for unit in surfacectl-maintenance.service surfacectl-aur-maintenance.service; do
    if systemctl is-active --quiet "$unit"; then echo "$unit busy"; exit 1; fi
done
(cd / && sha256sum --status -c "$manifest")
backup=/var/lib/surfacectl/gpu-policy-install-$(date +%Y%m%d-%H%M%S)
install -d -m0700 "$backup"
for path in "$pre" "$post" "$helper" "$gpu/surface-gpu-control" "$widget" "$manifest"; do
    if [[ -e "$path" ]]; then cp -a --parents "$path" "$backup"; fi
done
install -m0755 "$src/surface-gpu-update-policy.py" "$helper"
install -m0644 "$src/05-surface-gpu-safe-update.hook" "$pre"
install -m0644 "$src/zzzz-surface-gpu-verify-update.hook" "$post"
install -m0755 "$src/../bin/surface-gpu-control" "$gpu/surface-gpu-control"
install -m0644 "$src/../plasmoid/contents/ui/main.qml" "$widget"
# Preserve the existing GPU module manifest's scope.
python3 - "$manifest" "$gpu/surface-gpu-control" "$widget" <<'PY'
import hashlib,sys
from pathlib import Path
p=Path(sys.argv[1])
updated={x.lstrip("/"):hashlib.sha256(Path(x).read_bytes()).hexdigest() for x in sys.argv[2:]}
rows=p.read_text().splitlines()
seen=set()
for i,row in enumerate(rows):
    digest,name=row.split("  ",1)
    if name in updated:
        rows[i]=updated[name]+"  "+name
        seen.add(name)
assert seen==set(updated)
p.write_text("\n".join(rows)+"\n")
PY
(cd / && sha256sum --status -c "$manifest")
echo "GPU update policy installed; original files: $backup"
echo "Use '$helper arm' only after a validated RTD3 boot with the GPU in D3cold."
