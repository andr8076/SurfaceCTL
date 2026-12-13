#!/usr/bin/python3
"""Stop this user's Waydroid session only when no other local desktop is logged in."""
import os
import subprocess
import sys


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=5)


def session_properties(session):
    result = run(
        "/usr/bin/loginctl", "show-session", session,
        "-p", "User", "-p", "Class", "-p", "Remote", "-p", "Seat", "-p", "Type",
    )
    if result.returncode:
        return None
    values = dict(
        line.split("=", 1)
        for line in result.stdout.splitlines()
        if "=" in line
    )
    required = ("User", "Class", "Remote", "Seat", "Type")
    return values if all(key in values for key in required) else None


def main():
    if os.geteuid() == 0:
        raise SystemExit("Run from the desktop user session")

    listed = run("/usr/bin/loginctl", "list-sessions", "--no-legend", "--no-pager")
    if listed.returncode:
        print("Keeping Waydroid running: could not enumerate login sessions", flush=True)
        return 0

    own_graphical = 0
    other_graphical = 0
    for line in listed.stdout.splitlines():
        fields = line.split()
        if not fields:
            continue
        values = session_properties(fields[0])
        if values is None:
            print("Keeping Waydroid running: could not verify every login session", flush=True)
            return 0
        if (values.get("Class") != "user" or values.get("Remote") != "no"
                or not values.get("Seat") or values.get("Type") not in ("wayland", "x11")):
            continue
        if values.get("User") == str(os.getuid()):
            own_graphical += 1
        else:
            other_graphical += 1

    if own_graphical != 1 or other_graphical:
        print("Keeping Waydroid running while another local graphical session exists", flush=True)
        return 0

    result = run("/usr/bin/waydroid", "session", "stop")
    if result.returncode:
        message = result.stderr.strip() or "Waydroid session stop failed"
        print(message, file=sys.stderr, flush=True)
        return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
