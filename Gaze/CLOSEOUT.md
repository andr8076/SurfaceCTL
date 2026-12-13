# Surface8076 Gaze: project closeout

Status: closed at the user's request, 2026-12-13.

## Installed release
- workload-adaptation/gazed
- SHA-256: d5ceb396889e09e0c169d901d49970193030ecc8d221ec928658ee9185fde139
- Installed daemon and package update guard match the release.
- Release checksums verified; source patch, installer, test/build logs,
  and recovery copies retained. The daemon is enabled and running.
- Latest daemon regression run: 417 passed, zero failed, two ignored.

## Operational features
Existing recognition, attention, liveness, high-security policy, physical
camera requirements and elevation confirmation retained. Adaptive enrollment
remains quarantine-only; no automatic template promotion was deployed.
Adaptive inference scheduling and workload-aware latency learning remain
enabled. No experimental OpenVINO backend deployed.

ALO was observed persisting observations, surviving a reboot, selecting an
eight-thread trial at startup, and retaining the four-thread preference after
both low-workload/two-slot arms reached eight successful samples. Final
observed counts: four threads 8/13 delivered; eight threads 10/11 delivered.
Nearest-rank medians 4314 ms and 3893 ms respectively. The 9.8% observed gain
did not meet the 15% switch threshold; changing lighting confounded these
comparisons. Current process uses eight threads from the completed trial.
Normal future daemon starts choose according to the existing policy; no
manual switch, forced restart, or additional test is required.

## Closed experiment
Adaptive infrared exposure was investigated but not deployed. The utility
and diagnostic logs are archived under archive/. The exposure sweep was not
run. Sensor controls at closeout: exposure 504, gain 128, vertical blanking
1244, test pattern disabled. No exposure test process or pending installer
was running at closeout. No camera, enrollment, or security settings were
changed during closeout. There are no scheduled experiments or required
manual tests.

Known limitation: direct sunlight can interfere with IR verification.
Shading the camera/face restored successful authentication during testing.
Adaptive exposure and lighting-aware performance comparisons are outside
the final delivered scope. Performance learning may continue through
ordinary use; no guarantee of future speed gains or biometric equivalence
beyond the observed tests is implied.

## Recovery
Keep workload-adaptation/ and prior release folders for local recovery.
Do not reset the source tree: its changes are the existing custom Gaze
implementation. The installed update guard is unchanged.
