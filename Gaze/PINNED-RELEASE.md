# Reviewed Gaze release hold

On 2026-12-15, Surface8076 was restored to the reviewed custom Gaze 0.6.1-1 release after the upstream 0.6.2 update replaced the custom daemon and PAM module. The original AUR recipes were retrieved at gaze-bin be76436, gaze-gui-bin 5a41dfc and gaze-kde-bin 8edcfd7; their source archive checksums and the stock daemon/PAM hashes matched the existing recovery guard. The guard restored the reviewed custom binaries. Existing authentication configuration and PAM files were unchanged.

For this device, the [options] section of /etc/pacman.conf contains:

```ini
IgnorePkg = gaze gaze-*
```

This protects the core, GUI, KDE integration and debug packages against routine updates. SurfaceCTL AUR maintenance now respects pacman's IgnorePkg patterns at candidate selection and again immediately before explicit package installation, including split/debug packages. Explicit manual package installation can override pacman exclusions; do not do so without reviewing compatibility. Other packages are not pinned by this rule.

Keep the version hold until a deliberate, reviewed migration restores the custom daemon, PAM and UI features, verifies authentication, and updates the recovery guard. Review upstream security fixes separately; pinning does not resolve existing storage-security warnings. No biometric data, binary backups or local secrets belong in Git.
