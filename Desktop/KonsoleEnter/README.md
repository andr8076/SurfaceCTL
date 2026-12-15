# Konsole Enter
The plugin uses Konsole's private C++ ABI. Build against the exact upstream release and installed packaged libraries, rather than changing plugin metadata to bypass compatibility checks.

Run ./rebuild.sh as a regular desktop user. It configures the matching KDE release and builds only our plugin, with metadata generated from the installed version and a receipt of package, library and plugin hashes. Review the build and run the printed administrator installation command. Existing Konsole windows can be left open; new processes load the revised plugin. The installer stores a rollback copy. It installs a pacman post-transaction hook that checks the ABI after Konsole upgrades and explicitly warns when a new build is required. No package is pinned and no compiler or network download runs from a privileged package hook. Upstream ABI changes may still require adapting the plugin's source.

Verified on Konsole 26.12.0: linked against packaged libraries with no unresolved symbols, loaded successfully in isolated offscreen Konsole, and registered the Enter session action. The button's interaction in the live terminal should be verified by the user.
