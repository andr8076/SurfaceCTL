# SurfaceCTL Lid Display

Shared executable and globally available user service for the internal-display lid guard. Each graphical account gets its own process; the guard only acts from that account's active local Wayland session and only targets `eDP-1`.

Install independently with `sudo ./install.sh --install`; remove with `sudo ./uninstall.sh --uninstall` after all user sessions log out. The installer builds into a temporary directory and puts the executable under `/usr/lib/surfacectl/power/lid-display`. It does not install a user-local autostart file. The global module replaced the old user-local binary/unit/autostart on 2026-12-14; those old files were backed up.
