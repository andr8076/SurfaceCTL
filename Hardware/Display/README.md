# SurfaceCTL display recovery

System-wide module with one unprivileged watcher per graphical user session. Shared code is installed under `/usr/lib/surfacectl/display-recovery`; the systemd user unit is globally enabled for graphical sessions. Each watcher checks that its account owns the active local Wayland session before applying a KWin display recovery.

Build the small Wayland client from the included C source and the installed Plasma protocol XML. The installer builds in a temporary directory, runs the helper's built-in mode-selection self-check, and installs the binary outside the source checkout. It does not replace or restart an already-running user service.

Use `./install.sh --check` to check build dependencies, `sudo ./install.sh --install` to install this module, and `sudo ./uninstall.sh --uninstall` to remove it after all user sessions have logged out. The global display-recovery module was installed on the reference machine on 2026-12-14; the old user-local unit and source copy were moved to a backup directory.
