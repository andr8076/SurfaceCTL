# Global installation and migration

Status: first live migration completed on 2026-12-14 for Utilities, Gaze cue,
JW Library, Display Recovery, Tablet, Lid Display, KWin scripts, RTC Sync,
TouchSwipe, Power (user service and admin helpers), GPU control/widget, Steam
and KBoard. Each module remains independently installable and removable; there
is no umbrella installer.

The old source tree remains at `~/Projects/SurfaceCTL` as a rollback copy and
was not deleted. Old user units/binaries and the previous GPU policy helper were
moved to backup directories. Konsole Enter and SmoothSwipe remain the previously
installed global binaries; Gaze authentication remains the external daemon.

## Live deployment record

- User-level backups: `~/surfacectl-migration-*` (utilities, gaze-cue, JW Library,
  display-recovery, tablet, lid-display, KWin scripts, Power, GPU, Steam, KBoard).
- The external DTX user daemon was globally enabled for all accounts with
  `/etc/systemd/user/default.target.wants/surface-dtx-userd.service`; without
  this, a new account could not request detachment even though the system DTX
  daemon was running.
- A global WirePlumber drop-in
  `/etc/systemd/user/wireplumber.service.d/95-surface-camera.conf` keeps camera
  probing on Mesa/Intel and the global patched libcamera. Without it, WirePlumber
  can hold NVIDIA device handles and DTX refuses detachment.
- The external DTX handler was patched to wait up to 15 seconds for NVIDIA
  runtime-PM to reach `D3cold`; camera/audio probing can wake the GPU just before
  a detach request. The patch is
  `Hardware/helpers/surface-dtx-detach.patch`, with the original saved at
  `/var/backups/surfacectl-dtx-detach-20261214-074132.sh`. A future
  `surface-dtx-daemon` package update can overwrite this patch. The same patch
  makes notifications target the active seat0 account instead of the hardcoded
  main account.
- The packaged DTX user daemon (`0.3.12`) still used the old clipboard wording and
  persistent notification. The main account had a private patched daemon; that is
  now built globally from upstream `v0.3.12-1` plus
  `Hardware/DTX/surface-dtx-userd-notifications.patch`, installed at
  `/usr/lib/surfacectl/dtx/surface-dtx-userd`, and selected for every user by
  `/etc/systemd/user/surface-dtx-userd.service.d/90-surfacectl-notifications.conf`.
  The installer intentionally builds without LTO because the workspace LTO build
  drops the transient hint keys. The old private override and binary were archived
  under `~/surfacectl-dtx-private-override-*`.
- KDE KSystemStats previously used a per-user `nvidia-smi` wrapper under
  `~/.local/libexec/ksystemstats-no-nvidia`. That guard is now global at
  `/usr/lib/surfacectl/gpu/ksystemstats-no-nvidia/nvidia-smi` with the drop-in
  `/etc/systemd/user/plasma-ksystemstats.service.d/90-surface-no-nvidia.conf`.
- Gaze polkit face feedback previously used a per-user polkit-agent drop-in.
  It is now `/etc/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf`,
  using the version-matched `/usr/local/libexec/surfacectl-polkit-kde-agent-6.8.4`
  with vendor fallback.
- RTC backup: `/var/backups/surfacectl-rtc-20261214-065309`.
- Power admin backup: `/var/backups/surfacectl-power-admin-20261214-070036`.
- Retired GPU policy/helper backup:
  `/var/backups/surfacectl-gpu-old-policy-20261214-071155`.
- The old `~/Projects/SurfaceCTL` tree was left in place for rollback.
- `~/surfacectl-post-reboot-check.sh` was superseded by
  `/usr/local/bin/surfacectl-verify` and archived.

## Hardcoded-account audit (2026-12-14)

- The GPU BPF blocker source is now `GPU/system/device-block.c`; it takes the
  target UID and builds `/sys/fs/cgroup/user.slice/user-<uid>.slice` at runtime.
  The installed helper was rebuilt and block/unblock was exercised with UID 1000.
  The GPU pkexec helper passes `PKEXEC_UID`, and the cleanup template passes `%i`.
- DTX detachment notifications now target the active seat0 user instead of the
  fixed `andr8076` account and `/run/user/1000`.
- The DTX GPU-client check retries a transient `fuser` result before reporting an
  unidentifiable holder; real PIDs and persistent holders still block detachment.
  The live handler's read-only `check` mode passes.
- The main account's stale Steam autostart and Steam desktop launcher paths were
  corrected to `/usr/bin/surface-steam-game-shell`.
- The Intel-only KWin environment is now global. `surface-kwin-gpu-env.service`
  runs before `plasma-kwin_wayland.service` and creates colon-free Intel DRM
  paths under `%t/surface-gpu`; global KWin drop-ins set `KWIN_DRM_DEVICES`,
  `KWIN_RENDER_NODES` and the Mesa EGL vendor for every account. The main
  account's private KWin GPU drop-ins were archived.
- The old development copy of the GPU blocker source under
  `~/.local/share/surface-gpu-control` was archived; the authoritative source is
  now `GPU/system/device-block.c`.
- Old `/etc/surface-dtx` backup scripts were moved to
  `/var/backups/surfacectl-dtx-history/`.
- Root-only polkit rules were inspected for fixed account names, home paths and
  UID 1000; none were found.
- The full pkexec-style GPU path was exercised: block, cleanup-unit activation,
  unblock and unit stop all succeeded with caller UID 1000.
- The verifier now scans shared SurfaceCTL files for `/home/<name>`,
  `/run/user/1000` and `user-1000.slice` and fails if one reappears.
- No hardcoded `/home/andr8076`, `/run/user/1000`, or `user-1000` references
  remain in installed global SurfaceCTL binaries or service definitions.
- The `home-andr8076-JW\x2dLibrary.mount` bind mount remains intentionally
  account-specific because it mounts that account's Waydroid download directory.
  It is not a global module; another user who uses JW Library needs an equivalent
  per-user mount or a generic administrator-managed instance.

## Per-user install audit (2026-12-14)

- Removed local install artifacts are preserved under
  `~/surfacectl-local-install-archive-20261214-095916/`. This includes the old
  KSystemStats wrapper/drop-in, Gaze polkit drop-in, private DTX daemon and
  override, private KWin GPU drop-ins, inactive local SurfaceCTL sources/backups,
  old KBoard libraries/source/login state, duplicate KBoard desktop entries and
  the old JW experiment data.
- The local KBoard widget now invokes
  `/opt/surface-sddm-kboard/bin/kboard-input-method`; KWin's `InputMethod` points
  at the global `org.devl0rd.kboard.desktop`.
- The OneDrive background CPU priority moved from the user unit directory to
  `/etc/systemd/user/onedrive.service.d/80-surface-background-priority.conf`.
- The test account contains no local SurfaceCTL install or override; only its
  private `.local/state/surfacectl` state remains. `/etc/skel` is clean.
- Unrelated third-party user apps/widgets and their settings were left intact
  (for example KZones, Mousetiler, KdeControlStation, KVitals, the KBoard plasmoid,
  btop, DoubleTake, Drainscope, Jan and Kadunce).
- Large local recovery images (`~/Surface8076-Recovery`, `~/Surface8076.img.zst`)
  and personal development sources under `~/.local/src/` were not removed; they
  are not active SurfaceCTL installations.
- The old `~/Projects/SurfaceCTL` tree remains the rollback source.

Remaining validation: module uninstall/rollback, a second graphical account
(including DTX detachment and verifier run), sleep/hibernate/detach/GPU hardware
regression tests, and per-user KDE/KWin desktop enablement for new accounts.

The current machine (Surface Book 3, Arch, kernel `7.3.6-arch1-1-surface`,
Plasma/KWin `6.8.4`, Konsole `26.08.3`, Python 3.14/PySide6 6.12.1) matches the
hardware and software assumptions in the source tree.

## Safety rules

- Keep the existing `~/Projects/SurfaceCTL` tree until the new installation has
  been tested in the current account and in a second account.
- Keep `~/.config/surfacectl/power.json`, `~/.local/state/`, Waydroid data,
  Steam data and Gaze enrollment data. They are user data, not installation files.
- Move old user-local units, binaries and desktop files into a backup directory;
  do not delete them during the first migration.
- The installed `/usr/local/libexec/surface-gpu-device-block` binary must be
  rebuilt and reinstalled through `GPU/install.sh`; its authoritative source is
  `GPU/system/device-block.c`.
- Do not remove the installed Gaze authentication daemon or its PAM/KDE
  integration; only the desktop cue is provided here.

## Prepared global installers

The new installers support `--check`, `--stage ABSOLUTE_DIRECTORY`, `--install`
and `--uninstall`. Staging never needs root and never starts services. The
existing Tablet installer also supports `--stage`; the existing Display Recovery,
RTC Sync and Lid Display installers support `--check` and `--install` only.

| Module | Installer | Notes |
| --- | --- | --- |
| Power UI/daemon | `Power/install-global.sh` | Installs `/usr/lib/surfacectl/power`, global user units, launcher, `/usr/bin/surfacectl-power` and the global OneDrive background CPU priority. Admin helpers remain in `Power/install-admin.sh`, `Power/battery`, `Power/hwp` and `Power/aur`. |
| GPU control/widget | `GPU/install.sh` | Requires the shared Power module and the existing `/usr/local/libexec/surface-gpu-device-block` blocker. Also installs the global KSystemStats NVIDIA polling guard. Existing system recovery units are left unchanged. |
| QR scanner/quick controls | `Utilities/install.sh` | Set `SURFACECTL_LIBCAMERA_DIR=...` to copy the patched libcamera directory. |
| JW Library/Waydroid | `Integrations/JWLibrary/install.sh` | Installs the Waydroid GPU preflight and the KWin lifecycle script. The KWin script still has to be enabled per user. |
| Gaze desktop cue | `Gaze/desktop-cue/install.sh` | Builds the cue. The authentication daemon is external and unchanged. |
| Gaze polkit feedback | `Gaze/polkit/install-agent.sh` | Installs the global polkit-agent drop-in when `/usr/local/libexec/surfacectl-polkit-kde-agent-6.8.4` is present; falls back on KDE version mismatch. |
| DTX user daemon | `Hardware/DTX/install.sh` | Builds upstream `v0.3.12-1` plus the tablet/transient notification patch and overrides the packaged user daemon for all accounts. |
| KWin scripts and GPU environment | `Desktop/KWin/install.sh` | Scripts and the Intel-only KWin environment are installed globally; users only enable the scripts once in System Settings. |
| Steam GPU launcher | `Integrations/Steam/install.sh` | Requires Power and GPU modules. Each user still sets the launch option to `/usr/bin/surface-steam-game-shell %command%`. |
| KBoard wrapper | `Integrations/KBoard/install.sh` | Uses the existing `/opt/surface-sddm-kboard` installation. |
| Konsole Enter | `Desktop/KonsoleEnter/rebuild.sh`, then the printed administrator install command | Builds against the installed Konsole release; ABI update check installed globally. |
| KDE Control Station | `Desktop/ControlStation/apply.sh` | User-level patch for reviewed applet version; logout/login after install. |
| TouchSwipe | `Desktop/TouchSwipe/install.sh` | Builds and installs the KWin effect. Use `--replace` once to back up an existing unmanaged plugin. |
| Tablet | `Tablet/install.sh` | Existing global installer, `--stage` support and tests. |
| Display recovery | `Hardware/Display/install.sh` | Existing global installer; build and self-test pass. No `--stage`. |
| RTC sync | `Hardware/RTC/install.sh` | Existing global installer. No `--stage`; refuses while the old system units/drop-ins still exist. |
| Lid display | `Power/lid-display/install.sh` | Existing global installer. No `--stage`. |

Not prepared here:

- SmoothSwipe: only an upstream patch is retained; no source tree or installer.
- Gaze release bundle and Polkit/IPU patches: intentionally unreconciled.
- Hardware SDDM/sleep helpers: already installed globally under
  `/usr/local/libexec`; no new installer is required for availability to new users.

## Installed verification helper

`Utilities/verify-global-install.sh` is installed as `/usr/local/bin/surfacectl-verify`
by the Utilities module. Run it inside the graphical session of the account being
tested. It checks only the global installation and reports `PASS`/`WARN`/`FAIL`;
per-user preferences, KDE/KWin enablement, Steam launch options, KBoard
input-method choice, Waydroid data and Gaze enrollment are intentionally out of
scope.

## Staging verification

Stage in dependency order into one disposable root:

```sh
root=$(mktemp -d)
./Power/install-global.sh --stage "$root"
./GPU/install.sh --stage "$root"
./Utilities/install.sh --stage "$root"
./Integrations/JWLibrary/install.sh --stage "$root"
./Gaze/desktop-cue/install.sh --stage "$root"
./Desktop/KWin/install.sh --stage "$root"
./Integrations/Steam/install.sh --stage "$root"
./Integrations/KBoard/install.sh --stage "$root"
./Desktop/TouchSwipe/install.sh --stage "$root"
./Tablet/install.sh --stage "$root"
```

Run each module's `--check` separately before installation. Staging does not
replace the live systemd units or KWin/Konsole configuration.

## Live migration order

### 1. Back up the current account and system helpers

```sh
backup="$HOME/surfacectl-migration-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup/user-units" "$backup/autostart" "$backup/local-share" "$backup/local-bin"
cp -a "$HOME/.config/systemd/user/." "$backup/user-units/"
cp -a "$HOME/.config/autostart/." "$backup/autostart/"
cp -a "$HOME/.local/bin/." "$backup/local-bin/"
cp -a "$HOME/.local/share/kwin" "$backup/local-share/" 2>/dev/null || true
cp -a "$HOME/.local/share/plasma/plasmoids" "$backup/local-share/" 2>/dev/null || true
cp -a "$HOME/.local/share/icons/hicolor/scalable/apps"/surface-gpu-*.svg \
    "$backup/local-share/" 2>/dev/null || true
sudo cp -a /usr/local/libexec /var/backups/surfacectl-libexec-$(date +%Y%m%d-%H%M%S)
```

### 2. Install shared code and units

Run the remaining commands from the repository root. Install the admin helpers
that match the existing system integration first:

```sh
sudo ./Power/battery/install.sh "$(id -un)"
sudo ./Power/hwp/install.sh "$(id -un)"
sudo ./Power/aur/install.sh "$(id -un)"
sudo ./Power/install-admin.sh "$(id -un)"
sudo ./Power/install-global.sh --install
sudo ./GPU/install.sh --install
sudo ./Utilities/install.sh --install
sudo ./Integrations/JWLibrary/install.sh --install
sudo ./Gaze/desktop-cue/install.sh --install
sudo ./Desktop/KWin/install.sh --install
sudo ./Integrations/Steam/install.sh --install
sudo ./Integrations/KBoard/install.sh --install
# Optional, only if replacing the existing global TouchSwipe plugin:
sudo ./Desktop/TouchSwipe/install.sh --install --replace
```

The RTC, Tablet, Display Recovery and Lid Display installers are run after
removing the old conflicting files below.

### 3. Migrate the current account away from local shadows

Log out of the desktop, switch to a TTY, and move the old user units instead of
deleting them. The exact list depends on what is present; the important ones are:

```sh
mv ~/.config/systemd/user/surfacectl-power.service \
   ~/.config/systemd/user/surfacectl-tablet.service \
   ~/.config/systemd/user/surfacectl-display-recovery.service \
   ~/.config/systemd/user/surfacectl-lid-display.service \
   ~/.config/systemd/user/surfacectl-extra-maintenance.service \
   ~/.config/systemd/user/surfacectl-gaze-cue.service \
   ~/.config/autostart/surfacectl-gaze-cue.desktop \
   ~/.config/autostart/surfacectl-lid-display.desktop \
   "$backup/user-units/"
```

Also move the old `~/.config/systemd/user/graphical-session.target.wants` links,
old JW user units, the old JW/KWin scripts, the old GPU plasmoid/icons and the
old user-local GPU/utility binaries into their backup directories. Keep
`~/.config/surfacectl/power.json` and all XDG state.

For RTC, back up and remove the old system units and drop-ins before running the
new installer:

```sh
sudo systemctl disable --now surface-rtc-sync.path
sudo cp -a /etc/systemd/system/surface-rtc-sync.service \
           /etc/systemd/system/surface-rtc-sync.path /var/backups/
sudo rm -f /etc/systemd/system/surface-rtc-sync.service \
          /etc/systemd/system/surface-rtc-sync.path \
          /etc/systemd/system/systemd-{suspend,suspend-then-hibernate,hybrid-sleep,hibernate}.service.d/90-surface-clock-resume.conf
sudo systemctl daemon-reload
sudo ./Hardware/RTC/install.sh --install
```

Then install the other already-global modules:

```sh
sudo ./Tablet/install.sh --install
sudo ./Hardware/Display/install.sh --install
sudo ./Power/lid-display/install.sh --install
```

### 4. Log in and verify

- `systemctl --user status surfacectl-power.service surfacectl-tablet.service ...`
- Power UI: `surfacectl-power --status` and the launcher in the application menu.
- GPU widget: add/reload `com.surface8076.gpucontrol` and confirm policy blocking.
- QR scanner: `surface-qr-scanner`; quick controls: `surface-quick-controls status`.
- JW Library: open/close the Android app and confirm the lifecycle script.
- Gaze: only the cue should be replaced; authentication/enrollment stays external.
- Test detach/attach, lid close/open, sleep/hibernate, charger transitions and the
  GPU reserve/block paths before removing the old source tree.

### 5. Test a new account

Create a temporary account and log in graphically. Confirm that:

- the global user units start (`surfacectl-power`, tablet, display recovery, lid,
  gaze cue as applicable);
- the QR/Quick/GPU/JW/KBoard/Steam commands are on `PATH`;
- the GPU widget and KWin scripts can be enabled from System Settings;
- the new user gets defaults, not the existing user's preferences or history.

Per-user configuration remains per-user by design. In particular, KDE'S own
automatic suspend settings, KWin script/widget enablement, Steam launch options,
Power preferences and Gaze enrollment are not copied to new accounts.
