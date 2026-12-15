#!/usr/bin/python3
"""Check the exact installed ABI; never compile or download as a pacman hook."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PLUGIN = Path("/usr/lib/qt6/plugins/konsoleplugins/surfacectl_konsole_enter.so")
RECEIPT = Path("/var/lib/surfacectl/konsole-enter/build.json")

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def check(plugin, receipt):
    version = subprocess.check_output(["/usr/bin/pacman", "-Q", "konsole"], text=True).strip()
    if receipt["package"] != version:
        raise RuntimeError("Konsole package version changed")
    if digest(plugin) != receipt["plugin"]:
        raise RuntimeError("plugin checksum changed")
    expected = {f"/usr/lib/libkonsole{name}.so.{receipt['version']}" for name in ("app", "private")}
    if set(receipt["libraries"]) != expected:
        raise RuntimeError("unexpected ABI receipt")
    for path, value in receipt["libraries"].items():
        if digest(path) != value:
            raise RuntimeError("Konsole library changed: "+path)

def main():
    if len(sys.argv) == 3:
        check(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()))
        print("SurfaceCTL Enter: plugin and installed ABI verified")
        return 0
    if len(sys.argv) != 1:
        return 2
    if not PLUGIN.exists():
        return 0
    try:
        check(PLUGIN, json.loads(RECEIPT.read_text()))
        print("SurfaceCTL Enter: compatible build verified")
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as e:
        print("WARNING: SurfaceCTL Enter requires rebuild: "+str(e), file=sys.stderr)
        print("Use Desktop/KonsoleEnter/rebuild.sh as a regular user; no packages were held.", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
