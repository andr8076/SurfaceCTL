#!/usr/bin/env bash
# Enable the existing upstream Gaze Polkit support, without changing Polkit policy.
set -euo pipefail
umask 022
[[ $EUID -eq 0 ]] || { echo "Run using administrator privileges."; exit 1; }
vendor=/usr/lib/pam.d/polkit-1
target=/etc/pam.d/polkit-1
[[ ! -e "$target" && ! -L "$target" ]] || { echo "Local Polkit PAM override exists; refusing to overwrite."; exit 1; }
[[ $(sha256sum "$vendor" | cut -d' ' -f1) == a4454c54582a86fd4560321b22ffb7639485968438a07d5412fadc102d62cf49 ]] || { echo "Vendor Polkit stack changed; review required."; exit 1; }
[[ $(pacman -Q gaze-bin) == "gaze-bin 0.6.1-1" ]]
[[ $(sha256sum /usr/lib/security/pam_gaze.so | cut -d' ' -f1) == 23205f29dea4a370f4eebe3245db5fffb68b81f9cd7c638ddfc5dd11aa23f163 ]]
[[ $(sha256sum /usr/bin/gazed | cut -d' ' -f1) == 7d03389693f475ea5b0287e339be85e379269166e764bde507f8247468d589bd ]]
[[ $(gaze config get auth.require_confirmation_elevation) == true ]] || { echo "Elevation confirmation is not enabled; stop."; exit 1; }
[[ $(gaze config get security.level) == high ]] || { echo "Unexpected security level; stop."; exit 1; }
systemctl is-active --quiet gazed
systemctl is-active --quiet polkit
[[ -f /usr/lib/security/pam_faillock.so ]]
backup=/var/backups/gaze/polkit
install -d -m700 "$backup"
install -m600 "$vendor" "$backup/vendor-polkit-1"
tmp=$(mktemp /etc/pam.d/.polkit-1-gaze.XXXXXX)
trap 'rm -f "$tmp"' EXIT
awk '
  !added && $1 == "auth" {
    print "# SurfaceCTL Gaze: account lockout first; face or password with explicit confirmation."
    print "auth       requisite    pam_faillock.so preauth"
    print "auth       sufficient   pam_gaze.so simultaneous"
    added=1
  }
  { print }
  END { if (!added) exit 1 }
' "$vendor" > "$tmp"
chown root:root "$tmp"
chmod 644 "$tmp"
# Hard-link creation fails rather than overwriting a concurrently created override.
ln "$tmp" "$target"
echo "Graphical administrator authentication enabled. No Polkit authorization rules changed."
cat "$target"
echo "New PAM conversations use the new stack; no daemon restart needed."
echo "Test from your KDE terminal: pkexec --disable-internal-agent /usr/bin/true"
