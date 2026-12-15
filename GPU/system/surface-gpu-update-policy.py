#!/usr/bin/python3
"""Preserve a reviewed RTD3 boot configuration across unchanged GPU stacks."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path("/var/lib/surfacectl/gpu-rtd3")
STATUS = ROOT / "status.json"
ENTRY = Path("/boot/loader/entries/linux-surface.conf")
TEST = ENTRY.with_name("surface-rtd3-test.conf")
SAFE = ENTRY.with_name("surface-gpu-safe.conf")
MARK = Path("/run/surface-gpu-update-reboot-required")
PARAM = "nvidia.NVreg_DynamicPowerManagement=0x02"
PREFIX = "nvidia.NVreg_DynamicPowerManagement="
KERNEL = "7.3.6-arch1-1-surface"
BUILDS = {"3411ed152efef64a00e8a8c548788e144f8f550c",
          "61c686e2ab7d62b0129ee6042f327ab23e053019"}
MODULES = ("nvidia", "nvidia_modeset", "nvidia_drm", "nvidia_uvm", "nvidia_peermem")
GPU = Path("/sys/bus/pci/devices/0000:02:00.0")

def run(*args):
    return subprocess.check_output(args, text=True, timeout=30).strip()

def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def fingerprint():
    kernel = os.uname().release
    files = [Path("/boot/vmlinuz-linux-surface"),
             Path("/boot/initramfs-linux-surface.img")]
    for name in MODULES:
        files.append(Path(run("/usr/bin/modinfo", "-k", kernel, "-n", name)))
    # Include effective module configuration, without considering unrelated
    # tools such as DKMS itself to be a driver build.
    packages = [line for line in run("/usr/bin/pacman", "-Q").splitlines()
                if re.match(r"^(linux-surface(?:-headers)?|nvidia[^ ]*|lib32-nvidia[^ ]*|linux-firmware-nvidia) ", line)]
    if not any(x.startswith("linux-surface ") for x in packages):
        raise RuntimeError("Surface kernel package not found")
    return {"kernel": kernel, "files": {str(p): digest(p) for p in files},
            "packages": packages,
            "modprobe": hashlib.sha256(run("/usr/bin/modprobe", "-c").encode()).hexdigest()}

def options(text):
    rows = [line for line in text.splitlines() if re.match(r"^options\s+", line)]
    if len(rows) != 1:
        raise RuntimeError("Expected one boot options line")
    return rows[0].split()[1:]

def with_rtd3(text, enabled):
    options(text)
    def replace(m):
        words = [x for x in m.group(2).split() if not x.startswith(PREFIX)]
        if enabled:
            words.append(PARAM)
        return m.group(1) + " ".join(words)
    return re.sub(r"^(options\s+)([^\n]*)", replace, text, flags=re.M)

def atomic(path, text, mode=0o600):
    fd, name = tempfile.mkstemp(prefix=".surface-rtd3-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            os.fchmod(f.fileno(), mode)
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        # FAT may reject directory fsync; global sync also covers the ESP.
        os.sync()
    finally:
        if os.path.exists(name):
            os.unlink(name)

def publish(state, detail, **extra):
    ROOT.mkdir(mode=0o755, parents=True, exist_ok=True)
    atomic(STATUS, json.dumps(dict(state=state, detail=detail, **extra))+"\n", 0o644)
    print("Surface GPU: "+detail, flush=True)

def read_status():
    try:
        return json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return {}

def boot_id():
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()

def decide(before, after, entry_hash, current_boot):
    return (before.get("state") == "pending" and before.get("boot") == current_boot
            and before.get("fingerprint") == after and before.get("entry_hash") == entry_hash
            and before.get("restore") is True)

def pre():
    old = read_status()
    text = ENTRY.read_text()
    armed = PARAM in options(text)
    restore = armed and old.get("state") == "armed" and old.get("fingerprint") is not None
    fp = None
    if restore:
        try:
            fp = fingerprint()
            restore = fp == old["fingerprint"]
        except (OSError, subprocess.SubprocessError, RuntimeError) as e:
            print(f"Surface GPU: pre-update fingerprint unavailable: {e}", flush=True)
            restore = False
    # Publish before touching the ESP. An interrupted or failed transaction
    # remains visibly pending and never gets silently rearmed.
    if armed or TEST.exists() or PARAM in Path("/proc/cmdline").read_text().split() or old.get("state") in ("pending", "review"):
        publish("pending", "GPU update in progress; RTD3 temporarily disarmed. Review required if interrupted.",
                fingerprint=fp, restore=restore, boot=boot_id(), entry_hash=None,
                marker_existed=MARK.exists())
    else:
        run("/usr/local/libexec/surface-gpu-disarm-update")
        return
    run("/usr/local/libexec/surface-gpu-disarm-update")
    pending = read_status()
    pending["entry_hash"] = digest(ENTRY)
    atomic(STATUS, json.dumps(pending)+"\n", 0o644)

def post():
    old = read_status()
    if old.get("state") != "pending":
        return
    try:
        fp = fingerprint()
        same = decide(old, fp, digest(ENTRY), boot_id())
    except (OSError, subprocess.SubprocessError, RuntimeError) as e:
        print(f"Surface GPU: post-update verification unavailable: {e}", flush=True)
        same = False
    if not same:
        publish("review", "NVIDIA power saving needs revalidation after a changed or unverified GPU stack. GPU driver remains unpinned; normal boot uses safe policy.")
        return
    atomic(ENTRY, with_rtd3(ENTRY.read_text(), True))
    if not old.get("marker_existed"):
        MARK.unlink(missing_ok=True)
    publish("armed", "GPU stack unchanged; validated RTD3 configuration restored automatically.", fingerprint=fp)

def loaded_build():
    data = (Path("/sys/module/nvidia/notes/.note.gnu.build-id")).read_bytes()
    return data[16:].hex()

def arm():
    if os.uname().release != KERNEL or loaded_build() not in BUILDS:
        raise RuntimeError("Unreviewed kernel or NVIDIA build")
    if PARAM not in Path("/proc/cmdline").read_text().split():
        raise RuntimeError("Boot the reviewed RTD3 test configuration first")
    if (GPU/"vendor").read_text().strip() != "0x10de" or (GPU/"device").read_text().strip() != "0x1f36":
        raise RuntimeError("Unexpected GPU")
    if (GPU/"power/runtime_status").read_text().strip() != "suspended" or (GPU/"power_state").read_text().strip() != "D3cold":
        raise RuntimeError("GPU has not reached D3cold")
    if "DynamicPowerManagement: 2" not in Path("/proc/driver/nvidia/params").read_text().splitlines():
        raise RuntimeError("RTD3 not enabled")
    if MARK.exists() or Path("/run/surface-gpu-recovery/reboot-required").exists():
        raise RuntimeError("GPU update or recovery pending")
    # Verify disk build matches running module, not only the package version.
    for name in MODULES:
        note = Path("/sys/module")/name/"notes/.note.gnu.build-id"
        if not note.exists():
            if name == "nvidia_peermem":
                continue
            raise RuntimeError("Missing loaded module: "+name)
        module = run("/usr/bin/modinfo", "-n", name)
        with tempfile.NamedTemporaryFile() as f:
            subprocess.run(["/usr/bin/zstd", "-dc", module], stdout=f, check=True, timeout=30)
            notes = run("/usr/bin/readelf", "-n", f.name)
            if f"Build ID: {note.read_bytes()[16:].hex()}" not in notes:
                raise RuntimeError("On-disk module differs from loaded build: "+name)
    fp = fingerprint()
    if PARAM in options(SAFE.read_text()):
        raise RuntimeError("Safe boot entry must remain unarmed")
    atomic(ENTRY, with_rtd3(ENTRY.read_text(), True))
    run("/usr/bin/bootctl", "set-default", ENTRY.name)
    run("/usr/bin/bootctl", "set-oneshot", "")
    TEST.unlink(missing_ok=True)
    os.sync()
    publish("armed", "Verified D3cold; RTD3 enabled for normal boots.", fingerprint=fp)

def main():
    if os.geteuid() != 0 or sys.argv[1:] not in (["pre"], ["post"], ["arm"]):
        raise SystemExit("Root required: pre | post | arm")
    run("/usr/bin/mountpoint", "-q", "/boot")
    ROOT.mkdir(mode=0o755, parents=True, exist_ok=True)
    with (ROOT/"policy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            if sys.argv[1] == "pre":
                pre()  # The existing disarm helper takes the DTX lock.
            else:
                with Path("/run/surface-dtx-gpu.lock").open("a") as gpu_lock:
                    fcntl.flock(gpu_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    {"post": post, "arm": arm}[sys.argv[1]]()
        except Exception as e:
            if sys.argv[1] == "post":
                publish("review", f"GPU update verification failed; RTD3 requires review: {e}")
            raise

if __name__ == "__main__":
    main()
