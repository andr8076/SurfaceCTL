#!/usr/bin/python3
"""Root-only fixed-operation SSAM helper for the tested Surface Book 3 firmware."""
import ctypes, fcntl, json, os, pathlib, signal, stat, struct, subprocess, sys, time
from contextlib import contextmanager
ROOT=pathlib.Path("/run/surfacectl-battery")
POWER=pathlib.Path("/sys/class/power_supply")
VERSION=pathlib.Path("/sys/bus/serial/devices/serial0-0/sam/firmware_version")
DEV=pathlib.Path("/dev/surface/aggregator")
FMT="<BBBBHhQH6xQH6x"
OPS={"balance","preserve","release","release-idle","sleep-pre","sleep-post"}
# Independent emergency release at 5% or lower; user daemon owns adjustable thresholds.
HARD_MINIMUM=6
def read(path):
    return path.read_text().strip()
def supported():
    return read(pathlib.Path("/sys/class/dmi/id/product_sku"))=="Surface_Book_3_1899" and read(VERSION)=="10.600.139"
def state():
    try:
        return json.loads((ROOT/"status.json").read_text())
    except (OSError,ValueError):
        return {}
def publish(managed,preference,verified,message,sleeping=False,original_preference=None):
    temp=ROOT/"status.new"
    with temp.open("w") as f:
        json.dump(dict(managed=managed,preference=preference,verified=verified,
                       message=message,sleeping=sleeping,original_preference=original_preference),f)
        f.write("\n")
    temp.chmod(0o644)
    temp.replace(ROOT/"status.json")
def command(*args):
    return subprocess.check_output(args,text=True,timeout=4,stderr=subprocess.DEVNULL).strip()
def eligible(minimum=HARD_MINIMUM):
    try:
        if read(POWER/"ADP1/online")!="0":return False
        for n in ("BAT1","BAT2"):
            p=POWER/n
            if read(p/"present")!="1" or not minimum<=int(read(p/"capacity"))<=100:return False
        args=("/usr/bin/busctl","--system","get-property","org.surface.dtx","/org/surface/dtx","org.surface.dtx")
        properties=command(*args,"Base","LatchStatus","DeviceMode").splitlines()
        return (len(properties)==3 and properties[0].startswith('(ssy) "attached" ')
                and properties[1:]==['s "closed"', 's "laptop"'])
    except (OSError,ValueError,subprocess.SubprocessError):
        return False

@contextmanager
def controller():
    loaded=False
    try:
        if not pathlib.Path("/sys/module/surface_aggregator_cdev").is_dir():
            subprocess.run(["/usr/bin/modprobe","surface_aggregator_cdev"],check=True,timeout=5)
            loaded=True
        for _ in range(20):
            if DEV.exists():break
            time.sleep(.1)
        st=DEV.stat()
        if not stat.S_ISCHR(st.st_mode) or st.st_uid!=0 or st.st_mode & 0o077:
            raise RuntimeError("Raw SSAM device is not root-only")
        with DEV.open("r+b",buffering=0) as dev:
            yield dev
    finally:
        if loaded:
            subprocess.run(["/usr/bin/rmmod","surface_aggregator_cdev"],check=True,timeout=5)

def request(dev,cid,payload=b"",length=0):
    if (cid,payload,length) not in ((0x50,b"",4),(0x5c,b"",1),
                         (0x51,struct.pack("<I",0),0),(0x51,struct.pack("<I",1),0),(0x51,struct.pack("<I",2),0)):
        raise RuntimeError("Invalid request")
    inp=ctypes.create_string_buffer(payload) if payload else None
    out=ctypes.create_string_buffer(length) if length else None
    b=bytearray(struct.pack(FMT,2,1,cid,0,int(bool(length)),0,
        ctypes.addressof(inp) if inp else 0,len(payload),ctypes.addressof(out) if out else 0,length))
    fcntl.ioctl(dev.fileno(),0xc028a501,b,True)
    fields=struct.unpack(FMT,b)
    if fields[5]!=0 or fields[9]!=length:raise RuntimeError("Unexpected controller response")
    return int.from_bytes(out.raw,"little") if out else None
def get(dev):return request(dev,0x5c,length=1)
def set_verified(dev,pref):
    if get(dev)==pref:return
    request(dev,0x51,struct.pack("<I",pref))
    for _ in range(5):
        time.sleep(.5)
        if get(dev)==pref:return
    raise RuntimeError("Preference readback failed")

def active_local_user():
    try:
        session=command("/usr/bin/loginctl","show-seat","seat0","-p","ActiveSession","--value")
        if not session or session in ("-","unknown"):
            return False
        raw=command("/usr/bin/loginctl","show-session",session,
                    "-p","Active","-p","Class","-p","Remote","-p","Seat")
        values=dict(line.split("=",1) for line in raw.splitlines() if "=" in line)
        if any(key not in values for key in ("Active","Class","Remote","Seat")):
            return None
        return (values["Active"]=="yes" and values["Class"]=="user"
                and values["Remote"]=="no" and values["Seat"]=="seat0")
    except (OSError,ValueError,subprocess.SubprocessError):
        return None

def apply(op):
    old=state()
    managed=old.get("managed") is True
    sleeping=old.get("sleeping") is True
    # Legacy managed records could only have been acquired from preference 2.
    baseline=old.get("original_preference",2) if managed else None
    if managed and baseline not in (0,2):
        raise RuntimeError("Unknown original preference; refusing to write")
    if op=="release-idle":
        # Fail closed if session state cannot be verified; an active user owns policy.
        if active_local_user() is not False or not managed:
            return
        op="release"
    if op=="sleep-post":
        publish(managed,old.get("preference"),not managed and old.get("verified") is True,
                "Resume: reconciliation pending",False,baseline)
        return
    if op=="sleep-pre":
        sleeping=True
        publish(managed,old.get("preference"),False,"Preparing for sleep",True,baseline)
    elif sleeping and op!="release":
        return
    if op in ("balance","preserve") and not eligible(HARD_MINIMUM):op="release"
    releasing=op in ("release","sleep-pre")
    if releasing and not managed:
        publish(False,None,True,"Firmware default (unmanaged)",sleeping)
        return
    if not supported():
        raise RuntimeError("Unsupported model or firmware")
    with controller() as dev:
        if request(dev,0x50,length=4)!=2:raise RuntimeError("Unexpected capability mask")
        actual=get(dev)
        if actual not in (0,1,2):raise RuntimeError(f"Unexpected existing preference: {actual}")
        if not managed:
            if actual not in (0,2):
                raise RuntimeError("Existing preference not owned by SurfaceCTL")
            baseline=actual
        elif actual==0:
            # The controller has already returned to its neutral initial state.
            # Do not reinstate an obsolete pre-reset preference.
            baseline=0
        target=baseline if releasing else (1 if op=="balance" else 2)
        publish(True,actual,False,"Applying preference",sleeping,baseline)
        try:
            set_verified(dev,target)
            if not releasing and not eligible(HARD_MINIMUM):
                target=baseline
                set_verified(dev,target)
                releasing=True
        except Exception:
            try:
                set_verified(dev,baseline)
                publish(False,baseline,True,"Restored after request failure",sleeping)
            except Exception:
                publish(True,None,False,"RESTORATION NOT VERIFIED",sleeping,baseline)
            raise
        publish(not releasing,target,True,
                "Original firmware preference restored" if releasing else
                ("Balancing" if target==1 else "Tablet preservation"),
                sleeping,None if releasing else baseline)

def interrupted(signum,frame):
    raise RuntimeError("Helper interrupted")

def main():
    if os.geteuid()!=0 or len(sys.argv)!=2 or sys.argv[1] not in OPS:
        raise SystemExit("Invalid root helper invocation")
    signal.signal(signal.SIGTERM,interrupted)
    signal.signal(signal.SIGINT,interrupted)
    ROOT.mkdir(mode=0o755,exist_ok=True)
    st=ROOT.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode & 0o022:
        raise SystemExit("Unsafe runtime directory")
    ROOT.chmod(0o755)
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:apply(sys.argv[1])
        except Exception as e:
            old=state()
            if not (old.get("verified") is True and old.get("managed") is False
                    and old.get("message")=="Restored after request failure"):
                publish(old.get("managed") is True,old.get("preference"),False,str(e),
                        old.get("sleeping") is True,old.get("original_preference",
                        2 if old.get("managed") is True else None))
            raise
if __name__=="__main__":main()
