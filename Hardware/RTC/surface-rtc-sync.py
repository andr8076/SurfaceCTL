#!/usr/bin/python3
"""Correct the UTC RTC only following a fresh, accepted timesyncd sample."""
import json
import subprocess
import time
from pathlib import Path

MARKER = Path("/run/systemd/timesync/synchronized")
RTC = Path("/sys/class/rtc/rtc0")
MAX_AGE = 20
MAX_RTC_ERROR = 5

def command(*args):
    return subprocess.check_output(args, text=True, timeout=4, stderr=subprocess.DEVNULL).strip()

def accepted_sample(message, now, marker_mtime):
    if message.get("type") != "(uuuuittayttttbtt)":
        return False
    d = message.get("data", [])
    if len(d) != 15:
        return False
    # Leap, version, mode, stratum, precision, root delay/dispersion,
    # reference, originate, receive, transmit, destination, ignored, count, jitter.
    if d[0] == 3 or d[2] != 4 or not 1 <= d[3] <= 15 or d[12] is not False or d[13] < 1:
        return False
    # Check the server transmit time, rather than the pre-correction local
    # destination time, since a large clock step may have just occurred.
    return -2 <= now - d[10]/1e6 <= MAX_AGE and -2 <= now - marker_mtime <= MAX_AGE

def fresh():
    if command("/usr/bin/timedatectl","show","-p","LocalRTC","--value") != "no":
        return False
    if command("/usr/bin/timedatectl","show","-p","NTPSynchronized","--value") != "yes":
        return False
    message = json.loads(command("/usr/bin/busctl","--system","--json=short","get-property",
        "org.freedesktop.timesync1","/org/freedesktop/timesync1",
        "org.freedesktop.timesync1.Manager","NTPMessage"))
    return accepted_sample(message,time.time(),MARKER.stat().st_mtime)

def main():
    if not (RTC/"name").read_text().strip().startswith("rtc_cmos"):
        raise RuntimeError("Unexpected RTC device; refusing to write")
    for _ in range(3):
        try:
            if fresh():
                break
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
            pass
        time.sleep(1)
    else:
        print("RTC unchanged: no fresh accepted network time sample.",flush=True)
        return
    # Never modify the RTC while a sleep transition or wake alarm is active.
    if command("/usr/bin/systemctl","show","sleep.target","-p","ActiveState","--value") != "inactive":
        print("RTC correction deferred: sleep transition active.",flush=True)
        return
    if (RTC/"wakealarm").read_text().strip():
        print("RTC correction deferred: wake alarm armed.",flush=True)
        return
    old = int((RTC/"since_epoch").read_text())
    error = time.time()-old
    if abs(error)<=MAX_RTC_ERROR:
        return
    if not fresh():
        print("RTC unchanged: network time no longer fresh.",flush=True)
        return
    subprocess.run(["/usr/bin/hwclock","--systohc","--utc","--rtc=/dev/rtc0","--noadjfile"],check=True,timeout=10)
    remaining = time.time()-int((RTC/"since_epoch").read_text())
    if abs(remaining)>MAX_RTC_ERROR:
        raise RuntimeError(f"RTC write did not verify: residual {remaining:.1f} seconds")
    print(f"Corrected RTC from fresh NTP sample; prior error {error:.1f}s, residual {remaining:.1f}s.",flush=True)

if __name__=="__main__":
    main()
