#!/usr/bin/env bash
# Performance-only ALO release. Existing security configuration and enrollment are retained.
set -Eeuo pipefail
umask 022
[[ $EUID -eq 0 ]] || { echo "Run using administrator privileges."; exit 1; }
[[ $# -eq 0 ]] || { echo "No arguments are needed."; exit 2; }
base="$(dirname "$(readlink -f "$0")")"
bundle=/var/lib/surfacectl/gaze-ui
guard=/usr/local/libexec/surfacectl/gaze-ui-update-guard
config=/etc/gaze/config.toml
old=cd6650d80a8dba512d19c511968e6a1e91cc594913e4c6e82e525ef1cfcccc6b
learn=/etc/gaze/adaptive-enrollment.enabled
schedule=/etc/gaze/adaptive-inference.enabled
latency=/etc/gaze/adaptive-latency.enabled
threads=/etc/gaze/adaptive-threads.enabled
pending=/run/gaze/8-thread-startup.pending
[[ -f "$threads" && ! -L "$threads" && $(stat -c '%u:%a' "$threads") == "0:644" && $(cat "$threads") == enabled ]]
[[ ! -e "$pending" && ! -L "$pending" ]]
[[ -f "$latency" && ! -L "$latency" && $(stat -c '%u:%a' "$latency") == "0:644" && $(cat "$latency") == enabled ]]
[[ $(pacman -Q gaze-bin) == "gaze-bin 0.6.1-1" ]]
[[ $(pacman -Q plasma-desktop) == "plasma-desktop 6.8.4-1" ]]
[[ $(sha256sum /usr/bin/gazed | cut -d' ' -f1) == "$old" ]]
[[ $(sha256sum "$bundle/gazed" | cut -d' ' -f1) == "$old" ]]
[[ $(sha256sum "$guard" | cut -d' ' -f1) == 22df38911b35da2908cac39c7a3133ddbf0cffaf18c7bc9beee492c0bfa62938 ]]
[[ ! -e "$bundle/update-review-needed" ]]
for marker in "$learn" "$schedule"; do
    [[ -f "$marker" && ! -L "$marker" && $(stat -c '%u:%a' "$marker") == "0:644" ]]
    [[ $(cat "$marker") == enabled ]]
done
(cd "$base"; sha256sum -c SHA256SUMS)
systemctl is-active --quiet gazed
python3 -I - <<'PY'
import tomllib
c=tomllib.load(open("/etc/gaze/config.toml","rb"))
assert c["security"]["level"] in ("high","maximum")
assert c["auth"]["require_attention"] is True
assert c["auth"]["require_confirmation_elevation"] is True
assert c["liveness"]["enabled"] and c["liveness"]["ir_model"]
assert c["liveness"]["threshold"] >= .8 and c["liveness"]["ir_threshold"] >= .5
assert c["storage"]["encrypt_templates"]
assert c["cameras"]["rgb"] == r"libcamera:\_SB_.PCI0.I2C2.CAMF"
assert c["cameras"]["ir"] == r"libcamera:\_SB_.PCI0.I2C3.CAM3"
assert c["cameras"]["parallel_capture"] == "always"
assert not c["cameras"]["allow_nonphysical_rgb"] and not c["cameras"]["allow_untrusted_rgb_writers"]
assert c["inference"]["device"]=="cpu"
assert c["inference"]["execution_provider"] == "cpu"
PY
backup="/var/backups/gaze/workload-adaptation-preinstall-$(date +%Y%m%d-%H%M%S)"
install -d -m700 "$backup"
cp -a /usr/bin/gazed "$backup/gazed"
cp -a "$guard" "$backup/gaze-ui-update-guard"
cp -a "$bundle/gaze-0.6.1-surfacectl.patch" "$backup/"
cp -a "$config" "$backup/config.toml"
replace() {
    local src="$1" dst="$2" mode="$3" tmp
    tmp=$(mktemp "$(dirname "$dst")/.surface-gaze.XXXXXX")
    install -m "$mode" "$src" "$tmp" && mv -fT "$tmp" "$dst"
}
rollback() {
    local rc=$?
    trap - ERR
    set +e
    systemctl stop gazed
    rm -f "$pending"
    replace "$backup/gazed" /usr/bin/gazed 755
    replace "$backup/gazed" "$bundle/gazed" 644
    replace "$backup/gaze-ui-update-guard" "$guard" 755
    replace "$backup/gaze-0.6.1-surfacectl.patch" "$bundle/gaze-0.6.1-surfacectl.patch" 644
    systemctl start gazed
    echo "Installation failed; previous daemon restored. Backup: $backup"
    exit "$rc"
}
trap rollback ERR
systemctl stop gazed
replace "$base/gazed" "$bundle/gazed" 644
replace "$base/gazed" /usr/bin/gazed 755
replace "$base/gaze-ui-update-guard" "$guard" 755
replace "$base/gaze-0.6.1-surfacectl.patch" "$bundle/gaze-0.6.1-surfacectl.patch" 644
"$guard"
test ! -e "$bundle/update-review-needed"
# Keep all existing opt-in markers and performance histories unchanged.
timeout 60s systemctl start gazed
systemctl is-active --quiet gazed
cmp "$config" "$backup/config.toml"
cmp /usr/bin/gazed "$bundle/gazed"
busctl --system introspect com.gundulabs.Gaze /com/gundulabs/Gaze com.gundulabs.Gaze > "$backup/interface.txt"
grep -q 'AdaptiveStatus' "$backup/interface.txt"
grep -q 'DiscardAdaptive' "$backup/interface.txt"
grep -q 'ReviewAdaptive' "$backup/interface.txt"
for marker in "$learn" "$schedule"; do
    [[ -f "$marker" && ! -L "$marker" && $(cat "$marker") == enabled ]]
done
[[ -f "$latency" && $(cat "$latency") == enabled ]]
[[ -f "$threads" && ! -L "$threads" && $(stat -c '%u:%a' "$threads") == "0:644" && $(cat "$threads") == enabled ]]
for attempt in {1..10}; do
    [[ ! -e "$pending" ]] && break
    sleep 1
done
[[ ! -e "$pending" ]]
trap - ERR
echo "Workload-aware adaptive thread observations installed."
echo "The inference backend, enrollment, camera settings and security requirements were preserved."
echo "Learning remains quarantine-only. No approved-memory or authorization-interface changes included."
echo "Recovery backup: $backup"
echo "Eligible observations are grouped by workload and slots; exclusions are explicitly logged."
