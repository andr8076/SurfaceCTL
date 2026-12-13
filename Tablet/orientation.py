"""Laptop orientation invariant for the Surface internal panel.

KWin owns sensor rotation in tablet mode; its saved output transform may
otherwise survive the transition back to laptop mode. Display changes are
restricted to this account's active local Wayland session on seat0.
"""
import json
import os
import subprocess

PANEL = "eDP-1"
NORMAL = 1  # KScreen Output::Rotation::None


def has_active_local_wayland_session(run=subprocess.run):
    try:
        sessions = run(
            ["loginctl", "list-sessions", "--no-legend", "--no-pager"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return False

    current_uid = str(os.getuid())
    for line in sessions.stdout.splitlines():
        fields = line.split()
        if not fields:
            continue
        try:
            result = run(
                [
                    "loginctl", "show-session", fields[0],
                    "--property=User", "--property=Seat", "--property=Type",
                    "--property=Active", "--property=Remote",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            continue

        properties = {}
        for item in result.stdout.splitlines():
            if "=" in item:
                name, value = item.split("=", 1)
                properties[name] = value
        if (
            properties.get("User") == current_uid
            and properties.get("Seat") == "seat0"
            and properties.get("Type") == "wayland"
            and properties.get("Active") == "yes"
            and properties.get("Remote") == "no"
        ):
            return True
    return False


def enforce_laptop_orientation(is_tablet, run=subprocess.run):
    if is_tablet():
        return False
    result = run(
        ["kscreen-doctor", "-j"],
        check=True,
        timeout=5,
        capture_output=True,
        text=True,
    )
    panel = next(
        (
            output
            for output in json.loads(result.stdout)["outputs"]
            if output.get("name") == PANEL
            and output.get("connected")
            and output.get("enabled")
        ),
        None,
    )
    if panel is None or panel["rotation"] == NORMAL or is_tablet():
        return False
    run(
        ["kscreen-doctor", f"output.{PANEL}.rotation.none"],
        check=True,
        timeout=5,
        capture_output=True,
        text=True,
    )
    print("Restored internal panel landscape in laptop mode", flush=True)
    return True
