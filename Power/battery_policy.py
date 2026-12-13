"""Nonprivileged policy and on-demand requests. No raw controller access."""
import json
import subprocess
import time
from pathlib import Path
from backend import run
from battery_limits import limits

MODES = {"default":"Default (Microsoft)", "balanced":"Balanced",
         "automatic":"Automatic"}
ROOT = Path("/run/surfacectl-battery")
INSTALLED = Path("/etc/systemd/system/surfacectl-battery@.service")
GPU = Path("/sys/bus/pci/devices/0000:02:00.0/power/runtime_status")

def status():
    try:
        v = json.loads((ROOT/"status.json").read_text())
        return v if isinstance(v,dict) else {}
    except (OSError,ValueError):
        return {}

def attached():
    args = ("busctl","--system","get-property","org.surface.dtx","/org/surface/dtx","org.surface.dtx")
    properties = (run(*args,"Base","LatchStatus","DeviceMode") or "").splitlines()
    return (len(properties)==3 and properties[0].startswith('(ssy) "attached" ')
            and properties[1:] == ['s "closed"', 's "laptop"'])

def decide(mode, ac, batteries, ready, previous=None, gpu_active=False, settings=None):
    if mode in ("default", "detach"):
        # Legacy detach values also release the override safely.
        return "release","Microsoft default"
    if not ready or ac is not False:
        return "release","Detached, charging or unavailable"
    by_id = {b["id"]:b for b in batteries}
    caps = [by_id.get(n,{}).get("capacity") for n in ("BAT1","BAT2")]
    if any(type(x) is not int or not 0 <= x <= 100 for x in caps):
        return "release","Battery data unavailable"
    tablet,base = caps
    # Both native override modes count as active for the same hysteresis.
    tablet_floor,base_floor=limits(settings,active=previous in ("balance","preserve"))
    if tablet < tablet_floor or base < base_floor:
        return "release",f"Below configured discharge range (tablet {tablet_floor}%, keyboard {base_floor}%)"
    if mode == "automatic" and not gpu_active:
        if tablet < base - (5 if previous == "balance" else 2):
            return "preserve","Tablet reserve"
    return "balance","Firmware balancing"

class BatteryPolicy:
    def __init__(self):
        self.last_request = 0
        self.last_target = None
        self.attempts = 0
        self.message = "Administrator setup required"

    def sync(self, settings, ac, batteries):
        if not INSTALLED.is_file():
            return
        current = status()
        mode = settings["battery_mode"]
        if mode == "default" and not current.get("managed"):
            self.last_target = None
            self.attempts = 0
            self.message = "Microsoft default (unmanaged)"
            return
        try:
            gpu_active = GPU.read_text().strip() == "active"
        except OSError:
            gpu_active = False
        previous = {1:"balance",2:"preserve"}.get(current.get("preference")) if current.get("managed") and current.get("verified") else None
        target, self.message = decide(mode,ac,batteries,attached(),previous,gpu_active,settings)
        if target == "release" and not current.get("managed"):
            self.last_target = None
            self.attempts = 0
            return
        if current.get("sleeping"):
            self.last_target = None
            self.attempts = 0
            return
        now = time.monotonic()
        desired = {"balance":1,"preserve":2,"release":2}[target]
        matched = current.get("verified") is True and current.get("preference") == desired
        if target == "release":
            matched = matched and not current.get("managed")
        else:
            matched = matched and current.get("managed")
        # A queued systemctl start is not proof that the helper succeeded.
        # Back off on unverified requests; never delay a new safety release.
        changed = target != self.last_target
        if changed or matched:
            self.attempts = 0
        if not changed:
            if matched:
                interval = 60
            elif target == "release":
                interval = min(30, 5 * 2 ** min(max(self.attempts - 1, 0), 3))
            else:
                interval = min(300, 30 * 2 ** min(max(self.attempts - 1, 0), 4))
            if now - self.last_request < interval:
                return
        elif target != "release" and self.last_target is not None and now - self.last_request < 5:
            return
        self.last_request=now
        self.last_target=target
        self.attempts += 1
        try:
            p = subprocess.run(["/usr/bin/systemctl","--no-ask-password","--no-block","start",
                                f"surfacectl-battery@{target}.service"],capture_output=True,text=True,timeout=3)
            if p.returncode:
                self.message = "Battery helper unavailable: "+p.stderr.strip()
        except (OSError,subprocess.SubprocessError) as e:
            self.message = "Battery helper unavailable: "+str(e)

def describe(settings, ac=None, batteries=None):
    if not INSTALLED.is_file():
        return "Administrator setup required"
    s=status()
    mode=MODES.get(settings.get("battery_mode"),"Default")
    if s.get("sleeping"):
        return mode+" · "+("paused for sleep" if s.get("verified") else str(s.get("message","Sleep transition pending")))
    if settings.get("battery_mode") == "default" and not s.get("managed"):
        return mode+" · unmanaged"
    if s.get("verified") is not True:
        return mode+" · "+str(s.get("message","No verified controller status"))
    if not s.get("managed"):
        if ac is True:
            return mode+" · charger connected"
        if batteries is not None:
            caps={b["id"]:b.get("capacity") for b in batteries}
            t,b=limits(settings)
            if any(type(caps.get(k)) is not int or not 0<=caps[k]<=100 for k in ("BAT1","BAT2")):
                return mode+" · waiting for battery readings"
            if caps["BAT1"]<t or caps["BAT2"]<b:
                return mode+f" · waiting for tablet {t}%, keyboard {b}%"
        return mode+" · firmware default"
    actual={1:"Balancing",2:"Tablet preservation"}.get(s.get("preference"),"Unknown")
    return mode+" · "+actual
