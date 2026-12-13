#!/usr/bin/python3
"""Root-owned, argument-free synchronization of the kernel HWP flag."""
import subprocess
from pathlib import Path

HWP = Path("/sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost")
BUS = "org.freedesktop.UPower.PowerProfiles"
OBJECT = "/org/freedesktop/UPower/PowerProfiles"

def profile():
    p = subprocess.run(["/usr/bin/busctl", "--system", "--timeout=2s", "get-property",
                        BUS, OBJECT, BUS, "ActiveProfile"], capture_output=True,
                       text=True, timeout=3, check=True)
    values = {'s "power-saver"': "power-saver", 's "balanced"': "balanced",
              's "performance"': "performance"}
    if p.stdout.strip() not in values:
        raise ValueError("Unrecognized active profile")
    return values[p.stdout.strip()]

def apply(value):
    if HWP.read_text().strip() != value:
        HWP.write_text(value + "\n")
    if HWP.read_text().strip() != value:
        raise RuntimeError("HWP write verification failed")

def main():
    if not HWP.exists():
        return
    try:
        # Recheck after a write to handle a concurrent profile change.
        for _ in range(3):
            current = profile()
            value = "1" if current == "performance" else "0"
            apply(value)
            if profile() == current:
                print(f"HWP dynamic boost={value} ({current})")
                return
        raise RuntimeError("Power profile changed repeatedly")
    except Exception:
        apply("0")
        raise

if __name__ == "__main__":
    main()
