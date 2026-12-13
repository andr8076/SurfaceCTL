#!/usr/bin/env bash
# One-time system integration; explicit administrator invocation only.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo and your account name"; exit 1; }
owner="${1:-}"
[[ $# -eq 1 && "$owner" =~ ^[a-z_][a-z0-9_-]*$ && "$owner" != root ]] || { echo "Usage: sudo $0 username"; exit 2; }
id "$owner" >/dev/null
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if systemctl is-active --quiet surfacectl-maintenance.service; then echo "Maintenance running; try again once it completes"; exit 1; fi
# Reuse the validated fixed-purpose helper, never copy a writable user config into /etc.
timer="$(/usr/bin/python3 -I -c 'import json; from pathlib import Path; p=Path("settings.json"); v=json.loads(p.read_text()).get("unplug_delay_minutes",30) if p.exists() else 30; assert type(v) is int and 1 <= v <= 1440; print(v)')"
install -Dm755 admin/surfacectl-sleep-config /usr/local/libexec/surfacectl-sleep-config
install -Dm644 admin/org.surfacectl.power.sleep-config.policy /usr/share/polkit-1/actions/org.surfacectl.power.sleep-config.policy
install -Dm644 maintenance/surfacectl-maintenance.service /etc/systemd/system/surfacectl-maintenance.service
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
sed "s/@SURFACECTL_OWNER@/$owner/g" maintenance/root_worker.py > "$tmp/root_worker.py"
sed "s/@SURFACECTL_OWNER@/$owner/g" maintenance/49-surfacectl-maintenance.rules > "$tmp/maintenance.rules"
install -Dm755 "$tmp/root_worker.py" /usr/local/libexec/surfacectl-maintenance.py
install -Dm644 "$tmp/maintenance.rules" /etc/polkit-1/rules.d/49-surfacectl-maintenance.rules
/usr/local/libexec/surfacectl-sleep-config "$timer"
systemctl daemon-reload
echo "Administrator integration installed for $owner."
