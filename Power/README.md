# SurfaceCTL — v0.1 development preview

Live migration note: the global Power UI/daemon and the root battery/HWP/maintenance/AUR helpers were installed on the reference machine on 2026-12-14. The old user-local unit, launcher and source-tree service were backed up and removed. Use `sudo ./install-global.sh --install` for a new machine, and install the administrator helpers separately. Historical setup notes below describe earlier deployments and are not current migration instructions.

Read-only native Qt interface and testable policy engine for Surface Book 3.
No service, sleep configuration, package updates, battery writes or automatic actions are enabled.

Run:
- python3 main.py (Qt dashboard)
- python3 main.py --status (JSON snapshot)
- python3 main.py --watch (continuous read-only policy preview)
- python3 -m unittest discover -s tests -v

Policy: 30 minutes locked on battery -> hibernate. On AC -> maintenance then suspend-then-hibernate, with systemd configured to defer hibernation while on AC and start its 30-minute delay on unplug. The latter requires real hardware wake/unplug testing. Future execution must respect sleep inhibitors, session state, and package-manager locks; never interrupt a package transaction. KDE automatic sleep must be coordinated before activation. Maintenance and charge-limit controls are not implemented. Steam is excluded.

Battery labels are specific to the Surface Book 3. Charge-limit availability is read from sysfs; no unofficial firmware writes are attempted.

## v0.2
The Settings tab supports independent AC/battery lock timers and actions, a policy enable switch, planned maintenance and post-unplug timers, separate charge targets, and refresh interval. Apply saves validated JSON atomically; Revert changes and Restore defaults affect the editor until Apply. The elapsed lock time is shared when the power source changes. The UI previews policy only. The maintenance, unplug delay and charging fields are not connected to any system action.

## v0.3 — background service
The user service surfacectl-power.service runs during the graphical session and reloads settings on each observation. It uses noninteractive logind requests and checks KDE/logind sleep inhibitors, package locks, active session ownership and the current lock state. It has not yet been tested through a real hibernation/resume cycle.

KDE's competing automatic idle suspension has been disabled for AC, Battery and LowBattery profiles. Display blanking, critical battery action, lid and power-button behaviour remain unchanged. To restore the original idle settings, stop the SurfaceCTL service and run ./kde-integration.sh restore.

Charger-aware suspend-then-hibernate requires administrator installation of the generated 90-surfacectl-power.conf into /etc/systemd/sleep.conf.d/. The daemon refuses that action if the effective configuration differs from the saved timer. Regenerate/apply again after changing the unplug timer. Maintenance and charge targets are not implemented. If maintenance is selected the daemon blocks the planned action instead of silently skipping maintenance.

## v0.4 — maintenance coordination
The user-level maintenance client and Settings interval are installed. The root-owned worker, fixed service and narrowly scoped polkit rule are installed in system directories on the reference machine (migrated 2026-12-14). Automatic updates remain opt-in. The root worker checks AC, a locked active local session belonging to a wheel administrator, package lock and free storage, and runs a full official-repository update under a sleep/shutdown inhibitor. Unattended Arch upgrades can require manual intervention; no automatic reboot is included.

Administrator installation (review files first): install maintenance/root_worker.py as /usr/local/libexec/surfacectl-maintenance.py (root owned, 0755), maintenance/surfacectl-maintenance.service into /etc/systemd/system/ (0644), and maintenance/49-surfacectl-maintenance.rules into /etc/polkit-1/rules.d/ (0644), then reload the system manager. Do not enable maintenance until authorization from the actual user service and hardware sleep/resume have been checked. The rule only permits the fixed unit start from an active local wheel administrator; it does not authorize arbitrary units or commands.

The current systemd charger-aware configuration matches the saved 30-minute delay. A real charger disconnect during sleep and successful hibernate/resume still require testing.

## v0.4.1 — remove unsupported charge limit controls
The Overview charge-limit row and Settings charging section have been removed. Legacy charge target values are discarded on configuration migration; battery charge levels and battery health remain visible. Neither Surface battery exposes a usable charge-limit interface on the installed driver. No firmware changes or battery writes are attempted.

## v0.5 — interface polish
The redesigned control panel uses Qt theme palette colors, larger controls, weighted combined battery charge from actual stored energy, configured policy and live countdown, maintenance history, and a fixed settings action bar. Charger-disconnect settings report whether the installed systemd configuration matches the selected timer. Unsupported charge targets remain absent. CLI status uses the live service state when available. Hardware sleep and a full repository upgrade still require real-world verification.

## v0.5.1 — display-off inactivity
The KDE Wayland DPMS state is queried without changing display settings. The policy counts either a locked session or all reported displays being powered off, with an opt-out checkbox. An unlocked session with a display powered on resets the timer. Before an automatic action on an unlocked, display-off session, the daemon requests a secure lock and checks again on the next observation. Unknown display or session state cannot start an unlocked countdown. The existing maintenance worker still requires a locked session.

## v0.5.2 — administrator settings and named inhibitors
The graphical Apply button requests administrator approval through pkexec when the system timer differs. The fixed-purpose root-owned helper accepts only a validated integer delay and writes only the designated systemd sleep drop-in. Install once from the admin directory with sudo install; no passwordless authorization is added. A cancelled request does not save the requested user settings. Overview shows the current named sleep blockers, including KDE Keep Awake, without disabling any inhibitors.

## v1.0 RC1
Validated on Surface8076: lock/display-off hibernation and session restoration, automatic official repository maintenance, sleep on AC, and a sleep-to-hibernate cycle on battery. Final graphical administrator approval remains to be tested. The UI now shows the next maintenance eligibility time; maintenance completion is no longer incorrectly labelled as blocked. Inhibitors are rechecked just before the power request and stale status is discarded on monitoring errors.

### Install / remove
Keep the extracted source directory in a permanent location (no spaces). On Arch with KDE Plasma Wayland and Python/PySide6 installed, run `./install.sh --check` then `./install.sh`. For the root-owned components, explicitly run `sudo ./install-admin.sh "$(id -un)"`. The user installer records KDE idle sleep actions before changing them. For the existing Surface8076 development install the known pre-install values were unset. To remove, run `./uninstall.sh` then `sudo ./uninstall-admin.sh`. Source, settings, maintenance history, GPU configuration, initramfs, Secure Boot and swap are retained. The scripts have been syntax checked; a destructive uninstall has not been exercised on the working machine. The shared code supports separate XDG settings per account. Each graphical account gets its own service instance, and only the active local seat0 session may issue machine-wide actions. Active local users can request the fixed battery and HWP operations; package maintenance and administrator settings retain separate authorization.

## v1.0 RC2 — additional package maintenance
Separate Flatpak and AUR settings are available. Flatpak updates are noninteractive and cover the default user and system installations, using their normal existing authorization. AUR checks use yay as the desktop user; installation is deliberately interactive through the Overview review action so no arbitrary PKGBUILD is auto-approved and no passwordless package-management privileges are created. The user-level extra maintenance service runs only while locked and charging, after official package maintenance. Per-category results are recorded under the user state directory. New installs opt in to these categories. On Surface8076 they were enabled at the owner's request. Steam and Waydroid are unchanged.

## v1.0 RC3 — Steam maintenance
The optional last-priority Steam stage runs only after successful current official repository maintenance and successful selected Flatpak/AUR checks. AUR packages awaiting review or failed higher-priority maintenance defer Steam. It uses the existing desktop client's silent app metadata refresh, reads installed-game manifests across configured libraries, and requests pending updates only for already installed apps. Steam owns the download and installation; no manifests are edited, no new games are installed, no game is launched, and SteamCMD or stored credentials are not used. If Steam is closed it can be started as a separate user service. A running game, unplugged charger, unlocked session, stalled update or time limit ends/defer maintenance; no forced shutdown of Steam. Completion requires manifest confirmation. A full real-world pending game download still needs validation. Steam is subject to its own client login, download settings and network availability.

## v1.0 RC4 — responsive status layout
Replaced Overview form rows with a balanced grid and height-aware wrapping labels. Long status strings now grow vertically instead of being clipped, including at the Surface's 210% scale. Verified both tabs at 420, 550 and 740 logical-pixel window widths; no Overview horizontal overflow. Existing settings and background service are unchanged. Reopen the GUI to load this version.

### Keyboard battery / NVIDIA reserve

Independent BAT2 monitoring runs in the user daemon. Defaults: 20% advisory,
15% urgent warning, 10% restrict new NVIDIA launches, 5% critical warning.
The Steam game shell and GPU Control relaunch helper consult the live reserve
before starting NVIDIA applications. Intel-only launches are unaffected.
When external power is online and the keyboard is charging, full or not
charging, the restriction is lifted. If the base continues discharging on
external power the same thresholds apply. Unknown readings restrict new
NVIDIA launches through these helpers. Notifications are emitted on state
changes; running programs are never stopped, and GPU hardware is never
queried through NVIDIA tools, reset or unbound. The guard does not prevent
third-party programs from directly requesting NVIDIA, nor guarantee that
the firmware will keep a heavily loaded GPU online until a given percentage.
Settings are in SurfaceCTL Power; the reserve is independent of idle policy.

## HWP profile integration
Performance enables the kernel HWP dynamic boost; Balanced and Power Saver disable it. The existing user daemon dispatches D-Bus notifications in its normal wait loop. The fixed-purpose privileged oneshot is optional and exits immediately; no additional resident service. Install the root component with hwp/install.sh as administrator, passing the local account name, then restart surfacectl-power.service in the user manager. Remove with hwp/uninstall.sh as administrator. The root helper re-reads the live power profile, accepts no arguments and disables HWP on profile query failure. The graphical session daemon rechecks the setting on each policy iteration.

### Battery discharge priority (experimental)
Surface Book 3 firmware 10.600.139 only. Default leaves the original controller
preference unmanaged. Balanced requests the firmware's native balancing hint;
Automatic adds tablet-preservation decisions. Select Default before detaching
to leave Microsoft’s original tablet-preservation strategy in control. Entry and continuation limits
are configurable under Battery → Advanced battery settings. Defaults are a 15% minimum with
5 percentage points hysteresis (20% entry / 15% release) and a 10% tablet reserve. A zero user
cutoff removes that user limit; a separate 6% emergency floor remains in both daemon and root
helper. Sustained below-15% operation is unvalidated. On AC, unknown attachment, sleep or shutdown the override is released. GPU launch
reserve is unchanged. The fixed root helper
temporarily loads the signed SSAM diagnostic module, verifies capability 2 and
preference readback, and unloads the module if it loaded it. No arbitrary SSAM
requests are exposed. A root runtime record tracks override ownership and errors.
Sleep, shutdown, and idle-session restoration are installed as machine-wide
services; the timer restores firmware policy when seat0 has no active local user.
They were deployed on the reference machine on 2026-12-14. Sudden power loss or a controller
failure can still prevent restoration. No charging preference or fixed discharge ratio is implemented.


### Automatic AUR maintenance
The existing AUR checkbox now selects unattended installation of installed AUR
packages with newer published versions. The existing maintenance daemon schedules
the root-owned fixed AUR one-shot after successful official repository maintenance
and before Flatpak and Steam. It reuses the AC/locked-session, disk-space, pacman
lock and sleep/shutdown inhibitor safeguards. Install once with `sudo ./aur/install.sh "$(id -un)"`.
The AUR RPC supplies matching package bases and dependencies; official build
dependencies can be installed from the existing synchronized repositories.
Unprivileged makepkg runs in a short-lived restricted systemd unit under a
dedicated non-login account, without sudo or access to the owner's home. It
keeps normal source checks and package dependency/conflict checks. It attempts to
retrieve only full source-signing fingerprints declared in AUR metadata. Only matching
installed package names and installed generated debug packages are selected for
the normal pacman -U transaction. No arbitrary user-provided package path is
accepted. AUR code and installed packages remain trusted community code and can
contain privileged installation scripts. This is isolation, not a guarantee of
safe packages. New AUR-only dependencies, missing signing keys, VCS-only changes
without a newer published version, and version mismatches are deferred or logged
rather than forcing installs or skipping integrity checks. No new resident daemon.
Full build and installation must still be verified when an actual update exists.

## Intelligent caching
SurfaceCTL includes an optional, AC-only application resource cache. The existing
background policy starts bounded low-priority workers; no additional resident
service is installed. Caching requires Performance mode, 60 seconds continuously
locked, sufficient available memory, no pending sleep or maintenance, and low
system pressure. It never locks RAM. Settings > Performance controls the
feature and three priority applications. Learning samples running allowlisted
applications every 60 seconds on AC, or every 120 seconds on an unlocked,
lit battery-powered desktop when each attached battery is at least 20%.
No application files are prefetched on battery. No document or browser-history
collection occurs. Short-lived launches may be missed; Waydroid session status
is only a proxy for JW Library usage. The adaptive planner uses seven-day
half-life launch and transition weights while retaining lifetime counts for
diagnostics. Unknown Waydroid state does not create a new observation, and
native observations are restricted to the current user. Plans are bounded
to three seconds within the existing eight-second prefetch window; residency
probes time out individually. Status reports per-application advised bytes
and bytes with unknown initial residency, not guaranteed loaded bytes or
measured launch acceleration. State lives under ~/.local/state/surfacectl/cache.
Existing learning files are compatible; legacy transition weights start fresh
because they have no timestamps. Real launch-time A/B validation remains
required before optimising based on observed speed gains.
The existing surfacectl-power service and helper identifiers remain for compatibility.

### NVIDIA recovery after keyboard power loss
Install the fixed root recovery timer with `sudo ./gpu-recovery/install.sh` from this module directory. The timer reads the current boot's NVIDIA fault history and distinguishes physical detachment, battery/power recovery, surviving GPU clients, native hotplug, and reboot-required faults. It never forces module unload, resets hardware, kills programs or reboots. It makes one guarded bind attempt only for an existing unbound, verified endpoint without a fatal bus-loss/reboot Xid, with stable attached base, restored PCIe link, AC and at least 20% keyboard charge, and no detected GPU client. Missing endpoints rely on native hotplug. Xid 79 / Xid 154 reboot-required events quarantine NVIDIA for the current boot; controlled game launches use Intel, and affected applications are identified for normal closure. Existing GPU contexts cannot be migrated. This is separate from the configurable low-battery reserve. Existing driver/graphics-update and DTX locks remain enforced. No healthy GPU wake or nvidia-smi polling.

### Charging performance threshold

Settings → Battery → Charging performance: enabled by default, 30%. While AC is connected and combined attached battery charge is below the threshold, SurfaceCTL holds the Power Saver profile through the existing power-profiles daemon. At or above the threshold it releases the hold and restores the configured KDE AC profile if no other application holds a profile. Unplugging releases the hold and returns to normal KDE battery policy. Disabling the option releases its hold; the setting does not alter charge limits or GPU reserve rules.

### Battery arbitration recovery (2026-12-12)
On SAM 10.600.139, a live 0 → 1 → 0 test verified readback and actual shared discharge, then restoration of neutral firmware policy. SurfaceCTL now records original preference 0 or 2, restores that preference on release/sleep/shutdown, recognizes controller reset to 0, and rejects other unknown states or unowned preference 1. Failed activation retries back off to five minutes; safety releases take priority. This replaced the earlier fixed 55% entry / 50% exit guard with the configurable thresholds below. Lower-charge operation and long-duration behavior are not yet fully validated.

Live validation: installed helper hash matched the source. Normal daemon stop restored preference 0, start reacquired preference 1. Direct sleep-pre/sleep-post hook test restored 0, blocked balancing while sleeping, and cleared the sleeping flag without suspending the machine. Real suspend/hibernate, AC transitions, shutdown and long-duration behavior remain to be tested.

### Configurable arbitration thresholds
Eight live preference/readback/restoration probes (112 samples) passed between 49% and 15%;
all showed shared discharge. The 49/39/29% GPU workload probes and five CPU workload probes
were performed with NVIDIA awake; true GPU-suspended low-range operation is not yet isolated.
The user daemon owns configurable policy and the privileged helper enforces a fixed emergency
floor (release at 5% or below) and its existing model, attachment, AC, capability and readback
checks. Existing fixed service authorization is unchanged. Tablet reserve is a release threshold,
not a guaranteed minimum remaining charge. No user cutoff or zero hysteresis is optional.
