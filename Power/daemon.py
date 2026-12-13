"""SurfaceCTL Power's non-privileged, inhibitor-aware background service."""
import json
import os
import subprocess
import time
from pathlib import Path
from dataclasses import asdict
from backend import snapshot, run, locked, owns_active_local_session
from configuration import load
from policy import PowerPolicy, inactive
from maintenance_client import evaluate as maintenance_evaluate, request as maintenance_request
import extra_maintenance as extra
import gpu_reserve
import gpu_fault
from hwp_profile import HwpProfile
from battery_policy import BatteryPolicy
from cache_controller import CacheController
from charge_profile import ChargeProfile

BASE = Path(__file__).resolve().parent
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "surfacectl-power"
METHODS = {"hibernate": "Hibernate", "suspend": "Suspend",
           "suspend_then_hibernate": "SuspendThenHibernate"}

def logind(*args):
    return run("busctl", "--json=short", "call", "org.freedesktop.login1",
               "/org/freedesktop/login1", "org.freedesktop.login1.Manager", *args)

def blockers():
    try:
        records = json.loads(logind("ListInhibitors"))["data"][0]
        names = [f"{r[1]}: {r[2]}" for r in records
                 if "sleep" in r[0].split(":") and r[3] in ("block", "block-weak")]
    except (TypeError, ValueError, KeyError, IndexError):
        return ["Could not verify system sleep inhibitors"]
    kde = run("qdbus6", "org.kde.Solid.PowerManagement",
              "/org/kde/Solid/PowerManagement/PolicyAgent",
              "org.kde.Solid.PowerManagement.PolicyAgent.HasInhibition", "1")
    if kde != "false":
        named = []
        if kde == "true":
            raw = run("busctl", "--user", "--json=short", "get-property",
                      "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/PolicyAgent",
                      "org.kde.Solid.PowerManagement.PolicyAgent", "ActiveInhibitions")
            try:
                for kind, app, reason, mode, cookie in json.loads(raw)["data"]:
                    if kind == "sleep" and mode in ("block", "block-weak"):
                        label = "KDE Keep Awake" if app == "org.kde.plasmashell" and "battery applet" in reason else app
                        named.append(f"{label}: {reason}")
            except (TypeError, ValueError, KeyError):
                pass
        names.extend(named or ["KDE sleep inhibition active or unavailable"])
    if Path("/var/lib/pacman/db.lck").exists():
        names.append("Package manager is busy")
    return list(dict.fromkeys(names))

def own_session():
    return owns_active_local_session()

def sleep_config_matches(minutes):
    # Refuse to use unverified system-wide settings; inspect effective values.
    raw = run("systemd-analyze", "cat-config", "systemd/sleep.conf")
    if not raw:
        return False
    section, values = "", {}
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif section == "Sleep" and line and not line.startswith(("#", ";")) and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return (values.get("HibernateOnACPower") == "no" and
            values.get("HibernateDelaySec") == f"{minutes}min")

def write_status(s, batteries, d, state, detail, reasons=None, charging_profile=None):
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    data = dict(pid=os.getpid(), updated=time.clock_gettime(time.CLOCK_BOOTTIME),
                power=asdict(s), batteries=batteries, decision=asdict(d),
                state=state, detail=detail, blockers=reasons if reasons is not None else [],
                charging_profile=charging_profile)
    tmp = RUNTIME / "status.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(RUNTIME / "status.json")

def main():
    policy = PowerPolicy(load())
    hwp = HwpProfile()
    battery_policy = BatteryPolicy()
    cache = CacheController()
    charge_profile = ChargeProfile()
    retry_after = 0
    maintenance_retry = 0
    extra_retry = 0
    last_message = None
    last_gpu_stage = None
    gpu_notifications = gpu_reserve.ReserveNotifications()
    fault_notifications = gpu_fault.Notifications()
    while True:
        try:
            active_session = own_session()
            settings = load()
            policy.settings = settings
            s, batteries = snapshot()
            base_state = gpu_reserve.attachment()
            gpu_stage = gpu_reserve.from_snapshot(settings, s.ac, batteries, base_state)
            if active_session:
                battery_policy.sync(settings, s.ac, batteries)
                charge_profile.sync(settings, s.ac, batteries, base_state)
                hwp.sync()
                fault_notifications.update()
                if gpu_notifications.update(gpu_stage, time.monotonic()):
                    base = next((b for b in batteries if b["id"] == "BAT2"), {})
                    gpu_reserve.notify(gpu_stage, base.get("capacity"))
            if gpu_stage != last_gpu_stage:
                print(f"GPU reserve: {gpu_stage}", flush=True)
                last_gpu_stage = gpu_stage
            d = policy.evaluate(s)
            state, detail = "monitoring", d.reason
            if not active_session:
                state, detail = "standby", "Machine controls are reserved for the active local desktop session"
            reasons = blockers()
            if active_session:
                try:
                    cache.tick(settings,s,d,reasons)
                except Exception as exc:
                    print(f"Cache scheduling error: {exc}",flush=True)
            if d.action not in ("none", "wait"):
                needs_maintenance = d.action.startswith("maintenance_then_")
                action = d.action.removeprefix("maintenance_then_")
                if not own_session():
                    state, detail = "blocked", "No active session owned by this user"
                elif action == "suspend_then_hibernate" and not sleep_config_matches(settings["unplug_delay_minutes"]):
                    state, detail = "blocked", "System sleep configuration needs administrator setup"
                elif s.now < retry_after:
                    state, detail = "waiting", "Waiting before retrying power action"
                else:
                    if reasons:
                        state, detail = "blocked", "; ".join(reasons)
                    else:
                        # Recheck lock, power and settings immediately before the action.
                        fresh, _ = snapshot()
                        if not inactive(fresh, settings) or fresh.ac != s.ac or not own_session() or load() != settings:
                            state, detail = "waiting", "Session or policy changed"
                        elif fresh.locked is not True:
                            # Never leave the resumed machine or the root updater unlocked.
                            # Only request locking once the inactivity timeout has elapsed.
                            result = subprocess.run(["loginctl", "lock-session", run("loginctl", "show-seat", "seat0", "-p", "ActiveSession", "--value") or ""],
                                capture_output=True, text=True, timeout=5)
                            state, detail = "waiting", "Locking session before automatic power action" if result.returncode == 0 else "Could not lock session"
                            if result.returncode != 0:
                                retry_after = time.clock_gettime(time.CLOCK_BOOTTIME) + 60
                        else:
                            proceed = True
                            if needs_maintenance:
                                mstate, message = maintenance_evaluate(settings["maintenance_interval_hours"])
                                if mstate == "due" and s.now >= maintenance_retry:
                                    accepted, message = maintenance_request()
                                    maintenance_retry = time.clock_gettime(time.CLOCK_BOOTTIME) + (30 if accepted else 300)
                                    state, detail = ("maintenance" if accepted else "blocked"), message
                                    proceed = False
                                elif mstate == "ready" and s.now < maintenance_retry:
                                    state, detail = "waiting", "Maintenance finished; confirming service is idle"
                                    proceed = False
                                elif mstate != "ready":
                                    state, detail = "maintenance" if mstate in ("running", "due") else "blocked", message
                                    proceed = False
                            if proceed and needs_maintenance:
                                estate, emessage = extra.evaluate(settings)
                                if estate == "due" and s.now >= extra_retry:
                                    accepted, emessage = extra.request()
                                    extra_retry = time.clock_gettime(time.CLOCK_BOOTTIME) + (30 if accepted else 300)
                                    state, detail = "maintenance" if accepted else "blocked", emessage
                                    proceed = False
                                elif estate == "running":
                                    state, detail = "maintenance", emessage
                                    proceed = False
                                elif estate == "blocked" or (estate == "due" and s.now < extra_retry):
                                    # A failed extra stage must not indefinitely prevent sleep.
                                    print(f"Additional maintenance deferred: {emessage}", flush=True)
                                elif s.now < extra_retry:
                                    state, detail = "waiting", "Confirming additional maintenance has stopped"
                                    proceed = False
                            if proceed:
                                # Never rely on inhibitors captured before maintenance or session checks.
                                final_reasons = blockers()
                                if final_reasons:
                                    reasons = final_reasons
                                    state, detail = "blocked", "; ".join(reasons)
                                    proceed = False
                            if proceed:
                                state, detail = "requesting", action
                                write_status(s, batteries, d, state, detail, reasons, charge_profile.status)
                                print(f"Requesting {action} via logind", flush=True)
                                result = subprocess.run(["busctl", "--timeout=15s", "call",
                                    "org.freedesktop.login1", "/org/freedesktop/login1",
                                    "org.freedesktop.login1.Manager", METHODS[action], "b", "false"],
                                    capture_output=True, text=True, timeout=20)
                                state = "requested" if result.returncode == 0 else "blocked"
                                detail = "Request accepted by logind" if result.returncode == 0 else result.stderr.strip()
                                retry_after = time.clock_gettime(time.CLOCK_BOOTTIME) + 60
                                if result.returncode == 0:
                                    policy.locked_since = None
            if (state, detail) != last_message:
                print(f"{state}: {detail}", flush=True)
                last_message = (state, detail)
            write_status(s, batteries, d, state, detail, reasons, charge_profile.status)
            hwp.wait(settings["poll_seconds"])
        except Exception as exc:
            print(f"Monitoring error; no action taken: {exc}", flush=True)
            # Do not let the UI mistake the last successful observation for a live one.
            try:
                (RUNTIME / "status.json").unlink(missing_ok=True)
            except OSError:
                pass
            time.sleep(10)

if __name__ == "__main__":
    main()
