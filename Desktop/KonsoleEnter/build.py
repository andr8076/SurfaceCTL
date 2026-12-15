#!/usr/bin/env python3
"""Build a version-matched plugin against a configured upstream Konsole tree."""
import argparse
import json
import hashlib
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

def output(*args):
    return subprocess.check_output(args, text=True).strip()

def installed_version():
    version = output("pacman", "-Q", "konsole").split()[1]
    version = version.split(":")[-1].rsplit("-", 1)[0]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise RuntimeError("Unrecognised Konsole version: " + version)
    return version

def build(base, destination):
    version = installed_version()
    package = output("pacman", "-Q", "konsole")
    base = base.resolve()
    # This plugin uses Konsole's private ABI. Never merely change its metadata.
    expected = output("git", "-C", str(base), "rev-parse", f"v{version}^{{commit}}")
    if output("git", "-C", str(base), "rev-parse", "HEAD") != expected:
        raise RuntimeError("Source checkout is not the installed Konsole release")
    if output("git", "-C", str(base), "status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("Upstream tracked source files are modified")
    project = Path(__file__).resolve().parent
    commands = output("ninja", "-C", str(base/"build"), "-t", "commands", "konsole_quickcommandsplugin")
    line = next(x for x in commands.splitlines() if "quickcommandsplugin.cpp.o -c" in x)
    args = shlex.split(line)
    flags = [x for x in args[1:args.index("-MD")]
             if not x.startswith("-DKPLUGINFACTORY_PLUGIN_CLASS_INTERNAL_NAME=")
             and x != "-Dkonsole_quickcommandsplugin_EXPORTS"]
    flags += ["-DKPLUGINFACTORY_PLUGIN_CLASS_INTERNAL_NAME=surfacectl_konsole_enter_factory"]
    libraries = [Path(f"/usr/lib/libkonsole{name}.so.{version}") for name in ("app", "private")]
    for lib in libraries:
        if not lib.is_file() or output("pacman", "-Qoq", str(lib)) != "konsole":
            raise RuntimeError(f"Matching packaged library required: {lib}")
    fingerprints = {str(lib): hashlib.sha256(lib.read_bytes()).hexdigest() for lib in libraries}
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="surfacectl-konsole-") as raw:
        work = Path(raw)
        (work/"enter.cpp").write_text((project/"enter.cpp").read_text())
        metadata = json.loads((project/"enter.json").read_text())
        metadata["KPlugin"]["Version"] = version
        (work/"enter.json").write_text(json.dumps(metadata))
        flags += ["-I"+str(work)]
        mocflags = []
        i = 0
        while i < len(flags):
            x = flags[i]
            if x == "-isystem":
                mocflags.append("-I"+flags[i+1])
                i += 2
                continue
            if x.startswith(("-I", "-D")):
                mocflags.append(x)
            i += 1
        subprocess.run(["/usr/lib/qt6/moc", *mocflags, str(work/"enter.cpp"),
                        "-o", str(work/"enter.moc")], check=True)
        subprocess.run(["/usr/bin/c++", *flags, "-shared", "-Wl,-z,defs",
                        str(work/"enter.cpp"), *map(str,libraries), "-lKF6XmlGui",
                        "-lKF6CoreAddons", "-lQt6Widgets", "-lQt6Gui", "-lQt6Core",
                        "-o", str(work/"plugin.so")], check=True)
        if output("pacman", "-Q", "konsole") != package or any(hashlib.sha256(Path(lib).read_bytes()).hexdigest() != digest for lib, digest in fingerprints.items()):
            raise RuntimeError("Konsole changed during the build")
        destination.write_bytes((work/"plugin.so").read_bytes())
        receipt = {"package": package, "version": version, "source_commit": expected,
                   "libraries": fingerprints, "plugin": hashlib.sha256(destination.read_bytes()).hexdigest()}
        destination.with_suffix(".json").write_text(json.dumps(receipt, indent=2)+"\n")
    print(f"Built SurfaceCTL Enter for Konsole {version}: {destination}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.source, args.output)
