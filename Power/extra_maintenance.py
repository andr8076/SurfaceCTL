"""User-owned Flatpak, AUR and Steam maintenance."""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from configuration import load
from backend import power, locked, owns_active_local_session

STATE = Path(os.environ.get("XDG_STATE_HOME", str(Path.home()/".local/state"))) / "surfacectl-power" / "extra-maintenance.json"
UNIT = "surfacectl-extra-maintenance.service"
KEYS = {"aur":"maintenance_aur", "flatpak":"maintenance_flatpak", "steam":"maintenance_steam"}
AUR_UNIT = "surfacectl-aur-maintenance.service"
AUR_STATUS = Path("/var/lib/surfacectl-power/aur.json")
AUR_INSTALLED = Path("/etc/systemd/system") / AUR_UNIT

def available(kind):
    if kind == "aur":
        return AUR_INSTALLED.is_file() and all(shutil.which(x) for x in ("git","makepkg","vercmp"))
    return shutil.which({"flatpak":"flatpak", "steam":"steam"}[kind]) is not None

def read_status():
    try:
        data = json.loads(STATE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def write_status(data):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".extra-", dir=STATE.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, STATE)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def due(kind, settings, history, now):
    if not settings.get(KEYS[kind], False) or not available(kind):
        return False
    entry = history.get(kind, {})
    if not isinstance(entry, dict):
        return True
    stamp = entry.get("finished")
    interval = 3600 if entry.get("result") in ("failed", "skipped", "running", "deferred", "review") else settings["maintenance_interval_hours"] * 3600
    return entry.get("result")=="review" or not isinstance(stamp,(int,float)) or not 0 <= now-stamp < interval

def state_of_unit():
    try:
        p = subprocess.run(["systemctl","--user","show",UNIT,"-p","LoadState","-p","ActiveState"],
                           capture_output=True,text=True,timeout=5)
        return dict(x.split("=",1) for x in p.stdout.splitlines() if "=" in x)
    except (OSError, subprocess.SubprocessError):
        return {}

def evaluate(settings):
    if not any(settings.get(k) and available(kind) for kind,k in KEYS.items()):
        return "ready", "No additional maintenance selected"
    info = state_of_unit()
    if info.get("LoadState") != "loaded":
        return "blocked", "Additional maintenance service unavailable"
    if info.get("ActiveState") in ("active","activating","deactivating","reloading"):
        return "running", "Application / Steam maintenance in progress"
    if info.get("ActiveState") not in ("inactive","failed"):
        return "blocked", "Cannot verify additional maintenance service"
    history = read_status()
    if any(due(kind,settings,history,time.time()) for kind in KEYS):
        return "due", "Additional maintenance due"
    return "ready", "Additional maintenance checked"

def request():
    try:
        p = subprocess.run(["systemctl","--user","--no-block","start",UNIT],capture_output=True,text=True,timeout=10)
        return p.returncode == 0, p.stderr.strip() or "Additional maintenance requested"
    except (OSError,subprocess.SubprocessError) as exc:
        return False, str(exc)

def eligible():
    s=load()
    return (owns_active_local_session() and s["enabled"] and s["maintenance_enabled"]
            and power()[0] is True and locked() is True)

def execute(args, timeout=1800):
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)

def update_aur():
    if not eligible() or not load().get("maintenance_aur"):
        return "deferred", "Charging / locked-session requirement no longer met", []
    started=time.time()
    # The fixed root service performs its own prerequisite and package checks.
    # No password prompt, no sudo access and no user-supplied install paths.
    p=execute(["/usr/bin/systemctl","--no-ask-password","start",AUR_UNIT],6600)
    try:
        data=json.loads(AUR_STATUS.read_text())
        if not isinstance(data,dict):
            raise ValueError("Invalid AUR status")
        stamp=data.get("started")
        if not isinstance(stamp,(int,float)) or stamp<started-2:
            raise ValueError("No current AUR maintenance result")
        packages=data.get("packages",[])
        if not isinstance(packages,list):
            raise ValueError("Invalid AUR package results")
        if p.returncode==0 and data.get("result")=="success":
            return "success",str(data.get("message","AUR updates completed")),packages
        return "failed",str(data.get("message") or p.stderr.strip() or "AUR update failed"),packages
    except (OSError,ValueError) as exc:
        return "failed",p.stderr.strip()[-500:] or str(exc),[]

def update_flatpak():
    messages=[]
    errors=[]
    for scope in ("--user","--system"):
        if not eligible():
            errors.append(f"{scope}: charging/lock requirement no longer met")
            break
        p=execute(["/usr/bin/flatpak","list",scope,"--columns=ref"])
        if p.returncode:
            errors.append(f"{scope}: could not list installations")
            continue
        if not p.stdout.strip():
            messages.append(f"{scope}: no installed refs")
            continue
        p=execute(["/usr/bin/flatpak","update",scope,"--noninteractive"])
        if p.returncode:
            errors.append(f"{scope}: {p.stderr.strip()[-350:] or 'update failed'}")
        else:
            messages.append(f"{scope}: updates completed")
    return ("failed" if errors else "success", "; ".join(messages+errors), [])

def steam_gate(settings, history, official, now):
    """Steam is last priority. Failed, pending or stale higher-priority checks defer it."""
    interval=settings["maintenance_interval_hours"]*3600
    stamp=official.get("last_success")
    if official.get("result")!="success" or not isinstance(stamp,(int,float)) or not 0 <= now-stamp < interval:
        return "Waiting for successful Arch repository maintenance"
    for kind in ("flatpak","aur"):
        if not settings.get(KEYS[kind],False):
            continue
        if not available(kind):
            return f"Waiting for {kind} backend"
        entry=history.get(kind,{})
        stamp=entry.get("finished")
        if entry.get("result")!="success" or not isinstance(stamp,(int,float)) or not 0 <= now-stamp < interval:
            return f"Waiting for successful {'AUR' if kind=='aur' else 'Flatpak'} maintenance"
    return None

def main():
    if os.geteuid()==0:
        raise SystemExit("Additional maintenance runs as the desktop user")
    settings=load()
    history=read_status()
    for kind, task in (("aur",update_aur),("flatpak",update_flatpak)):
        if not due(kind,settings,history,time.time()):
            continue
        if not eligible():
            return
        started=time.time()
        history[kind]={"result":"running","message":"Running","finished":started}
        write_status(history)
        try:
            result,message,packages=task()
        except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
            result,message,packages="failed",str(exc)[-500:],[]
        history[kind]={"result":result,"message":message,"finished":time.time(),"packages":packages}
        write_status(history)
        print(f"{kind}: {result}: {message}",flush=True)
    settings=load()
    if not due("steam",settings,history,time.time()) or not eligible():
        return
    from maintenance_client import read_status as official_status
    reason=steam_gate(settings,history,official_status(),time.time())
    if reason:
        history["steam"]={"result":"deferred","message":reason,"finished":time.time(),"packages":[]}
        write_status(history)
        print(f"steam: deferred: {reason}",flush=True)
        return
    def report(message):
        history["steam"]={"result":"running","message":message,"finished":time.time(),"packages":[]}
        write_status(history)
        print(f"steam: {message}",flush=True)
    def steam_eligible():
        return eligible() and load().get("maintenance_steam",False)
    try:
        from steam_maintenance import update
        result,message,packages=update(steam_eligible,report)
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
        result,message,packages="failed",str(exc)[-500:],[]
    history["steam"]={"result":result,"message":message,"finished":time.time(),"packages":packages}
    write_status(history)
    print(f"steam: {result}: {message}",flush=True)


if __name__=="__main__":
    main()
