#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 && $# == 1 ]] || { echo "Usage: pkexec /usr/bin/bash install.sh /path/to/surfacectl_konsole_enter.so"; exit 2; }
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
artifact=$(realpath -- "$1")
receipt=${artifact%.so}.json
[[ -f $artifact && -f $receipt && ! -e /var/lib/pacman/db.lck ]]
for unit in surfacectl-maintenance.service surfacectl-aur-maintenance.service; do
    if systemctl is-active --quiet "$unit"; then echo "$unit busy"; exit 1; fi
done
# This is a local, explicitly authorized build. Do not execute it as root.
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
install -m0644 "$artifact" "$temp/plugin.so"
install -m0644 "$receipt" "$temp/build.json"
python3 -B "$src/check.py" "$temp/plugin.so" "$temp/build.json"
dest=/usr/lib/qt6/plugins/konsoleplugins/surfacectl_konsole_enter.so
backup=/var/lib/surfacectl/konsole-enter/backups/$(date +%Y%m%d-%H%M%S)
install -d -m0755 /var/lib/surfacectl/konsole-enter "$backup"
if [[ -f $dest ]]; then cp -p "$dest" "$backup/"; fi
if [[ -f /var/lib/surfacectl/konsole-enter/build.json ]]; then cp -p /var/lib/surfacectl/konsole-enter/build.json "$backup/"; fi
install -m0755 "$temp/plugin.so" "$dest.new"
mv -f "$dest.new" "$dest"
install -m0644 "$temp/build.json" /var/lib/surfacectl/konsole-enter/build.json
install -Dm755 "$src/check.py" /usr/local/libexec/surfacectl/konsole-enter-check
install -Dm644 "$src/95-surfacectl-konsole-enter.hook" /etc/pacman.d/hooks/95-surfacectl-konsole-enter.hook
/usr/local/libexec/surfacectl/konsole-enter-check
echo "Installed; restart Konsole windows when convenient. Previous plugin: $backup"
