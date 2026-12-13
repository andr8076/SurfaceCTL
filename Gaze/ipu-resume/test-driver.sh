#!/usr/bin/env bash
# Test only the published IPU6 system-sleep callback change.
# No live unloading, DKMS registration changes, firmware changes, or reboot.
set -euo pipefail
umask 077
[[ $EUID -eq 0 ]] || { echo "Run using sudo."; exit 1; }
kernel=7.3.6-arch1-1-surface
[[ $(uname -r) == "$kernel" ]] || { echo "Unexpected running kernel; stop."; exit 1; }
module="/lib/modules/$kernel/updates/dkms/intel-ipu6.ko.zst"
backup="/var/backups/gaze/ipu-resume/$kernel"
original="$backup/intel-ipu6.ko.zst"
src="$(dirname "$(readlink -f "$0")")/upstream-only/intel-ipu6.ko"
expected=ef51b776e74c4199cea27d5a4ac16ed20be857103848073eb654fdfa01ab7b8a
old_version=71A10A10B9A105DD1F79828
new_version=6B3FC704AD3157AD8CD4817
if [[ ${1:-} == restore ]]; then
    [[ -f "$original" && $(modinfo -F srcversion "$original") == "$old_version" ]] || { echo "Original backup not verified; stop."; exit 1; }
    install -m644 "$original" "$module.restore"
    mv -fT "$module.restore" "$module"
    (umask 022; depmod "$kernel")
    echo "Original signed module restored. Reboot normally."
    exit 0
fi
[[ ${1:-} == install ]] || { echo "Usage: $0 install|restore"; exit 1; }
[[ $(readlink -f "$(modinfo -F filename intel_ipu6)") == "$(readlink -f "$module")" ]] || { echo "Unexpected module path."; exit 1; }
[[ $(modinfo -F srcversion "$module") == "$old_version" ]] || { echo "Original module is not installed; stop."; exit 1; }
[[ $(sha256sum "$src" | cut -d' ' -f1) == "$expected" ]] || { echo "Candidate checksum mismatch."; exit 1; }
# Refuse to modify the module if a boot image embeds it. No initramfs is changed.
shopt -s nullglob
images=(/boot/*initramfs*surface*.img /efi/*initramfs*surface*.img)
if (( ${#images[@]} == 0 )); then
    echo "Cannot locate the Surface initramfs; stop."
    exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for img in "${images[@]}"; do
    lsinitcpio "$img" > "$tmp/initramfs-list"
    if grep -Eq '(^|/)intel[-_]ipu6([-_]isys)?\.ko([.]|$)' "$tmp/initramfs-list"; then
        echo "Camera module embedded in $img; stop without changes."
        exit 1
    fi
done
mkdir -p "$backup"
if [[ ! -e "$original" ]]; then install -m600 "$module" "$original"; fi
cmp -s "$module" "$original" || { echo "Backup differs from live original; stop."; exit 1; }
install -m600 "$src" "$tmp/intel-ipu6.ko"
[[ $(sha256sum "$tmp/intel-ipu6.ko" | cut -d' ' -f1) == "$expected" ]]
"/lib/modules/$kernel/build/scripts/sign-file" sha256 /var/lib/dkms/mok.key /var/lib/dkms/mok.pub "$tmp/intel-ipu6.ko"
[[ $(modinfo -F signer "$tmp/intel-ipu6.ko") == "$(modinfo -F signer "$original")" ]]
[[ $(modinfo -F sig_key "$tmp/intel-ipu6.ko") == "$(modinfo -F sig_key "$original")" ]]
[[ $(modinfo -F srcversion "$tmp/intel-ipu6.ko") == "$new_version" ]]
zstd -q -19 "$tmp/intel-ipu6.ko" -o "$tmp/intel-ipu6.ko.zst"
install -m644 "$tmp/intel-ipu6.ko.zst" "$module.new"
mv -fT "$module.new" "$module"
if ! (umask 022; depmod "$kernel") || [[ $(modinfo -F srcversion intel_ipu6) != "$new_version" ]]; then
    install -m644 "$original" "$module.restore"
    mv -fT "$module.restore" "$module"
    (umask 022; depmod "$kernel")
    echo "Module validation failed; original restored."
    exit 1
fi
echo "Signed test driver installed for the next boot. Original preserved at $original."
echo "Reboot normally after saving your work. The currently loaded module is unchanged."
