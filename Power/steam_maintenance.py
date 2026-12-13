"""Use the signed-in desktop Steam client; never alter its app manifests."""
import os
import re
import subprocess
import time
from pathlib import Path
from dataclasses import dataclass

STEAM = "/usr/bin/steam"
# Steam EAppState: update required, active/paused update and download/staging.
NEEDS_UPDATE = 2 | 256 | 512 | 1024 | 2048 | 131072 | 262144 | 524288 | 1048576 | 2097152 | 4194304
ACTIVE = 256 | 1024 | 131072 | 262144 | 524288 | 1048576 | 2097152 | 4194304

@dataclass(frozen=True)
class App:
    appid: str
    name: str
    library: int
    flags: int
    downloaded: int
    staged: int
    @property
    def pending(self):
        return bool(self.flags & NEEDS_UPDATE)
    @property
    def running_update(self):
        return bool(self.flags & ACTIVE)

def root_path():
    for path in (Path.home()/".steam/root", Path.home()/".local/share/Steam"):
        if (path/"steamapps").is_dir():
            return path.resolve()
    return None

def fields(raw):
    out={}
    for key,value in re.findall(r'^\s*"([^"]+)"\s+"((?:\\.|[^"\\])*)"\s*$',raw,re.M):
        out.setdefault(key,value.replace(r"\\", "\\").replace(r'\"','"'))
    return out

def library_paths(root):
    paths={0: root}
    try:
        text=(root/"steamapps/libraryfolders.vdf").read_text()
        # The current VDF contains one numbered block per library with a path field.
        for index,path in re.findall(r'^\s*"(\d+)"\s*\{\s*"path"\s*"([^"]+)"',text,re.M):
            paths[int(index)]=Path(path.replace(r"\\","\\"))
    except OSError:
        pass
    return paths

def read_apps(root):
    apps={}
    for index, library in library_paths(root).items():
        folder=library/"steamapps"
        for manifest in folder.glob("appmanifest_*.acf"):
            try:
                data=fields(manifest.read_text())
                appid=data["appid"]
                if not appid.isdecimal() or manifest.name!=f"appmanifest_{appid}.acf":
                    continue
                install=data["installdir"]
                if Path(install).name != install or install in ("",".","..") or not (folder/"common"/install).is_dir():
                    continue
                app=App(appid,data.get("name",appid),index,int(data["StateFlags"]),
                        int(data.get("BytesDownloaded",0)),int(data.get("BytesStaged",0)))
                apps[appid]=app
            except (OSError,ValueError,KeyError):
                continue
    return apps

def client_running(root):
    for path in (Path.home()/".steam/steam.pid",root/"steam.pid"):
        try:
            pid=int(path.read_text().strip())
            proc=Path("/proc")/str(pid)
            if proc.stat().st_uid == os.getuid() and (proc/"comm").read_text().strip()=="steam":
                return True
        except (OSError,ValueError):
            pass
    return False

def run_command(args, timeout=15):
    p=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True,timeout=timeout)
    if p.returncode:
        raise RuntimeError(f"Steam command failed ({p.returncode}): {p.stderr.strip()[-180:]}")

def client_command(*args):
    run_command([STEAM,"-silent",*args])

def wait_for(predicate, seconds, eligible):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if not eligible():
            return False
        if predicate():
            return True
        time.sleep(2)
    return False

def log_cursor(path):
    try:
        st=path.stat()
        return st.st_ino,st.st_size
    except OSError:
        return None,0

def new_log(path,cursor):
    try:
        with path.open("rb") as f:
            st=os.fstat(f.fileno())
            if st.st_ino==cursor[0] and st.st_size>=cursor[1]:
                f.seek(cursor[1])
            return f.read().decode(errors="replace")
    except OSError:
        return ""

def refresh(root, eligible):
    log=root/"logs/appinfo_log.txt"
    cursor=log_cursor(log)
    client_command("+app_info_update","1")
    return wait_for(lambda: "UpdatesJob: finished OK" in new_log(log,cursor),60,eligible)

def game_running(apps):
    if any(a.flags & 64 for a in apps.values()):
        return True
    # Proton/native games commonly carry SteamAppId in their environment.
    # Do not log or retain any other environment entries.
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            with (proc/"environ").open("rb") as f:
                for item in f.read().split(b"\0"):
                    if item.startswith((b"SteamAppId=",b"SteamGameId=")):
                        if item.split(b"=",1)[1].decode(errors="ignore") in apps:
                            return True
        except OSError:
            pass
    return False

def update(eligible, report=lambda message: None, max_seconds=2700):
    root=root_path()
    if root is None:
        return "skipped","Steam library not found",[]
    if not eligible():
        return "skipped","Steam deferred: charger or lock requirement not met",[]
    apps=read_apps(root)
    if not apps:
        return "skipped","No installed Steam games or components found",[]
    if game_running(apps):
        return "skipped","Steam deferred: a game is running",[]
    if not client_running(root):
        report("Starting Steam silently")
        # Independent user service keeps the client alive after our worker exits.
        run_command(["/usr/bin/systemd-run","--user","--collect","--no-block",
                     f"--unit=surfacectl-steam-client-{os.getpid()}",
                     "--property=ExitType=cgroup",STEAM,"-silent"])
        if not wait_for(lambda:client_running(root),90,eligible):
            return "failed","Steam client did not become ready",[]
        if not wait_for(lambda:(root/"logs/appinfo_log.txt").exists(),30,eligible):
            return "failed","Steam metadata log unavailable",[]
    report("Checking Steam game update metadata")
    if not refresh(root,eligible):
        return "failed","Steam metadata refresh not confirmed (offline, login required or interrupted)",[]
    # Allow manifest writes after the metadata job ends.
    if not wait_for(lambda:False,4,eligible) and not eligible():
        return "skipped","Steam check interrupted",[]
    apps=read_apps(root)
    if not apps:
        return "failed","Steam manifests could not be verified after refresh",[]
    pending={k:a for k,a in apps.items() if a.pending}
    if not pending:
        return "success",f"Steam checked {len(apps)} installed apps; no pending updates",[]
    requested=set(pending)
    for appid,app in pending.items():
        if not eligible() or game_running(read_apps(root)):
            return "skipped","Steam maintenance deferred",list(requested)
        report(f"Requesting update: {app.name}")
        if not app.running_update:
            # app_install is a native client console command. Only call it for
            # already installed apps with a pending-update flag, in their current library.
            client_command("+app_install",appid,str(app.library))
    deadline=time.monotonic()+max_seconds
    last_progress=time.monotonic()
    previous=None
    while time.monotonic()<deadline:
        if not eligible():
            return "skipped","Steam maintenance stopped monitoring; charger or lock changed",list(requested)
        if not client_running(root):
            return "failed","Steam client closed before updates completed",list(requested)
        current=read_apps(root)
        if not requested.issubset(current):
            return "failed","An installed Steam manifest became unavailable",list(requested)
        remaining=[a for k,a in current.items() if k in requested and a.pending]
        if not remaining:
            return "success",f"Steam completed {len(requested)} installed-app updates",list(requested)
        progress=tuple((a.appid,a.flags,a.downloaded,a.staged) for a in remaining)
        if progress != previous:
            previous=progress
            last_progress=time.monotonic()
            report(f"Steam updating: {len(remaining)} remaining · {remaining[0].name}")
        elif time.monotonic()-last_progress>180:
            return "failed","Steam update queue stalled or was deferred; check Steam Downloads",list(requested)
        time.sleep(5)
    return "failed","Steam maintenance time limit reached; remaining downloads stay in Steam",list(requested)
