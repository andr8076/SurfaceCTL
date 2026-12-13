"""Pure, side-effect-free power policy."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Snapshot:
    locked: bool | None
    ac: bool | None
    now: float
    can_hibernate: bool = False
    can_suspend_then_hibernate: bool = False
    can_suspend: bool = False
    display_off: bool | None = None

@dataclass(frozen=True)
class Decision:
    action: str
    remaining: int | None
    reason: str

def inactive(s, settings):
    return s.locked is True or (s.locked is False and settings.get("count_screen_off", True) and s.display_off is True)

class PowerPolicy:
    def __init__(self, settings):
        self.settings = settings
        self.locked_since = None
        self.last = None

    def evaluate(self, s: Snapshot) -> Decision:
        if self.last is not None and (s.now - self.last > 30 or s.now < self.last):
            self.locked_since = None
        self.last = s.now
        if not self.settings["enabled"]:
            self.locked_since = None
            return Decision("none", None, "Power policy disabled")
        if not inactive(s, self.settings):
            self.locked_since = None
            return Decision("none", None, "Session unlocked" if s.locked is False else "Session state unknown")
        if self.locked_since is None:
            self.locked_since = s.now
        if s.ac is None:
            return Decision("none", None, "Power source unknown; no automatic action")
        source = "ac" if s.ac else "battery"
        action = self.settings[source + "_action"]
        if action == "none":
            return Decision("none", None, "No automatic action configured for this power source")
        delay = self.settings[source + "_delay_minutes"] * 60
        remaining = max(0, int(delay - (s.now - self.locked_since) + 0.999))
        if remaining:
            return Decision("wait", remaining, ("Session locked" if s.locked else "Display off") + "; countdown running")
        capabilities = {"hibernate": s.can_hibernate, "suspend": s.can_suspend,
                        "suspend_then_hibernate": s.can_suspend_then_hibernate}
        if not capabilities[action]:
            return Decision("none", None, f"Configured action unavailable: {action}")
        reason = {"hibernate":"Hibernate", "suspend":"Sleep",
                  "suspend_then_hibernate":"Sleep, then hibernate"}[action]
        if s.ac and self.settings["maintenance_enabled"]:
            return Decision("maintenance_then_" + action, 0, "Maintenance, then " + reason.lower())
        return Decision(action, 0, reason + " after inactivity timeout")
