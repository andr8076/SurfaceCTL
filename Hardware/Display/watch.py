#!/usr/bin/env python3
"""Watch DRM hotplug events; recover only uninitialised KWin outputs."""
import hashlib
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent
QUIET=2.0
MAX_SETTLE=8.0

def hotplug(block):
    fields=dict(line.split(b'=',1) for line in block.splitlines() if b'=' in line)
    return fields.get(b'SUBSYSTEM')==b'drm' and (
        fields.get(b'HOTPLUG')==b'1' or fields.get(b'ACTION') in (b'add', b'remove', b'change'))

def topology():
    items=[]
    for status in sorted(Path('/sys/class/drm').glob('card*-*/status')):
        try:
            if status.read_text().strip()!='connected':
                continue
            try:
                edid=(status.parent/'edid').read_bytes()
            except OSError:
                edid=b''
            items.append((status.parent.name,hashlib.sha256(edid).hexdigest()))
        except OSError:
            continue
    return tuple(items)

def active_local_wayland_session():
    try:
        sessions=subprocess.run(['loginctl','list-sessions','--no-legend','--no-pager'],
                                check=True,capture_output=True,text=True,timeout=5)
    except (OSError,subprocess.SubprocessError):
        return False
    uid=str(os.getuid())
    for line in sessions.stdout.splitlines():
        fields=line.split()
        if not fields:
            continue
        try:
            result=subprocess.run(['loginctl','show-session',fields[0],
                                   '--property=User','--property=Seat','--property=Type',
                                   '--property=Active','--property=Remote'],
                                  check=True,capture_output=True,text=True,timeout=5)
        except (OSError,subprocess.SubprocessError):
            continue
        values=dict(item.split('=',1) for item in result.stdout.splitlines() if '=' in item)
        if (values.get('User')==uid and values.get('Seat')=='seat0'
                and values.get('Type')=='wayland' and values.get('Active')=='yes'
                and values.get('Remote')=='no'):
            return True
    return False

def recover():
    if not active_local_wayland_session():
        print('Skipping display recovery outside the active local Wayland session',flush=True)
        return
    try:
        # The helper only applies a configuration if a connected external
        # output is missing its KWin identity or completion event.
        result=subprocess.run([str(ROOT/'recovery')],timeout=25,check=False)
        if result.returncode:
            print(f'Recovery exit status {result.returncode}; no further automatic retries for this topology',flush=True)
    except (OSError,subprocess.TimeoutExpired) as exc:
        print(f'Recovery unavailable: {exc}',flush=True)

def main():
    if '--self-test' in sys.argv:
        assert hotplug(b'UDEV [1] change /devices/x (drm)\nACTION=change\nSUBSYSTEM=drm\nHOTPLUG=1')
        assert hotplug(b'ACTION=remove\nSUBSYSTEM=drm')
        assert not hotplug(b'ACTION=change\nSUBSYSTEM=usb\nHOTPLUG=1')
        print('DRM event filter: PASS')
        return
    proc=subprocess.Popen(['stdbuf','-oL','udevadm','monitor','--udev','--subsystem-match=drm','--property'],
                          stdout=subprocess.PIPE,bufsize=0)
    sel=selectors.DefaultSelector()
    sel.register(proc.stdout,selectors.EVENT_READ)
    buf=b''
    last=None
    pending=time.monotonic()+QUIET
    started=time.monotonic()
    print('Watching DRM hotplug events; no polling while idle',flush=True)
    try:
        while True:
            wait=None if pending is None else max(0,pending-time.monotonic())
            events=sel.select(wait)
            if events:
                chunk=os.read(proc.stdout.fileno(),65536)
                if not chunk:
                    raise RuntimeError('udev monitor exited')
                buf+=chunk
                while b'\n\n' in buf:
                    block,buf=buf.split(b'\n\n',1)
                    if hotplug(block):
                        now=time.monotonic()
                        if pending is None:
                            started=now
                        pending=min(now+QUIET,started+MAX_SETTLE)
            if pending is not None and time.monotonic()>=pending:
                current=topology()
                pending=None
                if current!=last:
                    last=current
                    recover()
    finally:
        proc.terminate()
        proc.wait(timeout=3)
if __name__=='__main__':
    main()
