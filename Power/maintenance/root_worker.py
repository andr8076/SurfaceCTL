#!/usr/bin/python3
"""Fixed-command Arch maintenance worker. Install as root-owned."""
import grp
import json
import os
import pwd
import shutil
import subprocess
import time
from pathlib import Path
STATE = Path("/var/lib/surfacectl-power/maintenance.json")
POWER = Path("/sys/class/power_supply")

def read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return None

def command(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=5, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return None

def prerequisites():
    if not any(read(p/"type") == "Mains" and read(p/"online") == "1" for p in POWER.glob("*")):
        return "AC power required"
    session = command("/usr/bin/loginctl", "show-seat", "seat0", "-p", "ActiveSession", "--value")
    if not session:
        return "No active graphical session"
    raw = command("/usr/bin/loginctl", "show-session", session,
                  "-p", "User", "-p", "Active", "-p", "Class", "-p", "LockedHint",
                  "-p", "Remote", "-p", "Seat")
    values = dict(line.split("=", 1) for line in (raw or "").splitlines() if "=" in line)
    if any(values.get(key) != value for key, value in (
            ("Active", "yes"), ("Class", "user"), ("LockedHint", "yes"),
            ("Remote", "no"), ("Seat", "seat0"))):
        return "Active local session must be locked"
    try:
        account = pwd.getpwuid(int(values["User"]))
        wheel = grp.getgrnam("wheel").gr_gid
        if wheel not in os.getgrouplist(account.pw_name, account.pw_gid):
            return "Active session must belong to a wheel administrator"
    except (KeyError, ValueError, OSError):
        return "Could not verify active administrator"
    if Path("/var/lib/pacman/db.lck").exists():
        return "Package manager is busy"
    for path, minimum in [("/", 2*1024**3), ("/boot", 200*1024**2)]:
        if shutil.disk_usage(path).free < minimum:
            return "Insufficient free space on " + path
    return None

def status(result, message, previous, started):
    data = {"result": result, "message": message, "started": started,
            "finished": time.time() if result != "running" else None,
            "last_success": time.time() if result == "success" else previous.get("last_success")}
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data) + "\n")
    tmp.chmod(0o644)
    tmp.replace(STATE)

def main():
    if os.geteuid() != 0:
        raise SystemExit("Root installation required")
    STATE.parent.mkdir(mode=0o755, exist_ok=True)
    try:
        previous = json.loads(STATE.read_text())
        if not isinstance(previous, dict):
            previous = {}
    except (OSError, ValueError):
        previous = {}
    started = time.time()
    reason = prerequisites()
    if reason:
        status("skipped", reason, previous, started)
        return 0
    status("running", "Official repository full upgrade", previous, started)
    try:
        result = subprocess.run(["/usr/bin/pacman", "-Syu", "--noconfirm"],
                                stdin=subprocess.DEVNULL, check=False)
        if result.returncode:
            status("failed", f"pacman exited {result.returncode}; see system journal", previous, started)
            return result.returncode
        status("success", "Official repository upgrade completed", previous, started)
        return 0
    except OSError as exc:
        status("failed", str(exc), previous, started)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
