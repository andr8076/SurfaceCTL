# Packaging

This directory contains staged systemd unit source definitions. The per-module installers installed equivalent units on the reference machine on 2026-12-14; this Packaging tree itself was not copied wholesale.

User units point to shared `/usr/lib/surfacectl` code paths and run in each account's user manager. Preferences and learning state remain per account under XDG paths. System units provide machine-wide services. Do not copy or enable the captured service tree wholesale.

The runtime authorization sources now allow fixed battery and HWP operations to active local users, require the GPU control caller to own the active seat0 session, and limit package maintenance to active local `wheel` administrators. Existing per-module installer files still need a separate compatibility pass before use with the converted runtime.

GPU icons are module assets for shared installation. The GPU module remains specific to the tested Surface Book 3 NVIDIA hardware; device IDs and firmware/kernel gates are retained.
