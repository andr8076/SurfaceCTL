# SurfaceCTL RTC sync

Machine-wide oneshot that corrects the UTC RTC only after a fresh accepted timesyncd sample. The code is shared under `/usr/lib/surfacectl/rtc-sync`; the system path unit watches for synchronized network time. Four sleep-service drop-ins request a nonblocking timesyncd refresh after resume.

Install this module independently with `sudo ./install.sh --install`; remove it with `sudo ./uninstall.sh --uninstall`. It does not configure other SurfaceCTL modules or touch per-user settings.
