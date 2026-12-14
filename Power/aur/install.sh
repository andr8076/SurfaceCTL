#!/bin/bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'One-time administrator authorization required'; exit 1; }
owner="${1:-}"
[[ $# -eq 1 && "$owner" =~ ^[a-z_][a-z0-9_-]*$ && "$owner" != root ]] || { echo "Usage: sudo $0 username"; exit 2; }
id "$owner" >/dev/null
[[ $(getent passwd "$owner" | cut -d: -f6) == "/home/$owner" ]] || { echo "AUR sandbox requires a conventional /home/username account"; exit 1; }
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
for service in surfacectl-maintenance.service surfacectl-aur-maintenance.service; do
    if systemctl is-active --quiet "$service"; then echo "$service is busy; try again after maintenance."; exit 1; fi
done
[[ -x /usr/local/libexec/surfacectl-maintenance.py ]] || { echo 'Install the existing official maintenance backend first.'; exit 1; }
for executable in git makepkg pacman vercmp gpg systemd-run systemd-sysusers; do
    [[ -x /usr/bin/$executable ]] || { echo "Missing required executable: $executable"; exit 1; }
done
/usr/bin/pacman -Q base-devel >/dev/null
# Create only the dedicated, non-login build identity.
install -Dm644 surfacectl-aur.conf /etc/sysusers.d/surfacectl-aur.conf
/usr/bin/systemd-sysusers /etc/sysusers.d/surfacectl-aur.conf
IFS=: read -r _name _pass uid _gid _desc _home shell < <(getent passwd surfacectl-aur)
[[ $uid -gt 0 && $uid -lt 1000 && $shell == /usr/bin/nologin && $(id -Gn surfacectl-aur) == surfacectl-aur ]] || { echo 'Unexpected build account configuration'; exit 1; }
install -Dm755 aur_worker.py /usr/local/libexec/surfacectl-aur-maintenance.py
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
sed "s/@SURFACECTL_OWNER@/$owner/g" aur_build.py > "$tmp/aur_build.py"
install -Dm755 "$tmp/aur_build.py" /usr/local/libexec/surfacectl-aur-build.py
# Exercise the exact isolated build path without installing any package.
/usr/bin/python3 -I -B /usr/local/libexec/surfacectl-aur-maintenance.py --self-test
install -Dm644 surfacectl-aur-maintenance.service /etc/systemd/system/surfacectl-aur-maintenance.service
sed "s/@SURFACECTL_OWNER@/$owner/g" 49-surfacectl-aur.rules > "$tmp/49-surfacectl-aur.rules"
install -Dm644 "$tmp/49-surfacectl-aur.rules" /etc/polkit-1/rules.d/49-surfacectl-aur.rules
systemctl daemon-reload
echo 'Automatic AUR maintenance installed; no updates were started.'
echo 'The existing SurfaceCTL AUR checkbox controls the new stage.'
