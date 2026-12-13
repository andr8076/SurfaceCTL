"""Small, testable formatting helpers for the control panel."""
def combined_charge(batteries):
    total, stored = 0, 0
    if not batteries:
        return None
    for b in batteries:
        full = b.get("energy_full")
        now = b.get("energy_now")
        capacity = b.get("capacity")
        if not isinstance(full, (int, float)) or full <= 0:
            return None
        if not isinstance(now, (int, float)) or now < 0:
            if not isinstance(capacity, (int, float)) or not 0 <= capacity <= 100:
                return None
            now = full * capacity / 100
        total += full
        stored += min(now, full)
    return round(100 * stored / total)

def duration(seconds):
    if seconds is None:
        return "—"
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02}m {s:02}s" if h else f"{m:02}m {s:02}s"

def policy_summary(settings, ac):
    if not settings["enabled"]:
        return "Automatic power policy disabled"
    if ac is None:
        return "Waiting for power source"
    from configuration import ACTIONS
    prefix = "ac" if ac else "battery"
    action = settings[prefix + "_action"]
    if action == "none":
        return "No automatic action"
    result = f'{ACTIONS[action]} after {settings[prefix + "_delay_minutes"]} min ' + ("locked or screen off" if settings.get("count_screen_off", True) else "locked")
    if ac and settings["maintenance_enabled"]:
        result += " · updates when due"
    return result
