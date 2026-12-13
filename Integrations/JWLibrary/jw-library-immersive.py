#!/usr/bin/python
import os
import subprocess
import sys
from types import SimpleNamespace

def active_local_wayland_session():
    try:
        session=subprocess.run(["/usr/bin/loginctl","show-seat","seat0","-p","ActiveSession","--value"],
                               capture_output=True,text=True,timeout=3,check=True).stdout.strip()
        if not session:
            return False
        def value(key):
            return subprocess.run(["/usr/bin/loginctl","show-session",session,"-p",key,"--value"],
                                  capture_output=True,text=True,timeout=3,check=True).stdout.strip()
        return (value("User")==str(os.getuid()) and value("Active")=="yes"
                and value("Remote")=="no" and value("Seat")=="seat0"
                and value("Type")=="wayland")
    except (OSError,subprocess.SubprocessError):
        return False

if not active_local_wayland_session():
    raise SystemExit("JW Library integration requires the active local Wayland session")

sys.path.insert(0,"/usr/lib/waydroid")
from tools.interfaces import IPlatform
p=IPlatform.get_service(SimpleNamespace(config="/var/lib/waydroid/waydroid.cfg"))
if p:
    p.settingsPutString(2,"policy_control","immersive.full=*")
    print("policy:",p.settingsGetString(2,"policy_control"))
    p.settingsPutString(1,"show_ime_with_hard_keyboard","0")
    print("Android on-screen keyboard with physical keyboard:",p.settingsGetString(1,"show_ime_with_hard_keyboard"))
