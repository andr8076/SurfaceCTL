"""Coordinate the fixed-purpose privileged maintenance unit."""
import json
import subprocess
import time
from pathlib import Path
UNIT = "surfacectl-maintenance.service"
STATE = Path("/var/lib/surfacectl-power/maintenance.json")

def read_status():
    try:
        data = json.loads(STATE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def unit_state():
    try:
        p = subprocess.run(["/usr/bin/systemctl", "show", UNIT, "-p", "LoadState", "-p", "ActiveState"],
                           capture_output=True, text=True, timeout=5)
        return dict(line.split("=", 1) for line in p.stdout.splitlines() if "=" in line)
    except (OSError, subprocess.SubprocessError):
        return {}

def decide(info, status, now, interval_hours=24):
    if info.get("LoadState") != "loaded":
        return "blocked", "Maintenance backend is not installed"
    if info.get("ActiveState") in ("activating", "active", "deactivating", "reloading"):
        return "running", "System maintenance in progress"
    if info.get("ActiveState") not in ("inactive", "failed"):
        return "blocked", "Cannot verify maintenance service state"
    if status.get("result") == "running":
        return "blocked", "Previous maintenance interrupted; inspect journal before retrying"
    if status.get("result") in ("failed", "skipped") and isinstance(status.get("finished"), (int, float)):
        if 0 <= now - status["finished"] < 3600:
            return "ready", "Maintenance did not complete; retry deferred for one hour"
    if isinstance(status.get("last_success"), (int, float)):
        if 0 <= now - status["last_success"] < interval_hours * 3600:
            return "ready", "Maintenance completed within configured interval"
    return "due", "System maintenance is due"

def evaluate(interval_hours=24):
    return decide(unit_state(), read_status(), time.time(), interval_hours)

def request():
    try:
        p = subprocess.run(["/usr/bin/systemctl", "--no-ask-password", "--no-block", "start", UNIT],
                           capture_output=True, text=True, timeout=10)
        return p.returncode == 0, (p.stderr.strip() or "Maintenance start requested")
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
