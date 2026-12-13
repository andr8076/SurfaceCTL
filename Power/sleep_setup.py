"""Generate a systemd sleep drop-in for explicit administrator installation."""
from pathlib import Path
import os
import stat

HELPER = Path("/usr/local/libexec/surfacectl-sleep-config")

def helper_available():
    try:
        st = HELPER.stat()
        return st.st_uid == 0 and stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022 and os.access(HELPER, os.X_OK)
    except OSError:
        return False
from configuration import load

def generate(settings=None, path=None):
    settings = load() if settings is None else settings
    if path is None:
        state_home = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
        path = state_home / "surfacectl" / "power" / "90-surfacectl-power.conf"
    else:
        path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text("# SurfaceCTL Power: charger-aware sleep\n[Sleep]\n"
                    f"HibernateDelaySec={settings['unplug_delay_minutes']}min\n"
                    "HibernateOnACPower=no\n")
    return path

if __name__ == "__main__":
    print(generate())
