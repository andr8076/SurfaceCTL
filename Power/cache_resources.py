#!/usr/bin/env python3
"""Allowlisted application resource discovery for SurfaceCTL."""
import glob, json, os, re, stat, time
from pathlib import Path
VERSION="0.1.0-observe"
MIB=1024**2
APPS={
 "jw-library": (5, (), ()),
 "chrome": (4, ("/opt/google/chrome/",), ("chrome",)),
 "vscode": (4, ("/usr/share/code/",), ("code",)),
 "plasma": (2, ("/usr/bin/plasmashell",), ("plasmashell",)),
 "dolphin": (2, ("/usr/bin/dolphin",), ("dolphin",)),
 "firefox": (2, ("/usr/lib/firefox/",), ("firefox",)),
 "spotify": (2, ("/opt/spotify/",), ("spotify",)),
}
PATTERNS={
 "chrome":r"^app-.*(?:com\.google\.Chrome|google-chrome).*\.scope$",
 "vscode":r"^app-.*(?:com\.microsoft\.VSCode|visual-studio-code|code).*\.scope$",
 "dolphin":r"^app-.*dolphin.*\.scope$",
 "firefox":r"^app-.*firefox.*\.scope$",
 "spotify":r"^app-.*spotify.*\.scope$",
}
JW_ROOT=Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))/"waydroid/data/app"
def classify(unit):
 return next((a for a,r in PATTERNS.items() if re.search(r,unit,re.I)),None)
def prefix(path,root):
 return path.startswith(root) if root.endswith("/") else path==root
def allowed(app,path):
 if app not in APPS or not path.startswith("/") or path.endswith(" (deleted)"): return False
 if app=="jw-library":
  if path in ("/var/lib/waydroid/images/system.img","/var/lib/waydroid/images/vendor.img"):return True
  try:parts=Path(path).relative_to(JW_ROOT).parts
  except ValueError:return False
  return len(parts)>=3 and parts[1].startswith("org.jw.jwlibrary.mobile-") and (
    parts[2:]==("base.apk",) or (len(parts)==5 and parts[2:4]==("lib","x86_64") and parts[4].endswith(".so")) or
    (len(parts)==5 and parts[2:4]==("oat","x86_64") and parts[4].endswith((".vdex",".odex"))))
 return any(prefix(path,r) for r in APPS[app][1]) or path.startswith("/usr/lib/")
def identity(app,path):
 try:
  if not allowed(app,path):return None
  real=os.path.realpath(path)
  if not allowed(app,real):return None
  s=os.stat(real)
  if not stat.S_ISREG(s.st_mode) or s.st_size<=0:return None
  return real,{"size":s.st_size,"dev":s.st_dev,"ino":s.st_ino,"mtime_ns":s.st_mtime_ns}
 except OSError:return None
def jw_seeds():
 paths=["/var/lib/waydroid/images/system.img","/var/lib/waydroid/images/vendor.img"]
 for pat in ("*/org.jw.jwlibrary.mobile-*/base.apk","*/org.jw.jwlibrary.mobile-*/lib/x86_64/*.so","*/org.jw.jwlibrary.mobile-*/oat/x86_64/*.vdex","*/org.jw.jwlibrary.mobile-*/oat/x86_64/*.odex"):
  paths.extend(glob.glob(str(JW_ROOT/pat)))
 return {p for p in paths if allowed("jw-library",p)}
def new_state():
 return {"version":VERSION,"launches":{},"transitions":{},"files":{},"last":None,"observations":0,"prediction_trials":0,"prediction_hits":0}
def load(path):
 if not path.exists():return new_state()
 data=json.loads(path.read_text())
 if data.get("version")!=VERSION:raise ValueError("state version mismatch")
 return data
def save(path,data):
 tmp=path.with_suffix(".tmp")
 fd=os.open(tmp,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
 with os.fdopen(fd,"w") as f:json.dump(data,f,indent=2,sort_keys=True)
 os.replace(tmp,path)
# Keep lifetime counts for diagnostics, but decay the prediction model.
HALF_LIFE = 7 * 86400
def decayed(count, stamp, now):
    return count * 2 ** (-max(0, now - stamp) / HALF_LIFE)

def app_weight(state, app, now):
    entry = state.get("recent_launches", {}).get(app)
    if entry:
        return decayed(entry["weight"], entry["time"], now)
    # Compatible with the previous state format: resource observation timestamps
    # are the best available approximation for historical app recency.
    stamps = [m.get("last_seen", 0) for m in state.get("files", {}).get(app, {}).values()]
    last = state.get("last") or {}
    stamp = max(stamps + ([last["time"]] if last.get("app") == app else []), default=0)
    return decayed(state["launches"].get(app, 0), stamp, now)

def transition_weight(state, source, app, now):
    entry = state.get("recent_transitions", {}).get(source, {}).get(app)
    if entry:
        return decayed(entry["weight"], entry["time"], now)
    # Legacy transitions have no individual timestamps; don't invent recency.
    return 0

def predictions(state,n=2,now=None):
    now = time.time() if now is None else now
    last=state["last"]
    source=last["app"] if last and 0 <= now-last["time"] <= 1800 else None
    scores={a:APPS[a][0]*0.1+app_weight(state,a,now)+
            (2*transition_weight(state,source,a,now) if source else 0)
            for a in state["launches"] if a in APPS}
    return sorted(scores,key=lambda a:(-scores[a],a))[:n]

def record_launch(state,app,now):
    if app not in APPS:return False
    last=state["last"]
    if last and last["app"]==app and 0<=now-last["time"]<3:return False
    before=predictions(state,now=now)
    if before:
        state["prediction_trials"]+=1
        state["prediction_hits"]+=int(app in before)
    if last and 0<=now-last["time"]<=1800:
        source=last["app"]
        links=state["transitions"].setdefault(source,{})
        links[app]=links.get(app,0)+1
        weight=transition_weight(state,source,app,now)+1
        state.setdefault("recent_transitions",{}).setdefault(source,{})[app]={"weight":weight,"time":now}
    weight=app_weight(state,app,now)+1
    state.setdefault("recent_launches",{})[app]={"weight":weight,"time":now}
    state["launches"][app]=state["launches"].get(app,0)+1
    state["last"]={"app":app,"time":now}
    return True
def learn(state,app,paths):
 now=time.time();out=state["files"].setdefault(app,{})
 for path in paths:
  item=identity(app,path)
  if item is None:continue
  real,meta=item;old=out.get(real,{})
  same=all(old.get(k)==v for k,v in meta.items())
  out[real]={**meta,"seen":old.get("seen",0)+1 if same else 1,"last_seen":now}
 state["observations"]+=1
def scan_apps(requested):
 requested=set(requested);out={a:set() for a in requested}
 bycomm={c:a for a in requested for c in APPS[a][2]}
 for pid in os.listdir("/proc"):
  if not pid.isdigit():continue
  try:
   base=Path("/proc")/pid
   app=bycomm.get((base/"comm").read_text().strip())
   if app is None or base.stat().st_uid!=os.getuid():continue
   exe=os.readlink(base/"exe")
   if not any(prefix(exe,r) for r in APPS[app][1]):continue
   with (base/"maps").open() as f:
    for line in f:
     parts=line.rstrip().split(None,5)
     if len(parts)==6 and allowed(app,parts[5]):out[app].add(parts[5])
   for fd in (base/"fd").iterdir():
    try:
     p=os.readlink(fd)
     if allowed(app,p):out[app].add(p)
    except OSError:pass
  except OSError:pass
 return out
