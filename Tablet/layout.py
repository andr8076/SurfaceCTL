#!/usr/bin/python3
"""SurfaceCTL: event-driven Plasma tablet layout with per-user restoration."""
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib, Gio
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from orientation import enforce_laptop_orientation, has_active_local_wayland_session

KWIN = "org.kde.KWin"
PATH = "/org/kde/KWin"
MODE = "org.kde.KWin.TabletModeManager"
DECOR = "org.kde.kdecoration2"
STATE_SCHEMA = "surfacectl-tablet-layout-v1"
MISSING_VALUE = "__SURFACECTL_TABLET_KEY_ABSENT_9B78E3__"

SETTINGS = {
    "breeze-button-size": ("breezerc", "Windeco", "ButtonSize", "ButtonLarge"),
    "kwin-button-order": ("kwinrc", DECOR, "ButtonsOnRight", "H__I___A___X__"),
}


def state_path():
    configured = os.environ.get("XDG_STATE_HOME")
    state_home = Path(configured) if configured else Path.home() / ".local" / "state"
    if not state_home.is_absolute():
        raise RuntimeError("XDG_STATE_HOME must be an absolute path")
    return state_home / "surfacectl" / "tablet" / "layout-state.json"


def command(*args):
    subprocess.run(args, check=True, timeout=10)


def config(file, group, key, value):
    args = ["kwriteconfig6", "--notify", "--file", file, "--group", group, "--key", key]
    if value is None:
        args.append("--delete")
    else:
        args.append(value)
    command(*args)


def read_config(file, group, key):
    result = subprocess.run(
        [
            "kreadconfig6", "--file", file, "--group", group,
            "--key", key, "--default", MISSING_VALUE,
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    value = result.stdout[:-1] if result.stdout.endswith("\n") else result.stdout
    if value == MISSING_VALUE:
        return {"present": False, "value": ""}
    return {"present": True, "value": value}


def load_saved_layout():
    path = state_path()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(saved, dict) or saved.get("schema") != STATE_SCHEMA:
        raise RuntimeError(f"Unrecognized saved tablet layout state: {path}")
    values = saved.get("settings")
    if not isinstance(values, dict) or set(values) != set(SETTINGS):
        raise RuntimeError(f"Incomplete saved tablet layout state: {path}")
    for value in values.values():
        if (
            not isinstance(value, dict)
            or not isinstance(value.get("present"), bool)
            or not isinstance(value.get("value"), str)
        ):
            raise RuntimeError(f"Invalid saved tablet layout state: {path}")
    return saved


def save_layout_state(saved):
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=".layout-state-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(saved, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def reconfigure(bus):
    if bus is None:
        return
    try:
        bus.get_object(KWIN, "/KWin").reconfigure(dbus_interface=KWIN, timeout=10)
    except dbus.DBusException as exc:
        print(f"KWin reconfigure unavailable: {exc}", file=sys.stderr, flush=True)


def restore_saved_layout(bus=None):
    saved = load_saved_layout()
    if saved is None:
        return False

    for name, (file, group, key, _tablet_value) in SETTINGS.items():
        original = saved["settings"][name]
        config(file, group, key, original["value"] if original["present"] else None)

    reconfigure(bus)
    state_path().unlink()
    return True


def apply(bus, tablet):
    if tablet:
        saved = load_saved_layout()
        if saved is None:
            saved = {
                "schema": STATE_SCHEMA,
                "settings": {
                    name: read_config(file, group, key)
                    for name, (file, group, key, _tablet_value) in SETTINGS.items()
                },
            }
            # Save before changing KWin settings so a failed update can be restored.
            save_layout_state(saved)

        for file, group, key, tablet_value in SETTINGS.values():
            config(file, group, key, tablet_value)
        reconfigure(bus)
        print("Applied tablet window button layout", flush=True)
        return

    if restore_saved_layout(bus):
        print("Restored this user's original window button layout", flush=True)


def session_bus():
    try:
        return dbus.SessionBus()
    except dbus.DBusException as exc:
        print(f"Session bus unavailable: {exc}", file=sys.stderr, flush=True)
        return None


def main():
    DBusGMainLoop(set_as_default=True)
    if "--restore" in sys.argv:
        restore_saved_layout(session_bus())
        return

    bus = session_bus()
    if bus is None:
        raise RuntimeError("The graphical session D-Bus is unavailable")

    loop = GLib.MainLoop()
    last = None
    pending = None

    def tablet_mode():
        return bool(
            bus.get_object(KWIN, PATH).Get(
                MODE,
                "tabletMode",
                dbus_interface="org.freedesktop.DBus.Properties",
                timeout=5,
            )
        )

    def check_orientation():
        nonlocal pending
        pending = None
        try:
            if not has_active_local_wayland_session():
                return False
            enforce_laptop_orientation(tablet_mode)
        except Exception as exc:
            print(f"Orientation synchronization failed: {exc}", file=sys.stderr, flush=True)
        return False

    def queue_orientation(delay=250):
        nonlocal pending
        if pending is None:
            pending = GLib.timeout_add(delay, check_orientation)

    def settled_check():
        queue_orientation()
        return False

    def transition_checks():
        queue_orientation()
        # Bounded follow-ups cover asynchronous KWin output restoration.
        for delay in (1000, 3000):
            GLib.timeout_add(delay, settled_check)

    def sync(*args, **kwargs):
        nonlocal last
        try:
            state = tablet_mode()
            if last != state:
                transition_checks()
                apply(bus, state)
                last = state
        except Exception as exc:
            last = None
            print(f"Layout synchronization failed: {exc}", file=sys.stderr, flush=True)
        return False

    def changed(*args, **kwargs):
        GLib.idle_add(sync)
        transition_checks()

    def owner_changed(name, old, new):
        nonlocal last
        if new:
            last = None
            GLib.timeout_add(1000, sync)
            transition_checks()

    bus.add_signal_receiver(
        changed,
        signal_name="tabletModeChanged",
        dbus_interface=MODE,
        path=PATH,
        bus_name=KWIN,
    )
    bus.add_signal_receiver(
        owner_changed,
        signal_name="NameOwnerChanged",
        dbus_interface="org.freedesktop.DBus",
        arg0=KWIN,
    )

    # Watch the directory because KWin atomically replaces its output file.
    config_home = os.environ.get("XDG_CONFIG_HOME")
    config_dir = Path(config_home) if config_home else Path.home() / ".config"
    if not config_dir.is_absolute():
        raise RuntimeError("XDG_CONFIG_HOME must be an absolute path")
    monitor = Gio.File.new_for_path(str(config_dir)).monitor_directory(
        Gio.FileMonitorFlags.WATCH_MOVES, None
    )

    def output_changed(_monitor, file, other, _event):
        if any(
            candidate is not None
            and candidate.get_basename() == "kwinoutputconfig.json"
            for candidate in (file, other)
        ):
            queue_orientation()

    monitor.connect("changed", output_changed)

    def resumed(sleeping):
        if not sleeping:
            transition_checks()
            GLib.idle_add(sync)

    try:
        system_bus = dbus.SystemBus()
        system_bus.add_signal_receiver(
            resumed,
            signal_name="PrepareForSleep",
            dbus_interface="org.freedesktop.login1.Manager",
            bus_name="org.freedesktop.login1",
            path="/org/freedesktop/login1",
        )
    except dbus.DBusException as exc:
        print(f"Resume signal unavailable: {exc}", file=sys.stderr, flush=True)

    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(
            GLib.PRIORITY_DEFAULT, sig, lambda: (loop.quit(), False)[1]
        )

    transition_checks()
    sync()
    loop.run()


if __name__ == "__main__":
    main()
