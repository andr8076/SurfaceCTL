# SurfaceCTL Gaze: KDE Polkit face feedback

KDE upstream tag v6.8.4, commit 8a20c9c3150800da49339f845f5755c7ef968bc9.
Patch: kde-face-feedback-6.8.4.patch (apply to matching upstream source).
Build: cmake -S kde-agent -B build-kde-agent -G Ninja -DCMAKE_BUILD_TYPE=Release
Then: cmake --build build-kde-agent --target polkit-kde-authentication-agent-1 -j 4

Installed binary: /usr/local/libexec/surfacectl-polkit-kde-agent-6.8.4
Global drop-in: /etc/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf
Install with: sudo ./Gaze/polkit/install-agent.sh --install
The drop-in uses the custom build only with KDE package 6.8.4-1; otherwise the vendor agent is used.
The original /usr/lib/polkit-kde-authentication-agent-1 is unchanged.
PAM, polkit rules, Gaze configuration, biometric matching and explicit confirmation are unchanged.
The existing face-verified PAM message changes the desktop dialog to a positive state.
Successful authorization with an empty password field after this message leaves a 600 ms visual acknowledgement.
Password fallback remains available. No automated confirmation or authorization is added.

Rollback: run `sudo ./Gaze/polkit/install-agent.sh --uninstall`, then:
systemctl --user daemon-reload
systemctl --user restart plasma-polkit-agent.service

Interactive test: pkexec --disable-internal-agent /usr/bin/true

UI refinement: hide the empty password field after face verification, focus Confirm, and expose Use password for manual fallback. Existing typed passwords are retained. Enter and keypad Enter explicitly confirm when Confirm is focused.
