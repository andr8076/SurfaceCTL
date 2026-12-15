# Base system dependencies
On Arch Linux Surface8076, install the distribution's supported tools with pacman:
- dosfstools: supplies fsck.fat for the existing EFI /boot mount's fstab pass number 2.
- wireless-regdb (pulls iw): signed wireless regulatory database and inspection tool. Let the Wi-Fi driver and AP handle the current regulatory domain; do not override it with a fixed country.
- rtkit: standard D-Bus realtime scheduling broker for PipeWire and WirePlumber.

Use a fully updated system and ordinary signed repository packages. Do not refresh package databases alone or force dependency overrides. No custom filesystem check daemon or manual service override is needed. systemd generates the /boot fsck dependency once the checker is installed. On the next boot check journalctl -b -u 'systemd-fsck@*' and kernel logs; do not run a repairing FAT checker on a mounted EFI partition. If warnings recur after a successful check, investigate the shutdown/unmount sequence and firmware.

Discover's PackageKit backend is optional and marked not recommended by the Arch package. Do not add a competing package manager just to eliminate that warning. Investigate Steam runtime GTK module warnings only if actual functionality is affected.

Gaze's storage warning remains a separate security project: TPM-sealed secrets alone do not provide full-disk encryption. Plan a backup/recovery and encryption migration before changing authentication storage.
