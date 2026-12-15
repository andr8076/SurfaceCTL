# KDE Control Station compatibility
Reviewed third-party KDE Control Station 2.8.0 with Plasma 6.8.4. This patch is a user-level customization; it does not replace system Plasma packages. It preserves the existing layout and prior lazy-page optimization.

The power and night-light controllers now prefer the currently available API rather than waiting for an asynchronous version command. The new inhibition model is adapted using the actual active flag, the manual-error alias is corrected, layout spacing uses Kirigami.Units, and playback muting uses the split sink API when available. Hotspot state uses the current handler's observable state, retaining the older signals only for the legacy interface.

Run ./apply.sh --check, then ./apply.sh as the intended desktop user. The installer checks the reviewed applet version, verifies patch context and backs up the applet before applying. It is idempotent and does not overwrite unknown upstream versions. Log out/in to reload it. After an upstream upgrade, check and rebase this patch rather than forcing it.

Isolated Plasma offscreen startup: the selected QML type/binding/layout/API error patterns fell from 28 to 0; a separate test instantiated the network page. Generic offscreen/shadow/font warnings remain. Physical controls (mute, hotspot, sleep inhibition and night light) have not been toggled in the live session.
