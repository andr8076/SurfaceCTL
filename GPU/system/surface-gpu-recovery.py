#!/usr/bin/python3
"""Conservative Surface Book 3 NVIDIA hotplug recovery, run by a root timer."""
import fcntl, json, os, re, stat, subprocess, time
from pathlib import Path
ROOT=Path("/run/surface-gpu-recovery")
GPU=Path("/sys/bus/pci/devices/0000:02:00.0")
BRIDGE=Path("/sys/bus/pci/devices/0000:00:1d.4")
POWER=Path("/sys/class/power_supply")
MARK=ROOT/"reboot-required"
NODES=tuple(Path("/dev")/n for n in ("nvidia0","nvidiactl","nvidia-modeset","nvidia-uvm","nvidia-uvm-tools"))
FAULT=r"NVRM: Xid \(PCI:0000:02:00(?:\.0)?\): (79,|154,.*(OS Reboot|Node Reboot Required))"
def read(p):
    try:return p.read_text().strip()
    except OSError:return None
def call(*args,timeout=5):
    return subprocess.run(args,capture_output=True,text=True,timeout=timeout)
def prior():
    try:return json.loads((ROOT/"status.json").read_text())
    except (OSError,ValueError):return {}
def publish(state,detail,clients=(),**extra):
    old=prior()
    data=dict(state=state,detail=detail,clients=list(clients),updated=time.clock_gettime(time.CLOCK_BOOTTIME),**extra)
    tmp=ROOT/"status.new";tmp.write_text(json.dumps(data)+"\n");tmp.chmod(0o644);tmp.replace(ROOT/"status.json")
    if old.get("state")!=state or old.get("detail")!=detail:print(state,detail,flush=True)
def fault():
    if MARK.exists():return True
    p=call("/usr/bin/journalctl","-b","-k","--no-pager","-o","cat","-g",FAULT,"-n","4",timeout=8)
    # journalctl returns 1 for a successful grep with no matches.
    if p.returncode==1 and not p.stdout.strip() and not p.stderr.strip():
        check=call("/usr/bin/journalctl","-b","-k","--no-pager","-o","cat","-n","1")
        if check.returncode==0 and check.stdout.strip():return False
    if p.returncode!=0:raise RuntimeError("Cannot verify current-boot kernel fault history")
    if re.search(FAULT,p.stdout):
        MARK.write_text("NVIDIA bus loss or driver reboot requirement in this boot\n");MARK.chmod(0o644)
        return True
    return False
def attached():
    p=call("/usr/bin/busctl","--system","get-property","org.surface.dtx","/org/surface/dtx","org.surface.dtx","Base","LatchStatus","DeviceMode")
    lines=p.stdout.splitlines()
    if p.returncode or len(lines)!=3:return "unknown"
    if lines[0].startswith('(ssy) "detached" '):return "detached"
    if lines[0].startswith('(ssy) "attached" ') and lines[1:]==['s "closed"','s "laptop"']:return "attached"
    return "transition"
def driver():
    if not GPU.exists():return "missing"
    if read(GPU/"vendor")!="0x10de" or read(GPU/"device")!="0x1f36":return "unexpected"
    try:return (GPU/"driver").readlink().name
    except FileNotFoundError:return "unbound"
    except OSError:return "unexpected"
def policy_block():
    return Path("/run/surface-gpu-blocked").exists() or Path("/run/surface-gpu-update-reboot-required").exists()
def power_ready():
    try:capacity=int(read(POWER/"BAT2/capacity"))
    except (TypeError,ValueError):return False
    return (read(POWER/"ADP1/online")=="1" and read(POWER/"BAT2/present")=="1"
            and 20<=capacity<=100 and read(POWER/"BAT2/status") in ("Charging","Full","Not charging"))
def clients():
    # Inspect as root: include deleted NVIDIA FDs and mmaps, not just live device names.
    # Treat a deleted DRM node as ambiguous rather than guessing which GPU owned it.
    drm=set()
    for p in (GPU/"drm").glob("*"):
        if re.fullmatch(r"(card|renderD)\d+",p.name):drm.add("/dev/dri/"+p.name)
    for p in Path("/dev/dri/by-path").glob("pci-0000:02:00.0-*"):
        drm.add(str(p.resolve()))
    found=[]
    def relevant(s):
        return s.startswith("/dev/nvidia") or s.removesuffix(" (deleted)") in drm or (s.startswith("/dev/dri/") and s.endswith(" (deleted)"))
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():continue
        try:
            hit=False
            for fd in (proc/"fd").iterdir():
                try:target=os.readlink(fd)
                except FileNotFoundError:continue
                if relevant(target):hit=True;break
            if not hit:
                try:
                    with (proc/"maps").open() as f:
                        hit=any(relevant(line.split(maxsplit=5)[-1].rstrip()) for line in f if len(line.split(maxsplit=5))==6)
                except FileNotFoundError:continue
            if hit:found.append(f"{read(proc/'comm') or 'Unknown'} (PID {proc.name})")
        except (FileNotFoundError,ProcessLookupError):continue
        except PermissionError:
            if proc.exists():raise RuntimeError("Cannot verify every GPU client")
    return sorted(set(found))
def decision(base,drv,fatal,blocked,ac,users,stable,attempted,link):
    if fatal:return "reboot-required"
    if blocked:return "blocked"
    if base=="detached":return "detached"
    if base!="attached":return "transition"
    if drv=="nvidia":return "ready"
    if drv not in ("missing","unbound"):return "unknown"
    if users:return "clients"
    if not ac:return "await-power"
    if drv=="missing":return "missing"
    if not link:return "missing"
    if attempted:return "repair-failed"
    if not stable:return "settling"
    return "repair"
def link_ready():
    try:return int(read(BRIDGE/"current_link_width"))>0 and read(GPU/"power_state")=="D0"
    except (ValueError,TypeError):return False
def nodes_ready():
    return all(p.is_char_device() for p in NODES)
def ensure_nodes():
    if not Path("/sys/module/nvidia_drm").exists():
        p=call("/usr/bin/modprobe","nvidia_drm",timeout=8)
        if p.returncode:raise RuntimeError("Could not load NVIDIA DRM")
    if not Path("/sys/module/nvidia_uvm").exists():
        p=call("/usr/bin/modprobe","nvidia_uvm",timeout=8)
        if p.returncode:raise RuntimeError("Could not load NVIDIA UVM")
    p=call("/usr/local/libexec/surface-gpu-ensure-nodes",timeout=12)
    if p.returncode or not nodes_ready():raise RuntimeError("NVIDIA device files not ready")
def main_locked():
    old=prior()
    fatal=fault()
    base=attached();drv=driver();blocked=policy_block()
    if fatal:
        try:users=clients()
        except RuntimeError:users=["GPU client list unavailable"]
        publish("reboot-required","GPU connection was lost; NVIDIA requires an OS restart. Save work and close affected applications. Intel remains available.",users)
        return
    if blocked or base!="attached":
        s=decision(base,drv,False,blocked,False,[],False,False,False)
        publish(s,{"blocked":"GPU access intentionally blocked or graphics update pending","detached":"Keyboard detached","transition":"Waiting for a stable attached keyboard"}[s]);return
    if drv=="nvidia":
        if nodes_ready():
            (ROOT/"attempted").unlink(missing_ok=True)
            publish("ready","NVIDIA driver and device files available");return
        if not power_ready():publish("await-power","Device files incomplete; connect AC and charge keyboard to 20%");return
        if (ROOT/"attempted").exists():
            publish("repair-failed","Automatic repair already attempted; restart with the base attached.");return
        (ROOT/"attempted").touch()
        try:ensure_nodes()
        except (RuntimeError,subprocess.SubprocessError) as e:publish("repair-failed",str(e));return
        (ROOT/"attempted").unlink(missing_ok=True)
        publish("ready","NVIDIA device files restored");return
    if drv not in ("missing","unbound"):publish("unknown","Unexpected GPU driver or PCI identity");return
    users=clients();ac=power_ready();link=link_ready() if drv=="unbound" else False
    valid_override=read(GPU/"driver_override") in ("(null)","")
    attempted=(ROOT/"attempted").exists()
    since=old.get("since",0) if old.get("state")=="settling" else time.clock_gettime(time.CLOCK_BOOTTIME)
    stable=time.clock_gettime(time.CLOCK_BOOTTIME)-since>=25
    s=decision(base,drv,False,False,ac,users,stable,attempted,link)
    if drv=="unbound" and not valid_override:publish("blocked","GPU has an existing driver override");return
    details={"clients":"Close affected GPU applications before recovery; no process will be terminated automatically.",
             "await-power":"Connect AC and charge the keyboard to at least 20%.",
             "missing":"Waiting for native PCIe hotplug to return the GPU. Restart with the base attached if it remains missing.",
             "settling":"Power restored; waiting for a stable PCIe connection before one recovery attempt.",
             "repair-failed":"Automatic recovery already attempted. Save work and restart with the keyboard attached."}
    if s!="repair":publish(s,details[s],users,since=since,attempted=attempted);return
    # No reset, unbind, rescan or unload. Bind only the verified existing unbound endpoint.
    # Revalidate immediately before binding; one attempt per fault episode.
    if fault() or policy_block() or attached()!="attached" or driver()!="unbound" or not power_ready() or not link_ready() or clients() or read(GPU/"driver_override") not in ("(null)",""):
        publish("settling","Recovery conditions changed; waiting",since=time.clock_gettime(time.CLOCK_BOOTTIME));return
    (ROOT/"attempted").touch()
    publish("repairing","Attempting one normal NVIDIA driver bind",attempted=True)
    try:
        p=call("/usr/bin/modprobe","nvidia",timeout=10)
        if p.returncode:raise RuntimeError("NVIDIA module unavailable")
        if driver()=="unbound":
            if fault() or attached()!="attached" or policy_block() or driver()!="unbound" or not power_ready() or not link_ready() or clients() or read(GPU/"driver_override") not in ("(null)",""):raise RuntimeError("Recovery conditions changed")
            (Path("/sys/bus/pci/drivers/nvidia")/"bind").write_text("0000:02:00.0\n")
        if driver()!="nvidia":raise RuntimeError("Driver binding did not succeed")
        if fault():raise RuntimeError("Driver reports a restart requirement")
        ensure_nodes()
        for _ in range(10):
            if (GPU/"drm").exists() and any((GPU/"drm").glob("renderD*")):break
            time.sleep(.2)
        else:raise RuntimeError("NVIDIA DRM render device has not appeared")
        (ROOT/"attempted").unlink(missing_ok=True)
        publish("ready","NVIDIA driver and device files restored")
    except (OSError,RuntimeError,subprocess.SubprocessError) as e:publish("repair-failed",str(e),attempted=True)
def main():
    if os.geteuid()!=0 or read(Path("/sys/class/dmi/id/product_sku"))!="Surface_Book_3_1899":raise SystemExit("Unsupported device")
    ROOT.mkdir(mode=0o755,exist_ok=True)
    s=ROOT.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022:raise SystemExit("Unsafe runtime directory")
    with Path("/run/surface-dtx-gpu.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        try:main_locked()
        except (RuntimeError,OSError,subprocess.SubprocessError) as e:publish("unknown",str(e),attempted=prior().get("attempted",False))
if __name__=="__main__":main()
