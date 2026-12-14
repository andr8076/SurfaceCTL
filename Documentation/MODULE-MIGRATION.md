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
| KWin GPU environment | Global Intel-only KWin drop-ins and a pre-KWin helper that creates colon-free DRM paths under the user runtime directory. |
| QR Scanner / Quick Controls | Shared command paths; private XDG state; camera and physical rotation changes limited to the active local Wayland session. |
| KBoard | Wrapper now targets the shared KBoard binaries under /opt. |
| DTX | Shared system integration; upstream system daemon is outside this source tree. The user daemon is built globally from the pinned release plus the SurfaceCTL notification patch and overridden for every account. |
| GPU | Shared control paths; Steam overrides remain per user; privileged GPU changes require the active seat0 user. GPU cleanup follows the requesting user's systemd slice. A global KSystemStats `nvidia-smi` guard prevents KDE from polling the dGPU. |
| Steam GPU integration | Shared helper paths; per-user game overrides remain in XDG config. |
| Power | Settings and generated status are per account; only the active seat0 service instance changes shared hardware. A machine timer restores battery firmware policy when seat0 has no active local user session. Active local users can request fixed battery/HWP operations. Package maintenance is available to active local wheel administrators; administrator sleep settings remain restricted. Cache planning also detects allowlisted apps across visible user processes. |
| Gaze | Shared desktop-cue path; only the active local Wayland session registers for the physical display. The camera/authentication daemon remains an external system service. Polkit face feedback is selected by a global user-unit drop-in with vendor fallback. |
| JW Library | Shared code paths and per-user desktop files/data; launch and Android UI changes require the active local session. Delayed Android shutdown is skipped while another local graphical session is logged in, protecting another account from the first account’s close timer. |

First live migration completed on 2026-12-14 for Power, GPU control/widget, utilities, JW Library, the Gaze desktop cue, KWin scripts, Steam, KBoard and TouchSwipe, in addition to Tablet, RTC sync, display recovery and lid display. The new installers and Tablet support non-root `--stage` verification; the existing RTC, display-recovery and lid installers support `--check` and `--install`. The old source tree remains as rollback. Uninstall exercise, second-account testing and live hardware regression checks remain pending; see [GLOBAL-INSTALL.md](GLOBAL-INSTALL.md).
