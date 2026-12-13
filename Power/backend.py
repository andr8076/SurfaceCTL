"""Read-only Linux hardware and logind adapter."""
import subprocess
import re
import time
from pathlib import Path
from policy import Snapshot

POWER = Path("/sys/class/power_supply")

def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None

def number(path):
    try:
        return int(read(path))
    except (ValueError, TypeError):
        return None

def run(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=2, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return None

def power():
    batteries, adapters = [], []
    for p in sorted(POWER.glob("*")):
        kind = read(p / "type")
        if kind == "Mains":
            adapters.append(number(p / "online"))
        elif kind == "Battery" and number(p / "present") != 0:
            batteries.append(dict(id=p.name, model=read(p / "model_name"),
                capacity=number(p / "capacity"), status=read(p / "status"),
                energy_full=number(p / "energy_full"),
                energy_now=number(p / "energy_now"),
                energy_full_design=number(p / "energy_full_design"),
                charge_limit=number(p / "charge_control_end_threshold")))
    ac = True if 1 in adapters else False if adapters and all(x == 0 for x in adapters) else None
    return ac, batteries

def active_local_session():
    sid = run("loginctl", "show-seat", "seat0", "-p", "ActiveSession", "--value")
    if not sid:
        return None
    values = {
        key: run("loginctl", "show-session", sid, "-p", key, "--value")
        for key in ("User", "Active", "Class", "Remote", "Seat")
    }
    try:
        uid = int(values["User"])
    except (TypeError, ValueError):
        return None
    if (values["Active"] != "yes" or values["Class"] != "user"
            or values["Remote"] != "no" or values["Seat"] != "seat0"):
        return None
    return {"id": sid, "uid": uid}

def owns_active_local_session():
    import os
    session = active_local_session()
    return session is not None and session["uid"] == os.getuid()

def locked():
    session = active_local_session()
    if session is None:
        return None
    value = run("loginctl", "show-session", session["id"], "-p", "LockedHint", "--value")
    return {"yes": True, "no": False}.get(value)

def capability(method):
    value = run("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                "org.freedesktop.login1.Manager", method)
    return value == 's "yes"'

def parse_dpms(value):
    """True only when every reported display is powered off."""
    if not value:
        return None
    modes = re.findall(r"^dpms mode for screen .+?:\s*(\w+)\s*$", value, re.MULTILINE | re.IGNORECASE)
    if not modes:
        return None
    modes = [m.lower() for m in modes]
    if "on" in modes:
        return False
    if all(m in ("off", "standby", "suspend") for m in modes):
        return True
    return None

def display_off():
    # Qt uses the KDE Wayland session inherited by the user service.
    return parse_dpms(run("kscreen-doctor", "--dpms", "show"))

def snapshot():
    ac, batteries = power()
    s = Snapshot(locked(), ac, time.clock_gettime(time.CLOCK_BOOTTIME),
                 capability("CanHibernate"), capability("CanSuspendThenHibernate"), capability("CanSuspend"), display_off())
    return s, batteries
