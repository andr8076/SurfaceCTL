# Publication checklist

- [x] Collect current source and upstream patches in a separate local repository.
- [x] Remove compiled binaries, build trees, biometric/runtime data and private settings from the collection.
- [x] Replace hardcoded personal usernames and home paths in collected source and service definitions.
- [x] Validate five upstream patches against the local pinned source indexes.
- [x] Run Power and Tablet unit tests (176 passed: 171 Power, 5 Tablet).
- [x] Preserve GPU widget icons and document the reference hardware.
- [x] Review complete content for secrets, personal details, and stale development artifacts (no secrets found; tracked bytecode removed; captured Gaze development artifacts remain explicitly marked as unreconciled).
- [ ] Confirm licenses and redistribution requirements for all modules.
- [ ] Verify runtime GPU widget changes and actual administrator installer behavior on a clean compatible system (first live migration performed on the reference machine; clean-system validation remains).
- [ ] Reconcile Gaze release tooling, build artifacts and exact upstream sources.
- [ ] Implement and test each module’s own reproducible installation and removal, independently (global installers are implemented for Power, GPU, utilities, JW Library, Gaze cue, KWin scripts, Steam, KBoard and TouchSwipe; first live migration passed, but removal/rollback and second-account tests remain).
- [ ] Set local Git author identity, commit reviewed content, and authorize public push.

The source conversion no longer depends on a conventional checkout path at runtime. Power retains a read-only, per-user settings migration from `~/Projects/SurfaceCTL/Power/settings.json`. Per-module installers and service snapshots still need a separate compatibility review before release. The working Surface8076 installation is unchanged.
