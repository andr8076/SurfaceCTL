"""Keyboard-base battery reserve; never wake, unbind or reset the GPU."""
import sys
import re
import subprocess
from pathlib import Path
from configuration import load
from backend import run

POWER = Path("/sys/class/power_supply")
GPU = Path("/sys/bus/pci/devices/0000:02:00.0")

def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None

def integer(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return None

def evaluate(settings, ac, capacity, present=True, status=None):
    if not settings["gpu_reserve_enabled"]:
        return "disabled"
    if present is False:
        return "detached"
    # AC is not sufficient if the base is still discharging under load.
    if ac is True and status in ("Charging", "Full", "Not charging", "Pending charge"):
        return "ac"
    if capacity is None or not 0 <= capacity <= 100 or ac is None:
        return "unknown"
    if capacity <= settings["gpu_critical_percent"]:
        return "critical"
    if capacity <= settings["gpu_block_percent"]:
        return "block"
    if capacity <= settings["gpu_urgent_percent"]:
        return "urgent"
    if capacity <= settings["gpu_warn_percent"]:
        return "warning"
    return "normal"

BLOCKED = {"critical", "block", "unknown"}

def attachment():
    """DTX Base reports physical attachment, even in reversed/tablet mode."""
    value = run("busctl", "--system", "get-property", "org.surface.dtx",
                "/org/surface/dtx", "org.surface.dtx", "Base")
    match = re.match(r'^\(ssy\) "(attached|detached)" ', value or "")
    if match:
        return match.group(1)
    # Only infer absence if neither the base battery nor the NVIDIA PCI device
    # is present. If the GPU is still visible, keep its launch guard fail-closed.
    present = read(POWER / "BAT2/present")
    if present in (None, "0") and not GPU.exists():
        return "detached"
    return "unknown"

def from_snapshot(settings, ac, batteries, base_state=None):
    state = attachment() if base_state is None else base_state
    if state == "detached":
        return evaluate(settings, ac, None, False)
    base = next((b for b in batteries if b["id"] == "BAT2"), None)
    if base is None:
        return evaluate(settings, ac, None, True)
    return evaluate(settings, ac, base.get("capacity"), True, base.get("status"))

def live_state():
    settings = load()
    base = POWER / "BAT2"
    state = attachment()
    adapters = [read(p / "online") for p in POWER.glob("*") if read(p / "type") == "Mains"]
    ac = True if "1" in adapters else False if adapters and all(x == "0" for x in adapters) else None
    return evaluate(settings, ac, integer(read(base / "capacity")),
                    state != "detached", read(base / "status"))

class ReserveNotifications:
    """Warn once per stable state; do not alert during transient detach reads."""
    def __init__(self):
        self.stage = None
        self.since = 0
        self.sent = False

    def update(self, stage, now):
        if stage != self.stage:
            self.stage, self.since, self.sent = stage, now, False
        if self.sent or stage not in ("warning", "urgent", "block", "critical", "unknown"):
            return False
        if stage == "unknown" and now-self.since < 20:
            return False
        self.sent = True
        return True

def describe(stage, capacity=None):
    prefix = f"Keyboard battery: {capacity}%." if capacity is not None else "Keyboard battery."
    return {
        "disabled": "GPU reserve disabled",
        "detached": "Keyboard detached · NVIDIA protection paused",
        "ac": "External power available",
        "normal": "GPU reserve available",
        "unknown": "Cannot verify keyboard battery or external power; new NVIDIA launches restricted.",
        "warning": prefix + " Connect the charger before gaming.",
        "urgent": prefix + " GPU power may be lost soon. Save your game and connect the charger.",
        "block": prefix + " New NVIDIA launches are restricted. Save your game and connect the charger.",
        "critical": prefix + " Critical: save and close NVIDIA applications now, or connect the charger immediately.",
    }[stage]

def notify(stage, capacity=None):
    try:
        subprocess.run(["notify-send", "--app-name=SurfaceCTL",
                        "--icon=battery-caution", "--urgency=" + ("critical" if stage in ("block", "critical", "unknown") else "normal"),
                        "--expire-time=8000", "Keyboard battery reserve", describe(stage, capacity)],
                       timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        pass

if __name__ == "__main__":
    from gpu_fault import unavailable
    if unavailable():
        sys.exit(1)
    try:
        stage = live_state()
    except (OSError, ValueError):
        stage = "unknown"
    if stage in BLOCKED or stage == "detached":
        if stage != "detached":
            notify(stage)
        sys.exit(1)
    sys.exit(0)
