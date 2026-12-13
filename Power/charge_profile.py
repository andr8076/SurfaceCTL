"""Low-charge AC profile exception; uses a scoped power-profiles-daemon hold."""
from backend import run
from presentation import combined_charge
from hwp_profile import BUS, OBJECT
import time

APP = "org.surfacectl.Power.Charging"
REASON = "Prioritize battery charging"
PROFILES = {"power-saver", "balanced", "performance"}

def charge_percent(batteries, base_state):
    return combined_charge([b for b in batteries if b.get("id") in ("BAT1", "BAT2")
                            and not (base_state == "detached" and b.get("id") == "BAT2")])

class ProfileBus:
    def __init__(self):
        self.connection = None

    def call(self, interface, method, signature, values):
        from gi.repository import Gio, GLib
        if self.connection is None or self.connection.is_closed():
            self.connection = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        return self.connection.call_sync(BUS, OBJECT, interface, method,
            GLib.Variant(signature, values), None, Gio.DBusCallFlags.NONE, 2000, None).unpack()

    def get(self, name):
        return self.call("org.freedesktop.DBus.Properties", "Get", "(ss)", (BUS, name))[0]

    def hold(self):
        return self.call(BUS, "HoldProfile", "(sss)", ("power-saver", REASON, APP))[0]

    def release(self, cookie):
        self.call(BUS, "ReleaseProfile", "(u)", (cookie,))

    def set(self, profile):
        from gi.repository import GLib
        self.call("org.freedesktop.DBus.Properties", "Set", "(ssv)",
                  (BUS, "ActiveProfile", GLib.Variant("s", profile)))

def kde_profile(ac):
    return run("kreadconfig6", "--file", "powerdevilrc", "--group", "AC" if ac else "Battery",
               "--group", "Performance", "--key", "PowerProfile")

class ChargeProfile:
    def __init__(self, bus=None, preferred=kde_profile):
        self.bus = bus if bus is not None else ProfileBus()
        self.preferred = preferred
        self.cookie = None
        self.engaged = False
        self.last_error = 0
        self.status = {}

    def sync(self, settings, ac, batteries, base_state):
        percent = charge_percent(batteries, base_state)
        threshold = settings["charge_profile_percent"]
        enabled = settings["charge_profile_enabled"]
        # Retain an existing protection on a transient missing charge/source reading.
        required = enabled and ac is not False and (
            self.engaged if ac is None or percent is None else percent < threshold)
        self.status = dict(active=False, percent=percent, threshold=threshold, message="")
        if not required and not self.engaged:
            return
        try:
            holds = self.bus.get("ActiveProfileHolds")
            held = any(h.get("ApplicationId") == APP for h in holds)
            if required:
                if not held or self.cookie is None:
                    self.cookie = self.bus.hold()
                self.engaged = True
                self.status["active"] = self.bus.get("ActiveProfile") == "power-saver"
                self.status["message"] = (
                    f"Charging protection until {threshold}%" if self.status["active"]
                    else "Charging protection requested; profile not yet active")
            else:
                if held and self.cookie is not None:
                    self.bus.release(self.cookie)
                self.cookie = None
                # A hold can restore the old profile, including Performance after unplugging.
                # Respect other applications' holds and leave ordinary profile changes alone.
                if ac is not None and not self.bus.get("ActiveProfileHolds"):
                    preferred = self.preferred(ac)
                    current = self.bus.get("ActiveProfile")
                    if preferred in PROFILES and current != preferred:
                        self.bus.set(preferred)
                self.engaged = False
        except Exception as exc:
            self.status["message"] = "Charging profile change unavailable; retrying"
            now = time.monotonic()
            if self.last_error == 0 or now - self.last_error >= 60:
                print(f"Charging profile: {exc}", flush=True)
                self.last_error = now
