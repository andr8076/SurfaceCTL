#!/usr/bin/python3
"""Root-owned AUR maintenance coordinator. PKGBUILDs run only in a sandboxed build unit."""
import collections
import fnmatch
import json
import os
import pathlib
import pwd
import re
import runpy
import shutil
import stat
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request

STATE=pathlib.Path("/var/lib/surfacectl-power/aur.json")
WORK=STATE.parent/"aur-work"
OFFICIAL=STATE.parent/"maintenance.json"
PACMAN="/usr/bin/pacman"
BUILDER="surfacectl-aur"
NAME=re.compile(r"[a-zA-Z0-9@._+][a-zA-Z0-9@._+-]{0,127}\Z")
DEP=re.compile(r"([a-zA-Z0-9@._+][a-zA-Z0-9@._+-]{0,127})(?:[<>=]{1,2}[^\s/;]+)?\Z")
MAX_ARTIFACT=8*1024**3
MAX_TOTAL=16*1024**3

def run(args,**kw):
    return subprocess.run(args,stdin=subprocess.DEVNULL,text=True,check=True,**kw)
def output(*args,timeout=30):
    return run(list(args),capture_output=True,timeout=timeout).stdout.strip()
def valid_name(value):
    return isinstance(value,str) and NAME.fullmatch(value) and value not in (".","..")
def installed():
    p=subprocess.run([PACMAN,"-Qm"],capture_output=True,text=True,timeout=30)
    if p.returncode and (p.returncode!=1 or p.stderr.strip() or p.stdout.strip()):
        raise RuntimeError("Cannot read foreign packages: "+p.stderr.strip())
    result={}
    for line in p.stdout.splitlines():
        name,version=line.split(maxsplit=1)
        if not valid_name(name):raise RuntimeError("Invalid installed package name")
        result[name]=version
    return result
def newer(a,b):
    return int(output("/usr/bin/vercmp",a,b))>0
def rpc(names):
    result={}
    names=list(names)
    for start in range(0,len(names),100):
        batch=names[start:start+100]
        query=urllib.parse.urlencode([("arg[]",n) for n in batch])
        req=urllib.request.Request("https://aur.archlinux.org/rpc/v5/info?"+query,headers={"User-Agent":"SurfaceCTL-Power/AUR"})
        with urllib.request.urlopen(req,timeout=25) as f:
            if not f.geturl().startswith("https://aur.archlinux.org/"):raise RuntimeError("Unexpected AUR redirect")
            raw=f.read(4*1024**2+1)
        if len(raw)>4*1024**2:raise RuntimeError("AUR response too large")
        d=json.loads(raw)
        if d.get("type")!="multiinfo" or not isinstance(d.get("results"),list) or d.get("resultcount")!=len(d["results"]):
            raise RuntimeError("Invalid AUR response")
        for r in d["results"]:
            if r.get("Name") not in batch or not valid_name(r.get("PackageBase")) or not isinstance(r.get("Version"),str):
                raise RuntimeError("Unexpected AUR package metadata")
            if r["Name"] in result:raise RuntimeError("Duplicate AUR package metadata")
            result[r["Name"]]=r
    return result

def ignored_patterns():
    # pacman -U is explicit and can bypass IgnorePkg, so enforce it here.
    return output("/usr/bin/pacman-conf","IgnorePkg").split()

def is_ignored(name,patterns):
    return any(fnmatch.fnmatchcase(name,pattern) for pattern in patterns)

def group_ignored(base,rows,local,patterns):
    names={base,*rows}
    names.update(name+"-debug" for name in tuple(names) if name+"-debug" in local)
    return any(is_ignored(name,patterns) for name in names)

def candidates(local,metadata,patterns=()):
    groups=collections.defaultdict(dict)
    for name,r in metadata.items():
        if name in local and newer(r["Version"],local[name]):
            groups[r["PackageBase"]][name]=r
    # Include other installed split packages of the same pkgbase, even if not newer.
    for name,r in metadata.items():
        if name in local and r["PackageBase"] in groups:
            groups[r["PackageBase"]][name]=r
    return {base:rows for base,rows in groups.items() if not group_ignored(base,rows,local,patterns)}

def guard():
    # Reuse the installed, root-owned official maintenance prerequisites.
    official=runpy.run_path("/usr/local/libexec/surfacectl-maintenance.py",run_name="aur_prerequisites")
    reason=official["prerequisites"]()
    if reason:raise RuntimeError(reason)
    if shutil.disk_usage(WORK.parent).free<8*1024**3:
        raise RuntimeError("At least 8 GiB free required for AUR builds")
    data=json.loads(OFFICIAL.read_text())
    stamp=data.get("last_success")
    if data.get("result")!="success" or not isinstance(stamp,(int,float)) or not 0<=time.time()-stamp<168*3600:
        raise RuntimeError("Successful recent official repository maintenance required")
    p=subprocess.run([PACMAN,"-Qu"],capture_output=True,text=True,timeout=30)
    if p.stdout.strip() or p.stderr.strip() or p.returncode not in (0,1):
        raise RuntimeError("Official package updates pending or repository status unavailable")

def deps_for(rows):
    deps=set()
    for r in rows.values():
        for key in ("Depends","MakeDepends","CheckDepends"):
            items=r.get(key,[])
            if not isinstance(items,list):raise RuntimeError("Unexpected dependency metadata")
            for item in items:
                if not isinstance(item,str) or not DEP.fullmatch(item):raise RuntimeError("Invalid dependency: "+str(item))
                deps.add(item)
    return sorted(deps)

def missing_deps(deps):
    if not deps:return []
    p=subprocess.run([PACMAN,"-T","--",*deps],capture_output=True,text=True,timeout=30)
    if p.returncode not in (0,127) or p.stderr.strip():
        raise RuntimeError("Dependency check failed: "+p.stderr.strip())
    missing=p.stdout.splitlines()
    if any(d not in deps for d in missing):raise RuntimeError("Unexpected missing dependency")
    return missing

def install_deps(rows):
    deps=deps_for(rows)
    missing=missing_deps(deps)
    if not missing:return
    targets=[]
    for dep in missing:
        name=DEP.fullmatch(dep).group(1)
        p=subprocess.run([PACMAN,"-Si","--",name],capture_output=True,text=True,timeout=30)
        if p.returncode:
            raise RuntimeError("Unavailable official dependency: "+dep+" (new AUR dependencies require separate handling)")
        targets.append(dep)
    guard()
    run([PACMAN,"-S","--needed","--asdeps","--noconfirm","--",*targets])
    if missing_deps(deps):raise RuntimeError("Build dependencies not satisfied")

def safe_directory(path,mode):
    path.mkdir(mode=mode,exist_ok=True)
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode & 0o022:
        raise RuntimeError("Unsafe root working directory: "+str(path))

def copy_artifacts(source,dest):
    """Copy only bounded regular archives into root-owned staging after builder exits."""
    srcfd=os.open(source,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    copied=[];total=0
    try:
        for name in sorted(os.listdir(srcfd)):
            if not re.fullmatch(r"[a-zA-Z0-9@._+:-]+\.pkg\.tar(?:\.(?:zst|xz|gz|bz2|lz4|lrz|lzo|Z))?",name):
                continue
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=srcfd)
            try:
                info=os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or not 0<info.st_size<=MAX_ARTIFACT:
                    raise RuntimeError("Unsafe package artifact: "+name)
                total+=info.st_size
                if total>MAX_TOTAL:raise RuntimeError("Package artifacts too large")
                if shutil.disk_usage(dest).free < info.st_size + 4*1024**3:
                    raise RuntimeError("Insufficient disk space for verified package staging")
                out=dest/name
                with os.fdopen(os.dup(fd),"rb") as a,out.open("xb") as b:
                    remaining=info.st_size
                    while remaining:
                        chunk=a.read(min(1024**2,remaining))
                        if not chunk:raise RuntimeError("Truncated package artifact")
                        b.write(chunk);remaining-=len(chunk)
                    if a.read(1):raise RuntimeError("Package artifact changed while copying")
                copied.append(out)
            finally:os.close(fd)
    finally:os.close(srcfd)
    if not copied:raise RuntimeError("No package archives produced")
    return copied

def select_archives(paths,rows,local):
    selected={}
    allowed=set(rows)
    allowed.update(n+"-debug" for n in rows if n+"-debug" in local)
    for path in paths:
        name,version=output(PACMAN,"-Qp","--",str(path)).split(maxsplit=1)
        if name not in allowed or name not in local:continue
        if name in selected:raise RuntimeError("Duplicate archive for "+name)
        if name in rows and version!=rows[name]["Version"]:
            raise RuntimeError(f"{name}: built {version}, expected {rows[name]['Version']}; deferred")
        if not newer(version,local[name]):continue
        if name.endswith("-debug") and name not in rows:
            parent=name[:-6]
            if version!=rows[parent]["Version"]:raise RuntimeError("Debug package version mismatch")
        selected[name]=(path,version)
    required={n for n,r in rows.items() if newer(r["Version"],local[n])}
    if not required.issubset(selected):raise RuntimeError("Required update archive missing")
    return selected

def sandbox(job,work,base):
    unit="surfacectl-aur-build-"+job.name
    args=["/usr/bin/systemd-run","--wait","--collect","--pipe","--service-type=exec","--unit="+unit,
          "--property=User="+BUILDER,"--property=Group="+BUILDER,
          "--property=WorkingDirectory="+str(work),"--property=RuntimeMaxSec=35min",
          "--property=TimeoutStopSec=15s","--property=KillMode=control-group",
          "--property=NoNewPrivileges=yes","--property=ProtectSystem=strict",
          "--property=ProtectHome=yes","--property=PrivateTmp=yes","--property=PrivateDevices=yes",
          "--property=ProtectKernelTunables=yes","--property=ProtectKernelModules=yes",
          "--property=ProtectControlGroups=yes","--property=RestrictSUIDSGID=yes",
          "--property=RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
          "--property=ReadWritePaths="+str(work),"--property=CPUWeight=20","--property=UMask=0077",
          "--property=LimitFSIZE=8G",
          "--setenv=HOME="+str(work),"--setenv=PATH=/usr/bin","--setenv=LC_ALL=C.UTF-8",
          "/usr/bin/python3","-I","-B","/usr/local/libexec/surfacectl-aur-build.py",base,str(work)]
    run(args)

def self_test():
    if os.geteuid()!=0:raise RuntimeError("Root setup required")
    safe_directory(STATE.parent,0o755)
    safe_directory(WORK,0o711)
    account=pwd.getpwnam(BUILDER)
    with tempfile.TemporaryDirectory(prefix="test-",dir=WORK) as raw:
        job=pathlib.Path(raw);job.chmod(0o711)
        work=job/"work";work.mkdir(mode=0o700)
        os.chown(work,account.pw_uid,account.pw_gid)
        dest=job/"install";dest.mkdir(mode=0o700)
        sandbox(job,work,"--self-test")
        paths=copy_artifacts(work/"packages",dest)
        if len(paths)!=1 or output(PACMAN,"-Qp","--",str(paths[0]))!="surfacectl-aur-test-fixture 1.0-1":
            raise RuntimeError("Isolated build output not verified")
        print("Isolated build account, sandbox, archive output and package metadata verified. No package installed.",flush=True)
    return 0

def build(base,rows,local):
    if not valid_name(base):raise RuntimeError("Invalid package base")
    guard()
    if group_ignored(base,rows,local,ignored_patterns()):return []
    install_deps(rows)
    guard()
    account=pwd.getpwnam(BUILDER)
    with tempfile.TemporaryDirectory(prefix="job-",dir=WORK) as raw:
        job=pathlib.Path(raw);job.chmod(0o711)
        work=job/"work";work.mkdir(mode=0o700)
        os.chown(work,account.pw_uid,account.pw_gid)
        dest=job/"install";dest.mkdir(mode=0o700)
        sandbox(job,work,base)
        guard()
        # The sandbox unit has exited and killed its remaining processes.
        paths=copy_artifacts(work/"packages",dest)
        fresh=installed()
        if any(fresh.get(n)!=local[n] for n in rows):
            raise RuntimeError("Installed versions changed during build; defer update")
        selected=select_archives(paths,rows,fresh)
        if not selected:return []
        guard()
        # Re-read exclusions immediately before the explicit installation.
        patterns=ignored_patterns()
        if group_ignored(base,rows,fresh,patterns) or any(is_ignored(n,patterns) for n in selected):
            print(f"AUR: {base} is pinned; installation skipped",flush=True)
            return []
        # Preserve normal pacman's signature, dependency and conflict checks.
        run([PACMAN,"-U","--needed","--noconfirm","--",*[str(v[0]) for v in selected.values()]])
        after=installed()
        if any(after.get(n)!=v[1] for n,v in selected.items()):
            raise RuntimeError("Package version verification failed after installation")
        return [f"{n} {local[n]} -> {v[1]}" for n,v in selected.items()]

def publish(result,message,packages,started,failures=None):
    data={"result":result,"message":message,"packages":packages,"started":started,
          "finished":None if result=="running" else time.time(),"failures":failures or []}
    tmp=STATE.with_suffix(".tmp")
    with tmp.open("w") as f:json.dump(data,f);f.write("\n")
    tmp.chmod(0o644);tmp.replace(STATE)
def main():
    if os.geteuid()!=0:raise SystemExit("Root service required")
    safe_directory(STATE.parent,0o755)
    safe_directory(WORK,0o711)
    started=time.time();done=[];failures=[]
    try:
        guard()
        local=installed();metadata=rpc(local);groups=candidates(local,metadata,ignored_patterns())
        print(f"AUR: {len(local)} foreign packages, {len(metadata)} matching entries, {len(groups)} update groups",flush=True)
        publish("running","Checking AUR updates",done,started)
        # One bounded build per package base; no VCS polling beyond AUR version metadata.
        for base,rows in sorted(groups.items()):
            if time.time()-started>80*60:
                failures.append("Remaining AUR builds deferred: time budget reached");break
            try:
                guard()
                publish("running","Updating "+base,done,started,failures)
                done.extend(build(base,rows,local))
                local=installed()
            except Exception as exc:
                failure=f"{base}: {exc}"
                print(failure,flush=True);failures.append(failure)
                # Recheck guards; do not start further builds once unplugged/unlocked.
                try:guard()
                except Exception:break
        result="failed" if failures else "success"
        msg=f"{len(done)} AUR packages updated" if done else "No AUR updates installed" if groups else "No AUR updates available"
        if failures:msg+=f"; {len(failures)} deferred or failed (see journal)"
        publish(result,msg,done,started,failures)
        return 1 if failures else 0
    except Exception as exc:
        print(f"AUR maintenance failed: {exc}",flush=True)
        publish("failed",str(exc)[-500:],done,started,failures)
        return 1
if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--self-test"]:
        raise SystemExit(self_test())
    if sys.argv[1:]:
        raise SystemExit("Unknown operation")
    raise SystemExit(main())
