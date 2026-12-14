# System-wide, multi-user architecture

Decision: install each SurfaceCTL module once per computer, independently. All existing and future users benefit automatically. Machine ownership and administrative authority remain separate from ordinary user access.

## Installation layout (target)

| Path | Purpose |
| --- | --- |
| /usr/lib/surfacectl/ | Shared root-owned application code and executables, including the patched DTX user daemon |
| /usr/bin/ | Public CLI and UI launchers |
| /usr/lib/systemd/system/ | Machine-wide services |
| /usr/lib/systemd/user/ | Globally available per-user session services |
| /etc/systemd/user/ | Global user-session drop-ins and enablement, including Intel-only KWin |
| /usr/share/applications/ | Shared desktop launchers |
| /usr/share/plasma/plasmoids/ | Shared Plasma widgets |
| /usr/share/kwin/scripts/ | Shared KWin scripts |
| XDG_RUNTIME_DIR/surface-gpu/ | Colon-free Intel DRM paths prepared before KWin starts |
| /etc/surfacectl/ | Administrator-controlled machine policy |
| /var/lib/surfacectl/ | Persistent machine state |
| /run/surfacectl/ | Ephemeral machine state |
| XDG_CONFIG_HOME/surfacectl/ | User preferences |
| XDG_STATE_HOME/surfacectl/ | Private user learning and history |
| XDG_RUNTIME_DIR/surfacectl/ | Private session state |

Distribution-managed files must be root-owned and not writable by ordinary users. Do not execute code from a home directory in a privileged service.

## Ownership and service scope

System manager, single machine-wide authority: battery arbitration and reserve, charge-dependent power profiles, HWP, GPU control/recovery, RTC, sleep policy, official/AUR maintenance, camera driver, DTX and Gaze daemon. Existing fixed-command privileged helpers retain their authorization and hardware gates. A central policy coordinator must arbitrate actions; don't start one hardware-control daemon per user.

User manager, one instance per appropriate graphical user session: tablet layout, display recovery, Gaze visual cue, lid/display session integration, desktop gestures and shortcuts, notifications, KBoard, GPU UI, user application cache. Globally install unit files and use global enablement/presets or graphical-session target dependencies. Do not use lingering merely to start desktop agents. Only the active seat/session may initiate machine-affecting actions; inactive agents should not alter shared hardware.

Additional maintenance: system Flatpak and package maintenance run once under machine authority. User Flatpak and Steam updates run as the relevant user and must coordinate with shared sleep/maintenance locks. Never access a user's Steam library or application state as another user.

JW Library and Waydroid: optional integration, available to all users, with per-user launchers/data and shared system-container coordination. The delayed stop action must defer while other local graphical sessions are logged in. Do not globally enable the launcher/stop units until multi-session ownership and isolation are verified.

Gaze: authentication daemon is shared; enrollment, templates and authorization are per account. New users enroll themselves; no copying, sharing or auto-enrollment of existing biometric data.

## Security and policy

Machine configuration belongs to the administrator. Battery and HWP authorization is staged for active local sessions and limited to fixed operations; GPU policy independently checks that the pkexec caller owns the active seat0 session. These changes do not authorize arbitrary units or commands. Package maintenance is limited to active local wheel administrators, and administrator sleep settings still require authentication. Hardware helpers must recheck session and hardware state where appropriate.

Global sleep policy must account for other logged-in users, remote sessions, active jobs and inhibitors. Establish a single writer for each hardware setting and protect maintenance with system-level locking. User agents provide validated desktop lock/display/idle observations, not trusted root commands. Fail closed on missing or stale session state.

## Module delivery contract

One Git repository, independently installable modules. No umbrella installer and no requirement to install unrelated components. Each deployable module owns its installer, uninstaller (or explicit remove action), dependencies, service definitions, tests, configuration and rollback instructions. Shared paths are conventions, not a mandatory shared daemon. Inter-module dependencies must be explicit, minimal and versioned where necessary.

Migration is performed one implementation at a time in the staging checkout. First refactor, test and review the module, including a non-live installation test. Only after separate approval may the old live implementation be replaced. Validate the replacement on the reference machine and a second account before proceeding to the next module. Never blanket-enable all services or overwrite the live source tree.

## Migration order

1. Shared code paths and globally installed session agents, preserving independent user state.
2. Extract machine-wide policy from Power/daemon.py. It currently controls HWP, battery, charge profile, caching and sleep in one user process; it cannot safely be duplicated for every account. Define a narrow system/session API.
3. Move machine configuration out of the source tree; use administrator-controlled settings plus user preferences. Migrate settings and sleep_setup generated config; do not make shared source writable.
4. Replace single-owner authorization with reviewed operation-specific policy and multi-session arbitration; retain strict defaults until tested.
5. Package hardware modules and desktop defaults; do not overwrite existing user settings without consent.
6. Verify fresh account, concurrent sessions, account switching, logout/no login, sleep inhibitors, and update/rollback before installing on the working machine.

## Status

Architecture accepted. First live migration completed on 2026-12-14 for Tablet, RTC Sync, Display Recovery, Lid Display, Power, GPU control/widget, Gaze cue, utilities, JW Library, KWin scripts, Steam, KBoard and TouchSwipe. Global installers and non-root `--stage` checks are documented in [GLOBAL-INSTALL.md](GLOBAL-INSTALL.md). Desktop plugins are account-neutral and operate within each user's own session. Power still uses one active user-session process as the machine writer; a separate machine manager remains future work. Package maintenance now targets active local wheel administrators. The Gaze authentication daemon is external to this repository. The Waydroid system setup is shared while app data is per user on the reference device; multi-session container behavior and uninstall/rollback still need validation. The old source tree is retained as rollback.
