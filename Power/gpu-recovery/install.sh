#!/usr/bin/env bash
set -eEuo pipefail
rc=0
trap 'rc=$?; echo "Recovery installation failed at line $LINENO (exit $rc)" >&2; exit "$rc"' ERR
[[ $EUID -eq 0 ]] || { echo 'Run with sudo'; exit 1; }
[[ $(cat /sys/class/dmi/id/product_sku) == Surface_Book_3_1899 ]] || { echo "Unsupported Surface model" >&2; exit 1; }
cd -- "$(dirname -- "$0")"
python3 -B -c 'compile(open("worker.py").read(),"worker.py","exec")'
echo "Preflight passed; preparing backup"
backup=$(mktemp -d /var/backups/surface-gpu-recovery.XXXXXX)
echo "Backup: $backup"
for f in /usr/local/libexec/surface-gpu-recovery.py /etc/systemd/system/surface-gpu-recovery.service /etc/systemd/system/surface-gpu-recovery.timer /etc/systemd/system/surface-gpu-node-repair.service.d/90-recovery.conf /etc/surface-dtx/detach.sh /usr/local/libexec/surface-gpu-ensure-nodes; do
    if [[ -f $f ]]; then cp -a --parents "$f" "$backup"; fi
done
# Serialize with DTX / existing graphics access controls.
exec 9>/run/surface-dtx-gpu.lock
flock -w 10 9
python3 -B - <<'PY'
from pathlib import Path
import os,subprocess
def change(path,needle,replacement):
    p=Path(path);s=p.read_text()
    if replacement in s:return
    if s.count(needle)!=1:raise SystemExit("Unexpected existing file: "+path)
    tmp=p.with_name(p.name+".recovery-new")
    tmp.write_text(s.replace(needle,replacement,1));tmp.chmod(p.stat().st_mode&0o777)
    subprocess.run(["/bin/sh" if path.endswith("detach.sh") else "/bin/bash","-n",str(tmp)],check=True)
    os.replace(tmp,p)
change("/etc/surface-dtx/detach.sh","restore() {\n","restore() {\n    [ ! -e /run/surface-gpu-recovery/reboot-required ] || return 1\n")
change("/usr/local/libexec/surface-gpu-ensure-nodes","    [[ ! -e /run/surface-gpu-blocked &&\n","    [[ ! -e /run/surface-gpu-recovery/reboot-required &&\n       ! -e /run/surface-gpu-blocked &&\n")
PY
install -m 755 worker.py /usr/local/libexec/surface-gpu-recovery.py
install -m 644 surface-gpu-recovery.service surface-gpu-recovery.timer /etc/systemd/system/
install -d -m 755 /etc/systemd/system/surface-gpu-node-repair.service.d
printf '[Unit]\nConditionPathExists=!/run/surface-gpu-recovery/reboot-required\n' > /etc/systemd/system/surface-gpu-node-repair.service.d/90-recovery.conf
flock -u 9
echo "Verifying installed recovery units"
systemd-analyze verify /etc/systemd/system/surface-gpu-recovery.service /etc/systemd/system/surface-gpu-recovery.timer
systemctl daemon-reload
systemctl enable --now surface-gpu-recovery.timer
systemctl start surface-gpu-recovery.service
echo "Backup: $backup"
cat /run/surface-gpu-recovery/status.json
