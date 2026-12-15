"""SurfaceCTL application caching; bounded workers managed by the existing policy daemon."""
import json, os, sys, time, subprocess, stat, fcntl, collections
from pathlib import Path
import cache_resources as resources
import cache_planner as planner
from configuration import load
from backend import run, power

BASE=Path(__file__).resolve().parent
STATE=Path(os.environ.get("XDG_STATE_HOME", str(Path.home()/".local/state")))/"surfacectl"/"cache"
MIB=1024**2
APP_FLAGS={"jw-library":"cache_jw","chrome":"cache_chrome","vscode":"cache_vscode"}

def read_status():
    try:return json.loads((STATE/"status.json").read_text())
    except (OSError,ValueError):return {}

def state_dir():
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700)

def status(message, **values):
    state_dir()
    data=read_status()
    data.update(message=message,**values)
    resources.save(STATE/"status.json",data)

def own_session_locked():
    sid=run("loginctl","show-seat","seat0","-p","ActiveSession","--value")
    if not sid:return False
    raw=run("loginctl","show-session",sid,"-p","User","-p","Active","-p","LockedHint")
    if not raw:return False
    d=dict(l.split("=",1) for l in raw.splitlines() if "=" in l)
    return d.get("User")==str(os.getuid()) and d.get("Active")=="yes" and d.get("LockedHint")=="yes"

def safety(settings):
    if not settings["cache_enabled"]:return "Disabled"
    ac,batteries=power()
    if ac is not True or any(b.get("status")=="Discharging" for b in batteries if b.get("id") in ("BAT1","BAT2")):return "Waiting for AC power"
    if run("powerprofilesctl","get")!="performance":return "Waiting for Performance mode"
    if not own_session_locked():return "Waiting for locked session"
    if Path("/var/lib/pacman/db.lck").exists():return "Package manager busy"
    env=planner.environment()
    if env["available_MiB"]<settings["cache_min_ram_gib"]*1024:return "Insufficient available memory"
    if any(env.get(k) is None or env[k]>1 for k in ("memory_pressure_avg10","io_pressure_avg10")):return "Waiting for low system pressure"
    return None

def eligible_apps(settings):
    return {a for a,k in APP_FLAGS.items() if settings[k]}

def learn():
    settings=load()
    if not settings["cache_enabled"] or not settings["cache_learning"]:return
    state_dir()
    path=STATE/"learned.json";state=resources.load(path)
    ac,batteries=power()
    if ac is not True:
        attached=[b.get("capacity") for b in batteries if b.get("id") in ("BAT1","BAT2")]
        if ac is not False or not attached or any(v is None or v<20 for v in attached):return
    detected,unknown=planner.running_state()
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    same_boot=state.get("active_boot",boot)==boot
    old=set(state.get("active_apps",[])) if same_boot else set()
    active=(detected | (old & unknown)) & eligible_apps(settings)
    first="active_apps" not in state
    newly=active-old
    if not first:
        for app in sorted(newly):resources.record_launch(state,app,time.time())
    for app,paths in resources.scan_apps(newly-{"jw-library"}).items():
        if paths:resources.learn(state,app,paths)
    if "jw-library" in newly:resources.learn(state,"jw-library",resources.jw_seeds())
    state["active_apps"]=sorted(active)
    state["active_boot"]=boot
    resources.save(path,state)
    status(read_status().get("message","Learning application usage"),launches=sum(state["launches"].values()))

def prefetch():
    settings=load();reason=safety(settings)
    if reason:status(reason);return
    state_dir();boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    ledger=STATE/"ledger.json"
    try:previous=json.loads(ledger.read_text())
    except (OSError,ValueError):previous={}
    ts=time.monotonic()
    if previous.get("boot")==boot and 0<=ts-previous.get("time",-1e9)<1800:
        status("Cooldown · next eligible lock");return
    resources.save(ledger,{"boot":boot,"time":ts})
    state=resources.load(STATE/"learned.json")
    active=planner.running()
    # Disable all unselected applications, including desktop and generic library candidates.
    active |= set(resources.APPS)-eligible_apps(settings)
    budget=settings["cache_budget_mib"]*MIB
    started=time.monotonic()
    rows,_,skips=planner.plan(state,budget,active,deadline=started+3)
    total=0;files=0;last_check=started;reason=None
    per_app=collections.Counter(); unknown_bytes=0
    for row in rows:
        if time.monotonic()-started>=8:reason="Time budget reached";break
        fresh=load();reason=safety(fresh)
        if reason:break
        if row["app"] not in eligible_apps(fresh) or row["app"] in planner.running():continue
        if not resources.identity(row["app"],row["path"]):continue
        try:
            with open(row["path"],"rb",buffering=0) as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or any(row[k]!=v for k,v in (("dev",st.st_dev),("ino",st.st_ino),("size",st.st_size),("mtime_ns",st.st_mtime_ns))):continue
                for off in range(0,st.st_size,4*MIB):
                    n=min(4*MIB,st.st_size-off)
                    if time.monotonic()-started>=8:reason="Time budget reached";break
                    if time.monotonic()-last_check>=0.25:
                        last_check=time.monotonic()
                        fresh=load();reason=safety(fresh)
                        if reason:break
                        if row["app"] not in eligible_apps(fresh):reason="Application preference changed";break
                    if total+n>min(budget,fresh["cache_budget_mib"]*MIB):reason="Byte budget reached";break
                    os.posix_fadvise(f.fileno(),off,n,os.POSIX_FADV_WILLNEED);total+=n
                    per_app[row["app"]]+=n
                    if row["resident_fraction"] is None:unknown_bytes+=n
                files+=1
        except OSError:continue
        if reason:break
    status(reason or ("Caching complete" if total else "Nothing to prefetch"),last_run=time.time(),advised_bytes=total,files=files,skips=skips,advised_by_app=dict(per_app),unknown_residency_bytes=unknown_bytes,launches=sum(state["launches"].values()))

def worker(mode):
    state_dir()
    with (STATE/"worker.lock").open("a") as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        try:
            if mode=="learn":learn()
            elif mode=="prefetch":prefetch()
        except Exception as exc:
            status("Cache worker error: "+str(exc)[:160])
            raise

class CacheController:
    def __init__(self):
        self.lock_since=None
        self.last_attempt=-1e9
        self.last_learn=-1e9
        self.child=None
        self.child_mode=None
        self.child_started=0
        self.last_message=None
        self.last_tick=None
    def message(self,msg):
        if self.last_message!=msg:
            status(msg);self.last_message=msg
    def stop(self):
        if self.child and self.child.poll() is None:self.child.terminate()
    def launch(self,mode,now):
        self.child=subprocess.Popen(["/usr/bin/nice","-n","15","/usr/bin/ionice","-c","3",sys.executable,"-B",str(BASE/"cache_controller.py"),mode],cwd=BASE)
        self.child_mode=mode;self.child_started=now
    def tick(self,settings,s,decision,reasons):
        now=time.monotonic()
        if self.last_tick is not None and now-self.last_tick>max(20,settings["poll_seconds"]*3):
            self.lock_since=None
        self.last_tick=now
        if self.child and self.child.poll() is not None:
            self.child=None;self.child_mode=None;self.last_message=None
        safe= settings["cache_enabled"] and s.ac is True and s.locked is True and not reasons and decision.action in ("none","wait") and (decision.remaining is None or decision.remaining>20)
        if not safe:
            self.lock_since=None
            if self.child_mode=="prefetch" or not settings["cache_enabled"]:self.stop()
        elif self.lock_since is None:self.lock_since=now
        if self.child:
            if now-self.child_started>20:self.stop()
            return
        if not settings["cache_enabled"]:self.message("Disabled");return
        if safe and now-self.lock_since>=60 and now-self.last_attempt>=1800:
            if run("powerprofilesctl","get")=="performance":
                self.last_attempt=now
                self.message("Preparing application files")
                self.launch("prefetch",now);return
            self.message("Waiting for Performance mode")
        elif s.ac is not True:self.message("Waiting for AC power")
        elif s.locked is not True:self.message("Waiting for locked session")
        elif reasons:self.message("Waiting for idle system")
        elif not safe:self.message("Sleep or maintenance takes priority")
        elif now-self.lock_since<60:self.message("Waiting for 60 seconds locked")
        # Learn on AC, or at a lower cadence while the battery-powered desktop
        # is in use. The worker checks charge before reading process mappings.
        learning_source=s.ac is True or (s.ac is False and s.locked is False and getattr(s,"display_off",None) is not True)
        cadence=60 if s.ac is True else 120
        if settings["cache_learning"] and learning_source and not reasons and decision.action in ("none","wait") and (decision.remaining is None or decision.remaining>20) and now-self.last_learn>=cadence:
            self.last_learn=now;self.launch("learn",now)

if __name__=="__main__":
    if len(sys.argv)!=2 or sys.argv[1] not in ("learn","prefetch"):raise SystemExit(2)
    worker(sys.argv[1])
