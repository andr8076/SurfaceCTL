#!/usr/bin/env python3
"""SurfaceCTL Cache 0.2 experimental planner. No automatic prefetch."""
import argparse, collections, json, os, re, stat, subprocess, time
from pathlib import Path
import cache_resources as v1

ROOT=Path(__file__).parent
MIB=v1.MIB
VERSION="0.2.0-experimental"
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
   app=bycomm.get((p/"comm").read_text().strip())
   if not app:continue
   exe=os.readlink(p/"exe")
   if not any(v1.prefix(exe,r) for r in v1.APPS[app][1]):continue
   fields=(p/"stat").read_text().rsplit(")",1)[1].split()
   out[(p.name,fields[19])]=(app,int(fields[11])+int(fields[12]))
  except (OSError,ValueError,IndexError):pass
 return out
def running():
 apps={a for a,_ in processes().values()}
 status=subprocess.run(["waydroid","status"],capture_output=True,text=True,timeout=5)
 if status.returncode or not re.search(r"Session:\s+STOPPED",status.stdout):
  apps.add("jw-library")
 return apps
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
def residency(path,size):
 # cachestat is permission-restricted. Unknown must not be interpreted as cold.
 r=subprocess.run(["fincore","-b","-n","-o","RES,SIZE",path],capture_output=True,text=True,timeout=5)
 try:
  if r.returncode: return None
  res,reported=map(int,r.stdout.split())
  if reported!=size:return None
  return min(1.0,res/size)
 except (ValueError,ZeroDivisionError):return None
def candidates(state,active):
 # Fixed, previously benchmarked targets are explicit priors, not learned preferences.
 # Retain earlier observation metadata without importing validation launch counts.
 out=[]
 for app,paths in CRITICAL.items():
  if app in active:continue
  for p in paths:out.append((app,p,"benchmark-seed",100+v1.APPS[app][0]))
 if "jw-library" not in active:
  for p in v1.jw_seeds():
   if not p.endswith(".img"):out.append(("jw-library",p,"application-seed",110))
 for app,files in state.get("files",{}).items():
  if app in active or app not in v1.APPS:continue
  for p,m in files.items():
   if p.endswith(".img") or p.startswith("/usr/lib/"):continue
   checked=v1.identity(app,p)
   if not checked or any(checked[1].get(k)!=m.get(k) for k in ("dev","ino","size","mtime_ns")):continue
   out.append((app,p,"observed",40+v1.APPS[app][0]+min(m.get("seen",0),5)))
 return out
def plan(state,budget,active,probe=True):
 seen=set();rows=[];skips=collections.Counter();used=0
 # Select critical files first; stable order, larger critical resources preferred.
 ordered=[]
 for app,p,origin,score in candidates(state,active):
  item=v1.identity(app,p)
  if not item:skips["unavailable"]+=1;continue
  real,m=item;ordered.append((score,m["size"],app,real,m,origin))
 for score,size,app,p,m,origin in sorted(ordered,key=lambda x:(-x[0],-x[1],x[3])):
  key=(m["dev"],m["ino"])
  if key in seen:continue
  seen.add(key)
  r=residency(p,size) if probe else None
  if r is not None and r>=0.99:skips["already_resident"]+=1;continue
  if size>budget-used:skips["budget"]+=1;continue
  rows.append({"app":app,"path":p,"size":size,"origin":origin,"resident_fraction":r,**m})
  used+=size
 return rows,used,dict(skips)
