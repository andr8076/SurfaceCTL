"""Read-only UI and launch integration with root GPU recovery state."""
import json,subprocess
from pathlib import Path
ROOT=Path("/run/surface-gpu-recovery")
MARK=ROOT/"reboot-required"
def status():
    try:
        d=json.loads((ROOT/"status.json").read_text())
        if not isinstance(d,dict):return {}
    except (OSError,ValueError):d={}
    if MARK.exists():
        d["state"]="reboot-required"
        d.setdefault("detail","NVIDIA lost its PCIe connection. Save work and restart with the keyboard attached.")
    return d
def unavailable():
    return MARK.exists()
def detail():
    d=status()
    if d.get("state") in ("reboot-required","await-power","clients","missing","settling","repairing","repair-failed","unknown"):
        msg=d.get("detail","NVIDIA recovery pending")
        if d.get("clients"):msg+=" Affected: "+", ".join(d["clients"][:6])
        return msg
    return ""
class Notifications:
    def __init__(self):self.previous=None
    def update(self):
        d=status();s=d.get("state")
        # Never repeatedly notify while the same fault remains.
        key=(s,bool(d.get("clients"))) if s=="reboot-required" else s
        if key==self.previous:return
        old=self.previous;self.previous=key
        if s not in ("reboot-required","clients","repair-failed","await-power","missing") and not (s=="ready" and old in ("clients","await-power","missing","settling","repairing","repair-failed")):return
        msg=detail() or d.get("detail","NVIDIA available")
        try:subprocess.run(["notify-send","--app-name=SurfaceCTL","--icon=video-display","--urgency=normal","--expire-time=12000","NVIDIA recovery",msg],timeout=3,check=False)
        except (OSError,subprocess.SubprocessError):pass
