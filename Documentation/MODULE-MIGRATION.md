# Global module conversion

Work is happening in the staging checkout. This pass converts runtime code and service behavior to shared system paths, preserves per-account preferences, and limits shared hardware changes to one active local session. Installation workflows are a later phase.

| Module | Global conversion status |
| --- | --- |
| Tablet | Shared code path; private per-user layout snapshot; active-seat display guard. |
| RTC Sync | Machine-wide source and service paths. |
| Display Recovery | Shared source path; active local Wayland session guard. |
| Lid Display | Shared executable path; active local Wayland session guard. |
| TouchSwipe | Account-neutral KWin plugin source; runtime remains isolated to each KWin session. |
| SmoothSwipe | Account-neutral upstream patch and plugin source; runtime remains per KWin session. |
| KonsoleEnter | Account-neutral Konsole plugin source; runtime remains per Konsole session. |
| Virtual Desktops / Quick Access | Account-neutral KWin script source; each user's KWin configuration remains private. |
| QR Scanner / Quick Controls | Shared command paths; private XDG state; camera and physical rotation changes limited to the active local Wayland session. |
| KBoard | Wrapper now targets the shared KBoard binaries under /opt. |
| DTX | Shared system integration; upstream daemon is outside this source tree. |
| GPU | Shared control paths; Steam overrides remain per user; privileged GPU changes require the active seat0 user. GPU cleanup now follows the requesting user's systemd slice. |
| Steam GPU integration | Shared helper paths; per-user game overrides remain in XDG config. |
| Power | Settings and generated status are per account; only the active seat0 service instance changes shared hardware. A machine timer restores battery firmware policy when seat0 has no active local user session. Active local users can request fixed battery/HWP operations. Package maintenance is available to active local wheel administrators; administrator sleep settings remain restricted. Cache planning also detects allowlisted apps across visible user processes. |
| Gaze | Shared desktop-cue path; only the active local Wayland session registers for the physical display. The camera/authentication daemon remains an external system service. |
| JW Library | Shared code paths and per-user desktop files/data; launch and Android UI changes require the active local session. Delayed Android shutdown is skipped while another local graphical session is logged in, protecting another account from the first account’s close timer. |

No live implementation was replaced. The new shared-path services are staged only; implementation testing and installation are deferred.
