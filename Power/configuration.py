"""Validated, atomically saved user settings."""
import json
import os
import tempfile
from pathlib import Path
from battery_limits import DEFAULT_MINIMUM, DEFAULT_HYSTERESIS, DEFAULT_TABLET_RESERVE

BASE = Path(__file__).resolve().parent

def user_settings_path():
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    if not config_home.is_absolute():
        raise ValueError("XDG_CONFIG_HOME must be absolute")
    return config_home / "surfacectl" / "power.json"

PATH = user_settings_path()
LEGACY_PATH = Path.home() / "Projects" / "SurfaceCTL" / "Power" / "settings.json"
ACTIONS = {
    "none": "Do nothing",
    "suspend": "Sleep",
    "hibernate": "Hibernate",
    "suspend_then_hibernate": "Sleep, then hibernate",
}
DEFAULTS = {
    "enabled": True,
    "cache_enabled": True,
    "cache_learning": True,
    "cache_budget_mib": 512,
    "cache_min_ram_gib": 8,
    "cache_jw": True,
    "cache_chrome": True,
    "cache_vscode": True,
    "count_screen_off": True,
    "battery_delay_minutes": 30,
    "ac_delay_minutes": 30,
    "battery_action": "hibernate",
    "ac_action": "suspend_then_hibernate",
    "unplug_delay_minutes": 30,
    "maintenance_enabled": False,
    "maintenance_flatpak": False,
    "maintenance_aur": False,
    "maintenance_steam": False,
    "maintenance_interval_hours": 24,
    "poll_seconds": 5,
    "battery_mode": "default",
    "battery_balance_min_percent": DEFAULT_MINIMUM,
    "battery_balance_hysteresis_percent": DEFAULT_HYSTERESIS,
    "battery_tablet_reserve_percent": DEFAULT_TABLET_RESERVE,
    "charge_profile_enabled": True,
    "charge_profile_percent": 30,
    "gpu_reserve_enabled": True,
    "gpu_warn_percent": 20,
    "gpu_urgent_percent": 15,
    "gpu_block_percent": 10,
    "gpu_critical_percent": 5,
}

def validate(values):
    out = dict(DEFAULTS)
    out.update(values)
    out = {k: out[k] for k in DEFAULTS}
    for key in ("cache_enabled", "cache_learning", "cache_jw", "cache_chrome", "cache_vscode", "enabled", "maintenance_enabled", "count_screen_off", "maintenance_flatpak", "maintenance_aur", "maintenance_steam", "gpu_reserve_enabled", "charge_profile_enabled"):
        if type(out[key]) is not bool:
            raise ValueError(f"{key} must be a boolean")
    # Migrate the former explicit tablet-priority mode to Microsoft default.
    if out["battery_mode"] == "detach":
        out["battery_mode"] = "default"
    if out["battery_mode"] not in ("default", "balanced", "automatic"):
        raise ValueError("Invalid battery arbitration mode")
    for key in ("battery_action", "ac_action"):
        if out[key] not in ACTIONS:
            raise ValueError(f"Invalid action: {key}")
    for key, lo, hi in (
        ("cache_budget_mib", 128, 512),
        ("cache_min_ram_gib", 8, 24),
        ("battery_delay_minutes", 1, 1440),
        ("ac_delay_minutes", 1, 1440),
        ("unplug_delay_minutes", 1, 1440),
        ("poll_seconds", 2, 15),
        ("charge_profile_percent", 1, 100),
        ("battery_balance_min_percent", 0, 100),
        ("battery_balance_hysteresis_percent", 0, 20),
        ("battery_tablet_reserve_percent", 0, 100),
        ("gpu_warn_percent", 1, 100),
        ("gpu_urgent_percent", 1, 99),
        ("gpu_block_percent", 1, 98),
        ("gpu_critical_percent", 1, 97),
        ("maintenance_interval_hours", 1, 168),
    ):
        if type(out[key]) is not int or not lo <= out[key] <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
    if not out["gpu_critical_percent"] < out["gpu_block_percent"] < out["gpu_urgent_percent"] < out["gpu_warn_percent"]:
        raise ValueError("GPU reserve thresholds must increase: critical < block < urgent < warning")
    return out

def load(path=PATH):
    if not path.exists():
        # One-time read-only migration source for the previous checkout-based layout.
        if path == PATH and LEGACY_PATH.is_file():
            raw = json.loads(LEGACY_PATH.read_text())
            if not isinstance(raw, dict):
                raise ValueError("Legacy settings must be a JSON object")
            values = validate(raw)
            save(values, path)
            return values
        return dict(DEFAULTS)
    raw = json.loads(path.read_text())
    if not isinstance(raw, dict):
        raise ValueError("Settings must be a JSON object")
    # Migrate the v0.1 format without losing the user's existing values.
    if "lock_delay_seconds" in raw:
        for key in ("battery_delay_minutes", "ac_delay_minutes"):
            raw.setdefault(key, max(1, (raw["lock_delay_seconds"] + 59) // 60))
    if "sleep_on_ac_hibernate_delay_seconds" in raw:
        raw.setdefault("unplug_delay_minutes", max(1, (raw["sleep_on_ac_hibernate_delay_seconds"] + 59) // 60))
    return validate(raw)

def save(values, path=PATH):
    values = validate(values)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(values, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return values
