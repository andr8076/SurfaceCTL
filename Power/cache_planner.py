#!/usr/bin/env python3
"""SurfaceCTL cache planner: bounded, policy-controlled application prefetch."""
import collections, os, re, subprocess, time
from pathlib import Path
import cache_resources as v1

ROOT=Path(__file__).parent
MIB=v1.MIB
VERSION="0.3.0-adaptive"
CRITICAL={
 "vscode": (
 "/usr/share/code/code",
 "/usr/share/code/resources.pak",
 "/usr/share/code/icudtl.dat",
 "/usr/share/code/resources/app/node_modules.asar",
 "/usr/share/code/resources/app/out/vs/workbench/workbench.desktop.main.js",
 ),
 "chrome": (
 "/opt/google/chrome/chrome",
 "/opt/google/chrome/resources.pak",
 "/opt/google/chrome/icudtl.dat",
 ),
}
def processes():
 out={}
 bycomm={c:a for a in v1.APPS for c in v1.APPS[a][2]}
 for p in Path("/proc").iterdir():
  if not p.name.isdigit():continue
  try:
   if p.stat().st_uid != os.getuid():continue
   app=bycomm.get((p/"comm").read_text().strip())
   if not app:continue
   exe=os.readlink(p/"exe")
   if not any(v1.prefix(exe,r) for r in v1.APPS[app][1]):continue
   fields=(p/"stat").read_text().rsplit(")",1)[1].split()
   out[(p.name,fields[19])]=(app,int(fields[11])+int(fields[12]))
  except (OSError,ValueError,IndexError):pass
 return out
def running_state():
 # Native processes are scoped to this user. Waydroid status is a session proxy,
 # not proof that JW Library itself is open; unknown must not become a launch.
 apps={a for a,_ in processes().values()}
 try:
  status=subprocess.run(["waydroid","status"],capture_output=True,text=True,timeout=2)
  match=re.search(r"Session:\s+(RUNNING|STOPPED)\b",status.stdout)
  if status.returncode==0 and match:
   if match.group(1)=="RUNNING":apps.add("jw-library")
   return apps, set()
 except (OSError,subprocess.SubprocessError):pass
 return apps, {"jw-library"}
def running():
 apps,unknown=running_state()
 return apps|unknown
def environment():
 mem={}
 for l in Path("/proc/meminfo").read_text().splitlines():
  key,_,value=l.partition(":")
  if key in ("MemAvailable","MemTotal"):mem[key]=int(value.split()[0])*1024
 profile=subprocess.run(["powerprofilesctl","get"],capture_output=True,text=True,timeout=5).stdout.strip()
 battery=[]
 for p in Path("/sys/class/power_supply").glob("BAT*"):
  try:battery.append((p/"status").read_text().strip())
  except OSError:pass
 psi={}
 for key in ("memory","io"):
  try:psi[key]=float(re.search(r"avg10=([0-9.]+)",Path("/proc/pressure",key).read_text()).group(1))
  except (OSError,AttributeError):psi[key]=None
 return {"available_MiB":round(mem.get("MemAvailable",0)/MIB),"profile":profile,
 "discharging":("Discharging" in battery),"memory_pressure_avg10":psi["memory"],"io_pressure_avg10":psi["io"]}
def residency(path,size,timeout=0.25):
 # cachestat is permission-restricted. Unknown must not be interpreted as cold.
 try:
  r=subprocess.run(["fincore","-b","-n","-o","RES,SIZE",path],capture_output=True,text=True,timeout=timeout)
  if r.returncode: return None
  res,reported=map(int,r.stdout.split())
  if reported!=size:return None
  return min(1.0,res/size)
 except (OSError,subprocess.SubprocessError,ValueError,ZeroDivisionError):return None
def candidates(state,active):
 # Fixed, previously benchmarked targets are explicit priors, not learned preferences.
 # Retain earlier observation metadata without importing validation launch counts.
 out=[]
 # Use the existing prediction model to rank eligible, inactive applications.
 # Seed files always outrank observational files; unlearned apps retain priors.
 predicted=[app for app in v1.predictions(state,n=len(v1.APPS)) if app not in active]
 bonuses={app:20*(len(predicted)-i) for i,app in enumerate(predicted)}
 for app,paths in CRITICAL.items():
  if app in active:continue
  for p in paths:out.append((app,p,"benchmark-seed",100+v1.APPS[app][0]+bonuses.get(app,0)))
 if "jw-library" not in active:
  for p in v1.jw_seeds():
   if not p.endswith(".img"):out.append(("jw-library",p,"application-seed",110+bonuses.get("jw-library",0)))
 for app,files in state.get("files",{}).items():
  if app in active or app not in v1.APPS:continue
  for p,m in files.items():
   if p.endswith(".img") or p.startswith("/usr/lib/"):continue
   checked=v1.identity(app,p)
   if not checked or any(checked[1].get(k)!=m.get(k) for k in ("dev","ino","size","mtime_ns")):continue
   out.append((app,p,"observed",40+v1.APPS[app][0]+min(m.get("seen",0),5)+min(30,bonuses.get(app,0))))
 return out
def plan(state,budget,active,probe=True,deadline=None):
 seen=set();rows=[];skips=collections.Counter();used=0
 # Select critical files first; stable order, larger critical resources preferred.
 ordered=[]
 for app,p,origin,score in candidates(state,active):
  if deadline is not None and time.monotonic()>=deadline:skips["time"]+=1;break
  item=v1.identity(app,p)
  if not item:skips["unavailable"]+=1;continue
  real,m=item;ordered.append((score,m["size"],app,real,m,origin))
 for score,size,app,p,m,origin in sorted(ordered,key=lambda x:(-x[0],-x[1],x[3])):
  key=(m["dev"],m["ino"])
  if key in seen:continue
  seen.add(key)
  if deadline is not None and time.monotonic()>=deadline:skips["time"]+=1;break
  if size>budget-used:skips["budget"]+=1;continue
  timeout=min(0.25,max(0.01,deadline-time.monotonic())) if deadline is not None else 0.25
  r=residency(p,size,timeout=timeout) if probe else None
  if r is not None and r>=0.99:skips["already_resident"]+=1;continue
  rows.append({"app":app,"path":p,"size":size,"origin":origin,"resident_fraction":r,**m})
  used+=size
 return rows,used,dict(skips)
