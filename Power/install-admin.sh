#!/usr/bin/env bash
# One-time system integration; explicit administrator invocation only.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo and your account name"; exit 1; }
owner="${1:-}"
[[ $# -eq 1 && "$owner" =~ ^[a-z_][a-z0-9_-]*$ && "$owner" != root ]] || { echo "Usage: sudo $0 username"; exit 2; }
id "$owner" >/dev/null
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if systemctl is-active --quiet surfacectl-maintenance.service; then echo "Maintenance running; try again once it completes"; exit 1; fi
# Read only the validated timer value from the owner's config (or the legacy
# checkout setting); never copy a writable user file into /etc.
timer="$(/usr/bin/python3 -I - "$owner" <<'PY'
import json
import pwd
import sys
from pathlib import Path

home = Path(pwd.getpwnam(sys.argv[1]).pw_dir)
candidates = (
    home / ".config" / "surfacectl" / "power.json",
    home / "Projects" / "SurfaceCTL" / "Power" / "settings.json",
)
value = 30
for path in candidates:
    try:
        data = json.loads(path.read_text())
        if isinstance(data, dict) and "unplug_delay_minutes" in data:
            value = data["unplug_delay_minutes"]
            break
    except (OSError, ValueError):
        continue
assert type(value) is int and 1 <= value <= 1440
print(value)
PY
)"
install -Dm755 admin/surfacectl-sleep-config /usr/local/libexec/surfacectl-sleep-config
install -Dm644 admin/org.surfacectl.power.sleep-config.policy /usr/share/polkit-1/actions/org.surfacectl.power.sleep-config.policy
install -Dm644 maintenance/surfacectl-maintenance.service /etc/systemd/system/surfacectl-maintenance.service
install -Dm644 maintenance/80-surface-background-priority.conf /etc/systemd/system/surfacectl-maintenance.service.d/80-surface-background-priority.conf
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
sed "s/@SURFACECTL_OWNER@/$owner/g" maintenance/root_worker.py > "$tmp/root_worker.py"
sed "s/@SURFACECTL_OWNER@/$owner/g" maintenance/49-surfacectl-maintenance.rules > "$tmp/maintenance.rules"
install -Dm755 "$tmp/root_worker.py" /usr/local/libexec/surfacectl-maintenance.py
install -Dm644 "$tmp/maintenance.rules" /etc/polkit-1/rules.d/49-surfacectl-maintenance.rules
/usr/local/libexec/surfacectl-sleep-config "$timer"
systemctl daemon-reload
echo "Administrator integration installed for $owner."
