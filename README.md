# SurfaceCTL

A modular collection of Linux hardware management and desktop integration tools developed on Surface Book 3 (Arch Linux, KDE Plasma, Wayland).

## Modules

- Power: power policies, batteries, idle/sleep, maintenance, caching and GPU reserve.
- GPU: GPU selection, application launch and recovery helpers, Plasma widget.
- Tablet: tablet layout and orientation.
- Desktop: touch and window management plugins, shortcuts.
- Gaze: camera/authentication integration, visual feedback and release tooling.
- Hardware: clock, sleep and compositor helpers.
- Utilities: QR scanner and quick controls.
- Integrations: Steam, JW Library/Waydroid and keyboard integration.
- Upstream: version-pinned patches for third-party projects.
- Packaging: captured systemd service definitions.

## Runtime conversion

Source code and service definitions in this repository are being converted to shared system paths. Desktop agents and preferences remain scoped to each account; shared hardware actions are guarded to the active local session. The work is staged and has not been installed on the live Surface. Original project-specific plugin IDs are retained for compatibility. See [packaging notes](Packaging/README.md) and [reference hardware](Profiles/SurfaceBook3/README.md).

## Status

Initial source inventory and global runtime conversion, not a supported release. Installation methods are deliberately deferred. Existing per-module installer files have not yet been audited against the converted runtime and should not be used from this checkout. No universal installer is provided.

Third-party modifications are maintained as patches against the exact upstream commits in Upstream/manifest.json. Upstream licenses and attribution apply; new original code licensing requires owner approval before publication.

No enrollment data, personal runtime settings, logs, models or compiled binaries are intended to be included. Review the public-release checklist before pushing.

## Architecture direction

SurfaceCTL targets independent system-wide module installations with shared hardware services and globally installed per-user desktop agents. Each module has its own installer and removal procedure; there is no umbrella installer. See [multi-user architecture](Documentation/SYSTEM-ARCHITECTURE.md). The current repository is a migration snapshot, not yet a multi-user installer.
