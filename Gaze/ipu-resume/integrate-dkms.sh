#!/usr/bin/env bash
# Register the tested patch using DKMS's native local patch mechanism.
# Rebuild only this camera driver. Do not unload any running modules.
set -euo pipefail
umask 022
[[ $EUID -eq 0 ]] || { echo "Run using sudo."; exit 1; }
kernel=7.3.6-arch1-1-surface
name=sp7-ipu4p
version=rfcv2-sb3
arch=x86_64
[[ $(uname -r) == "$kernel" ]] || { echo "Unexpected kernel; stop."; exit 1; }
src="/usr/src/$name-$version"
tree="/var/lib/dkms/$name"
live="/usr/lib/modules/$kernel/updates/dkms"
override="/etc/dkms/$name-$version.conf"
patchdir="/etc/dkms/$name/patches"
patchfile="$patchdir/surface8076-ipu-resume.patch"
base="$(dirname "$(readlink -f "$0")")"
patch="$base/ipu-resume-candidate.patch"
expected=d1a3740b06edc2806f07a898801ac036f7fae7144dd0ac8484f66c110ef61989
[[ $(sha256sum "$patch" | cut -d' ' -f1) == "$expected" ]]
[[ $(readlink -f "$tree/$version/source") == "$src" ]]
[[ ! -e "$override" && ! -e "$patchfile" ]] || { echo "DKMS override already exists; stop rather than overwrite."; exit 1; }
[[ $(sha256sum "$src/ipu6.c" | cut -d' ' -f1) == fc358125324d0748fa5cd615db97fde3ea517813767428306e1f8001bcece2b1 ]]
[[ $(sha256sum "$src/ipu6-bus.c" | cut -d' ' -f1) == 654548258287abc6367a91758883317cdd8264205f5aa816dce1a66f200e4369 ]]
patch --dry-run --batch --forward -d "$src" -p1 < "$patch"
modules=(intel-ipu6 intel-ipu6-isys ov5693 ov8865 dw9719)
versions=(639135B13E34338E48F2D34 166F44B59B66DB54DB82968 7E2D9D729D4DA400084DBB6 CEFBA42B9F99A4B97A454D3 8E92FD8E564A31076866390)
for i in "${!modules[@]}"; do
  m="${modules[i]}"
  [[ $(modinfo -F srcversion "$live/$m.ko.zst") == "${versions[i]}" ]]
done
# No boot image changes: ensure these camera drivers are not embedded.
shopt -s nullglob
images=(/boot/*initramfs*surface*.img /efi/*initramfs*surface*.img)
(( ${#images[@]} > 0 )) || { echo "Surface initramfs not found; stop."; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for img in "${images[@]}"; do
  lsinitcpio "$img" > "$tmp/list"
  if grep -Eq '(^|/)(intel[-_]ipu6([-_]isys)?|ov5693|ov8865|dw9719)\.ko([.]|$)' "$tmp/list"; then
    echo "Camera module embedded in $img; stop."; exit 1
  fi
done
# Preserve the working stage-2 binaries, original stock modules archived
# by DKMS, and the complete registration for this driver only.
backup="/var/backups/gaze/ipu-resume/dkms-$(date +%Y%m%d-%H%M%S)"
install -d -m700 "$backup" "$backup/installed"
cp -a "$tree" "$backup/dkms-tree"
cp -a "$src" "$backup/original-source"
for m in "${modules[@]}"; do cp -a "$live/$m.ko.zst" "$backup/installed/"; done
echo "Recovery backup: $backup"
phase=build
rollback() {
  local rc=$?
  trap - ERR
  set +e
  echo "Integration failed during $phase; restoring saved state."
  rm -f "$override" "$patchfile"
  # A failed DKMS install may have restored archived stock modules to the
  # kernel tree. Remove only files proven identical to our saved archives.
  if [[ $phase == install ]]; then
    for origin in "$backup/dkms-tree/original_module/$kernel/$arch/"*.origin; do
      archive="${origin%.origin}"
      dest=$(head -n1 "$origin")
      case "$dest" in
        "/usr/lib/modules/$kernel/kernel/"*)
          if [[ -f "$dest" && -f "$archive" ]] && cmp -s "$dest" "$archive"; then
            rm -f "$dest"
          fi
          ;;
      esac
    done
    mkdir -p "$live"
    for m in "${modules[@]}"; do
      install -m644 "$backup/installed/$m.ko.zst" "$live/$m.ko.zst.restore" &&
      mv -fT "$live/$m.ko.zst.restore" "$live/$m.ko.zst" || echo "ERROR restoring $m"
    done
  fi
  if mv "$tree" "$backup/failed-tree"; then
    cp -a "$backup/dkms-tree" "$tree" || echo "ERROR restoring DKMS tree"
  else
    echo "ERROR moving failed DKMS tree"
  fi
  depmod "$kernel" || echo "ERROR regenerating module index"
  echo "Recovery backup retained: $backup. Do not reboot if any restore error is reported."
  exit "$rc"
}
trap rollback ERR
install -Dm644 "$patch" "$patchfile"
install -m644 "$base/sp7-ipu4p-rfcv2-sb3.conf" "$override"
# DKMS build --force refreshes the build cache; currently loaded modules remain.
dkms build -m "$name" -v "$version" -k "$kernel" -a "$arch" --force -j 4
built="$tree/$version/$kernel/$arch/module"
for i in "${!modules[@]}"; do
  m="${modules[i]}"
  [[ $(modinfo -F srcversion "$built/$m.ko.zst") == "${versions[i]}" ]]
  [[ $(modinfo -F sig_key "$built/$m.ko.zst") == "$(modinfo -F sig_key "$backup/installed/$m.ko.zst")" ]]
done
phase=install
dkms install -m "$name" -v "$version" -k "$kernel" -a "$arch" --force
for i in "${!modules[@]}"; do
  m="${modules[i]}"
  [[ $(modinfo -F srcversion "$live/$m.ko.zst") == "${versions[i]}" ]]
  cmp "$built/$m.ko.zst" "$live/$m.ko.zst"
done
status=$(dkms status -m "$name" -v "$version" -k "$kernel")
echo "$status"
[[ "$status" == *installed* && "$status" != *Differences* ]]
trap - ERR
echo "SUCCESS: DKMS rebuilt and installed the exact tested source versions."
echo "Local patch: $patchfile"
echo "Local configuration: $override"
echo "Original source untouched; backup: $backup"
echo "Compatible future 7.3 Surface kernel builds automatically receive the patch."
echo "Current loaded modules unchanged. No reboot initiated."
