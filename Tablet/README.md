# SurfaceCTL Tablet

Independent, globally installed, unprivileged graphical-session module. Handles tablet window controls and internal-panel laptop orientation.

## Candidate status

This was the first migration candidate in the staging repository. The system-wide source paths and per-user preference restoration are implemented here. The global module and service were installed on the reference machine on 2026-12-14; the old per-user unit and wants link were moved to a backup directory.

The module keeps its runtime state in each user's `XDG_STATE_HOME/surfacectl/tablet`. When tablet mode starts, it records whether the two managed KWin settings existed and their exact values. Returning to laptop mode, stopping the service, or logging out restores those values. Shared program files and the user service are root-owned; the module never writes into another account's configuration or state.

## Installation

- `./install.sh --check` checks dependencies and runs the existing module tests.
- `./install.sh --stage /absolute/disposable/directory` lays out the module in a disposable root without privileges.
- `sudo ./install.sh --install` installs this module only and globally enables its user service for graphical sessions. It does not start a service in an already-running user manager, stop the old unit, or replace user-local files.
- `sudo ./uninstall.sh --uninstall` removes only the files owned by this module. It refuses to remove shared code while logind sessions are open and retains per-user data.
- `./uninstall.sh --stage /absolute/disposable/directory` removes the staged module.

The global install was run on Surface8076 on 2026-12-14. The old user-local unit was backed up and removed so the globally enabled service is now used. New accounts use the same globally enabled service at their next graphical login.

Before live migration: verify per-user preference restoration, ensure orientation requests come from the active local Wayland session only, review hardware applicability, stop and back up the old per-user service, remove its shadowing override only after verification, and test detach/attach, logout and account switching. The current module remains a candidate until those checks are completed.
