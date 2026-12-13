"""Synchronize HWP using the existing SurfaceCTL event loop; no resident worker."""
from pathlib import Path
import subprocess
import time

HWP = Path("/sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost")
UNIT = "surfacectl-hwp-profile.service"
INSTALLED = Path("/etc/systemd/system") / UNIT
BUS = "org.freedesktop.UPower.PowerProfiles"
OBJECT = "/org/freedesktop/UPower/PowerProfiles"

def desired(profile):
    return "1" if profile == "performance" else "0"

class HwpProfile:
    def __init__(self):
        self.proxy = None
        self.GLib = None
        self.last_error = 0
        self.last_request = 0
        self.retry_source = None
        self.retry_until = 0

    def connect(self):
        if self.proxy is not None or not INSTALLED.is_file() or not HWP.is_file():
            return
        from gi.repository import Gio, GLib
        self.GLib = GLib
        self.proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None,
            BUS, OBJECT, BUS, None)
        self.proxy.connect("g-properties-changed", self.changed)
        self.proxy.connect("notify::g-name-owner", self.changed)

    def changed(self, *_):
        # A profile change can arrive while a previous oneshot is still exiting.
        # Reconcile briefly after every signal, even if the flag currently matches.
        self.retry_until = time.monotonic() + 2.0
        self.sync()
        self.schedule_retry()

    def schedule_retry(self):
        if self.GLib is not None and self.retry_source is None:
            self.retry_source = self.GLib.timeout_add(125, self.retry)

    def retry(self):
        self.retry_source = None
        self.sync()
        if time.monotonic() < self.retry_until:
            self.schedule_retry()
        return False

    def sync(self):
        try:
            self.connect()
            if self.proxy is None:
                return
            value = self.proxy.get_cached_property("ActiveProfile")
            profile = value.unpack() if value is not None and self.proxy.get_name_owner() else None
            if HWP.read_text().strip() == desired(profile):
                return
            # Coalesce duplicate requests without dropping the pending reconciliation.
            now = time.monotonic()
            if now - self.last_request < 0.1:
                self.retry_until = max(self.retry_until, now + 0.3)
                self.schedule_retry()
                return
            self.last_request = now
            p = subprocess.run(
                ["/usr/bin/systemctl", "--no-ask-password", "--no-block", "start", UNIT],
                capture_output=True, text=True, timeout=3)
            if p.returncode:
                raise RuntimeError(p.stderr.strip() or "HWP helper start failed")
        except Exception as exc:
            now = time.monotonic()
            if now - self.last_error >= 60 or self.last_error == 0:
                print(f"HWP profile synchronization deferred: {exc}", flush=True)
                self.last_error = now

    def wait(self, seconds):
        # Dispatch D-Bus callbacks while the existing policy loop would otherwise sleep.
        if self.GLib is None or self.proxy is None:
            time.sleep(seconds)
            return
        loop = self.GLib.MainLoop()
        def finish():
            loop.quit()
            return False
        self.GLib.timeout_add(max(1, int(seconds * 1000)), finish)
        loop.run()
