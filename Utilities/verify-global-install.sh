#!/usr/bin/env bash
# Read-only verification of the SurfaceCTL global installation.
# Run this as the logged-in desktop user you want to test.
# Per-user preferences, KDE/KWin enablement, Steam/KBoard options and app data
# are intentionally out of scope.
set -u

pass=0
warn=0
fail=0

ok()      { printf 'PASS  %s\n' "$*"; ((pass++)); }
warning() { printf 'WARN  %s\n' "$*"; ((warn++)); }
bad()     { printf 'FAIL  %s\n' "$*"; ((fail++)); }
section() { printf '\n=== %s ===\n' "$*"; }

have() { command -v "$1" >/dev/null 2>&1; }
first_cmd() { type -P "$1" 2>/dev/null || true; }

check_cmd() {
    local cmd=$1
    if ! have "$cmd"; then
        bad "missing command: $cmd"
        return
    fi
    local path
    path=$(first_cmd "$cmd")
    case "$path" in
        /usr/bin/*|/usr/local/bin/*) ok "$cmd -> $path" ;;
        *) warning "$cmd resolves to non-global path: $path" ;;
    esac
}

check_path() {
    if [[ -e $1 ]]; then ok "present: $1"; else bad "missing: $1"; fi
}

check_manifest() {
    local manifest=$1
    if [[ ! -r $manifest ]]; then
        bad "manifest not readable: $manifest"
    elif (cd / && sha256sum --status -c "$manifest" >/dev/null 2>&1); then
        ok "manifest verified: $manifest"
    else
        bad "manifest failed: $manifest"
    fi
}

check_user_unit() {
    local unit=$1
    local state fragment
    state=$(systemctl --user is-active "$unit" 2>/dev/null || true)
    fragment=$(systemctl --user show "$unit" -p FragmentPath --value 2>/dev/null || true)
    if [[ $state == active && $fragment == /usr/lib/systemd/user/* ]]; then
        ok "$unit active from $fragment"
    elif [[ $state == active ]]; then
        bad "$unit active from unexpected $fragment"
    else
        bad "$unit is $state (fragment ${fragment:-missing})"
    fi
}

check_user_unit_available() {
    local unit=$1
    local fragment
    fragment=$(systemctl --user show "$unit" -p FragmentPath --value 2>/dev/null || true)
    if [[ $fragment == /usr/lib/systemd/user/* ]]; then
        ok "$unit available from $fragment"
    else
        bad "$unit has unexpected fragment: ${fragment:-missing}"
    fi
}

check_system_unit() {
    local unit=$1
    local expect=${2:-active}
    local state fragment
    state=$(systemctl is-active "$unit" 2>/dev/null || true)
    fragment=$(systemctl show "$unit" -p FragmentPath --value 2>/dev/null || true)
    if [[ $state == "$expect" ]]; then
        ok "$unit is $state (${fragment:-missing})"
    else
        bad "$unit is $state, expected $expect"
    fi
}

check_json() {
    local label=$1
    local payload=$2
    local expression=$3
    if [[ -z $payload ]]; then
        bad "$label returned no data"
    elif python3 -c "$expression" "$payload" >/dev/null 2>&1; then
        ok "$label"
    else
        bad "$label output did not match expectations: ${payload:0:160}"
    fi
}

section "Identity and session"
printf 'user=%s uid=%s host=%s\n' "$(id -un)" "$(id -u)" "$(hostname)"
printf 'kernel=%s plasma=%s kwin=%s\n' "$(uname -r)" "$(plasmashell --version 2>/dev/null || echo unknown)" "$(kwin_wayland --version 2>/dev/null || echo unknown)"
printf 'XDG_RUNTIME_DIR=%s WAYLAND_DISPLAY=%s DISPLAY=%s\n' "${XDG_RUNTIME_DIR:-}" "${WAYLAND_DISPLAY:-}" "${DISPLAY:-}"
printf 'groups=%s\n' "$(id -Gn)"

if [[ $(id -u) -eq 0 ]]; then
    bad "run this inside the graphical desktop user session, not as root"
else
    ok "running as non-root desktop user"
fi

sku=$(cat /sys/class/dmi/id/product_sku 2>/dev/null || true)
if [[ $sku == Surface_Book_3_1899 ]]; then
    ok "Surface Book 3 product SKU"
else
    warning "unexpected product SKU: ${sku:-unknown}"
fi
case $(uname -r) in
    *surface*) ok "surface kernel" ;;
    *) warning "kernel does not identify as a Surface kernel" ;;
esac

if [[ -n ${WAYLAND_DISPLAY:-} && -n ${XDG_RUNTIME_DIR:-} ]]; then
    ok "Wayland session environment present"
else
    bad "not a Wayland desktop session (WAYLAND_DISPLAY/XDG_RUNTIME_DIR missing)"
fi

if have systemctl && systemctl --user show-environment >/dev/null 2>&1; then
    ok "systemd user manager reachable"
else
    bad "systemd user manager unavailable"
fi

session=$(loginctl show-seat seat0 -p ActiveSession --value 2>/dev/null || true)
if [[ -z $session ]]; then
    bad "no active seat0 session"
else
    session_uid=$(loginctl show-session "$session" -p User --value 2>/dev/null || true)
    session_active=$(loginctl show-session "$session" -p Active --value 2>/dev/null || true)
    session_remote=$(loginctl show-session "$session" -p Remote --value 2>/dev/null || true)
    session_seat=$(loginctl show-session "$session" -p Seat --value 2>/dev/null || true)
    session_type=$(loginctl show-session "$session" -p Type --value 2>/dev/null || true)
    if [[ $session_uid == "$(id -u)" && $session_active == yes && $session_remote == no \
          && $session_seat == seat0 && $session_type == wayland ]]; then
        ok "this account owns the active local seat0 Wayland session"
    else
        bad "session does not match active local seat0 user (uid=$session_uid active=$session_active remote=$session_remote seat=$session_seat type=$session_type)"
    fi
fi

section "Global paths and manifests"
for path in \
    /usr/lib/surfacectl/power /usr/lib/surfacectl/gpu /usr/lib/surfacectl/utilities \
    /usr/lib/surfacectl/integrations/jw-library /usr/lib/surfacectl/integrations/steam \
    /usr/lib/surfacectl/integrations/kboard /usr/lib/surfacectl/gaze \
    /usr/lib/surfacectl/display-recovery /usr/lib/surfacectl/tablet \
    /usr/lib/surfacectl/power/lid-display /usr/lib/surfacectl/rtc-sync \
    /usr/lib/surfacectl/touchswipe \
    /usr/share/kwin/scripts/surface8076-desktop-shortcuts \
    /usr/share/kwin/scripts/surface8076-quickaccess \
    /usr/share/kwin/scripts/jw-library-lifecycle \
    /usr/share/plasma/plasmoids/com.surface8076.gpucontrol \
    /usr/share/applications/org.devl0rd.kboard.desktop \
    /usr/share/applications/surfacectl-power.desktop \
    /etc/systemd/user/wireplumber.service.d/95-surface-camera.conf; do
    check_path "$path"
done

for manifest in \
    /usr/lib/surfacectl/power/.content.sha256 \
    /usr/lib/surfacectl/gpu/.content.sha256 \
    /usr/lib/surfacectl/utilities/.content.sha256 \
    /usr/lib/surfacectl/integrations/jw-library/.content.sha256 \
    /usr/lib/surfacectl/integrations/steam/.content.sha256 \
    /usr/lib/surfacectl/integrations/kboard/.content.sha256 \
    /usr/lib/surfacectl/gaze/.content.sha256 \
    /usr/lib/surfacectl/tablet/.content.sha256 \
    /usr/share/kwin/scripts/.content.sha256; do
    check_manifest "$manifest"
done
[[ -f /usr/lib/surfacectl/touchswipe/plugin.sha256 ]] && \
    (cd / && sha256sum --status -c /usr/lib/surfacectl/touchswipe/plugin.sha256 >/dev/null 2>&1) && \
    ok "manifest verified: TouchSwipe plugin" || bad "TouchSwipe plugin manifest failed"

section "Global commands"
for cmd in \
    surfacectl-power surface-qr-scanner surface-quick-controls \
    surface-gpu-control surface-gpu-ensure-nodes surface-steam-game-shell \
    kboard-intel jw-library; do
    check_cmd "$cmd"
done

section "Global user units"
check_user_unit surfacectl-power.service
check_user_unit surfacectl-tablet.service
check_user_unit surfacectl-display-recovery.service
check_user_unit surfacectl-lid-display.service
check_user_unit surfacectl-gaze-cue.service
check_user_unit jw-library-launcher.path
check_user_unit surface-dtx-userd.service
check_user_unit wireplumber.service
check_user_unit_available surfacectl-extra-maintenance.service
for want in \
    surfacectl-power.service surfacectl-tablet.service surfacectl-display-recovery.service \
    surfacectl-lid-display.service surfacectl-gaze-cue.service; do
    link=/etc/systemd/user/graphical-session.target.wants/$want
    if [[ -L $link && $(readlink "$link") == ../../../../usr/lib/systemd/user/$want ]]; then
        ok "global enablement: $want"
    else
        bad "global enablement missing or wrong: $link"
    fi
done
link=/etc/systemd/user/default.target.wants/jw-library-launcher.path
if [[ -L $link && $(readlink "$link") == ../../../../usr/lib/systemd/user/jw-library-launcher.path ]]; then
    ok "global enablement: jw-library-launcher.path"
else
    bad "global enablement missing or wrong: $link"
fi
link=/etc/systemd/user/default.target.wants/surface-dtx-userd.service
if [[ -L $link && $(readlink "$link") == ../../../../usr/lib/systemd/user/surface-dtx-userd.service ]]; then
    ok "global enablement: surface-dtx-userd.service"
else
    bad "global enablement missing or wrong: $link"
fi

section "DTX user daemon"
check_path /usr/lib/surfacectl/dtx/surface-dtx-userd
check_path /etc/systemd/user/surface-dtx-userd.service.d/90-surfacectl-notifications.conf
grep -q '^ExecStart=/usr/lib/surfacectl/dtx/surface-dtx-userd --no-log-time$' \
    /etc/systemd/user/surface-dtx-userd.service.d/90-surfacectl-notifications.conf 2>/dev/null && \
    ok "DTX unit drop-in uses the global daemon" || bad "DTX unit drop-in is wrong or missing"
if grep -aq 'Tablet can be detached' /usr/lib/surfacectl/dtx/surface-dtx-userd 2>/dev/null &&
   grep -aq 'transient' /usr/lib/surfacectl/dtx/surface-dtx-userd 2>/dev/null; then
    ok "global DTX daemon has tablet wording and transient notifications"
else
    bad "global DTX daemon is missing the notification patch"
fi
if systemctl --user cat surface-dtx-userd.service >/dev/null 2>&1; then
    dtx_exec=$(systemctl --user show surface-dtx-userd.service -p ExecStart --value 2>/dev/null || true)
    if grep -q '/usr/lib/surfacectl/dtx/surface-dtx-userd' <<<"$dtx_exec"; then
        ok "DTX user daemon uses the global patched binary"
    else
        bad "DTX user daemon does not use the global patched binary: ${dtx_exec:-unavailable}"
    fi
    dtx_pid=$(systemctl --user show surface-dtx-userd.service -p MainPID --value 2>/dev/null || true)
    if [[ $dtx_pid =~ ^[0-9]+$ && $dtx_pid -gt 0 ]]; then
        dtx_exe=$(readlink -f "/proc/$dtx_pid/exe" 2>/dev/null || true)
        if [[ $dtx_exe == /usr/lib/surfacectl/dtx/surface-dtx-userd ]]; then
            ok "running DTX user daemon is the global patched binary"
        else
            bad "running DTX user daemon is not the global patched binary: ${dtx_exe:-unavailable}"
        fi
    else
        warning "DTX user daemon is not running in this session"
    fi
else
    warning "DTX user unit is not available in this session"
fi

section "Machine services"
check_system_unit surface-rtc-sync.path
check_system_unit surfacectl-battery-session-cleanup.timer
check_system_unit surfacectl-battery-shutdown.service
for unit in surfacectl-battery-sleep.service surfacectl-battery-session-cleanup.timer; do
    enabled=$(systemctl is-enabled "$unit" 2>/dev/null || true)
    [[ $enabled == enabled ]] && ok "$unit enabled" || bad "$unit not enabled"
done
for unit in surface-gpu-init.service surface-gpu-recovery.timer; do
    check_system_unit "$unit" active
done
hwp_result=$(systemctl show surfacectl-hwp-profile.service -p Result --value 2>/dev/null || true)
hwp_enabled=$(systemctl is-enabled surfacectl-hwp-profile.service 2>/dev/null || true)
if [[ $hwp_enabled == enabled && $hwp_result == success ]]; then
    ok "HWP helper enabled and last run successful"
else
    bad "HWP helper state: enabled=$hwp_enabled result=${hwp_result:-unknown}"
fi
for unit in surfacectl-maintenance.service surfacectl-aur-maintenance.service; do
    fragment=$(systemctl show "$unit" -p FragmentPath --value 2>/dev/null || true)
    [[ $fragment == /etc/systemd/system/$unit ]] && ok "$unit installed" || bad "$unit missing"
done
for unit in gazed.service surface-dtx-daemon.service waydroid-container.service; do
    state=$(systemctl is-active "$unit" 2>/dev/null || true)
    if [[ $state == active ]]; then ok "$unit active"; else warning "$unit is $state"; fi
done
if grep -q 'Camera/audio probing can wake the GPU briefly' /etc/surface-dtx/detach.sh 2>/dev/null; then
    ok "DTX detach handler waits for GPU runtime-PM settle"
else
    warning "DTX detach wait patch is not installed"
fi
if grep -q 'Notify the active local seat0 user' /etc/surface-dtx/detach.sh 2>/dev/null; then
    ok "DTX notifications target the active desktop session"
else
    warning "DTX notification target patch is not installed"
fi

section "Power"
power_status=$(timeout 20s surfacectl-power --status 2>/dev/null || true)
check_json "Power live status" "$power_status" \
    'import json,sys; d=json.loads(sys.argv[1]); assert "pid" in d and "decision" in d'
power_fragment=$(systemctl --user show surfacectl-power.service -p FragmentPath --value 2>/dev/null || true)
[[ $power_fragment == /usr/lib/systemd/user/surfacectl-power.service ]] && \
    ok "Power service is global" || bad "Power service fragment: ${power_fragment:-missing}"
check_path /etc/systemd/user/onedrive.service.d/80-surface-background-priority.conf
grep -q '^CPUWeight=25$' /etc/systemd/user/onedrive.service.d/80-surface-background-priority.conf 2>/dev/null && \
    ok "global OneDrive background priority installed" || bad "global OneDrive background priority is wrong or missing"
if systemctl --user cat onedrive.service >/dev/null 2>&1; then
    onedrive_weight=$(systemctl --user show onedrive.service -p CPUWeight --value 2>/dev/null || true)
    [[ $onedrive_weight == 25 ]] && ok "OneDrive uses the global CPU weight" || \
        warning "OneDrive CPU weight is ${onedrive_weight:-unavailable}"
else
    warning "OneDrive user service is not available in this session"
fi

section "Battery, HWP and sleep"
hwp=$(cat /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost 2>/dev/null || true)
profile=$(powerprofilesctl get 2>/dev/null || true)
[[ -n $profile ]] && ok "power profile: $profile" || warning "power profile unavailable"
[[ -n $hwp ]] && ok "HWP dynamic boost: $hwp" || warning "HWP interface unavailable"
sleep_match=$(PYTHONPATH=/usr/lib/surfacectl/power python3 -B -c 'from daemon import sleep_config_matches; print("yes" if sleep_config_matches(30) else "no")' 2>/dev/null || true)
[[ $sleep_match == yes ]] && ok "systemd sleep timer matches 30 minutes" || warning "systemd sleep timer does not match the saved 30-minute setting"

section "GPU and policy"
gpu=$(timeout 30s surface-gpu-control quick 2>/dev/null || true)
check_json "GPU helper status" "$gpu" \
    'import json,sys; d=json.loads(sys.argv[1]); assert d.get("helper") is True'
if timeout 20s surface-gpu-ensure-nodes >/dev/null 2>&1; then
    ok "NVIDIA device-node check succeeded"
else
    warning "NVIDIA device nodes are not currently ready (GPU may be detached/asleep)"
fi
if pkaction --action-id org.surfacectl.gpu.device-control >/dev/null 2>&1; then
    ok "global GPU policy action present"
else
    bad "global GPU policy action missing"
fi
if pkaction --action-id com.surface8076.gpu.device-control >/dev/null 2>&1; then
    bad "old GPU policy action still present"
else
    ok "old GPU policy action removed"
fi
[[ -x /usr/local/libexec/surface-gpu-device-block ]] && \
    ok "GPU BPF blocker present" || bad "GPU BPF blocker missing"
if strings -a /usr/local/libexec/surface-gpu-device-block 2>/dev/null | grep -q 'user-%u.slice' &&
   ! strings -a /usr/local/libexec/surface-gpu-device-block 2>/dev/null | grep -q 'user-1000.slice'; then
    ok "GPU BPF blocker is UID-driven, not tied to uid 1000"
else
    bad "GPU BPF blocker still contains a hardcoded account cgroup"
fi
grep -q '"$PKEXEC_UID"' /usr/lib/surfacectl/gpu/surface-gpu-device-control 2>/dev/null && \
    ok "GPU pkexec helper passes the caller UID" || bad "GPU pkexec helper does not pass the caller UID"
grep -q 'unblock %i' /etc/systemd/system/surface-gpu-block-cleanup@.service 2>/dev/null && \
    ok "GPU cleanup unit passes the user instance UID" || bad "GPU cleanup unit does not pass the user instance UID"

section "KSystemStats NVIDIA guard"
check_path /usr/lib/surfacectl/gpu/ksystemstats-no-nvidia/nvidia-smi
check_path /etc/systemd/user/plasma-ksystemstats.service.d/90-surface-no-nvidia.conf
grep -q 'PATH=/usr/lib/surfacectl/gpu/ksystemstats-no-nvidia:' \
    /etc/systemd/user/plasma-ksystemstats.service.d/90-surface-no-nvidia.conf 2>/dev/null && \
    ok "global KSystemStats drop-in is installed" || bad "global KSystemStats drop-in is wrong or missing"
if systemctl --user cat plasma-ksystemstats.service >/dev/null 2>&1; then
    ksys_env=$(systemctl --user show plasma-ksystemstats.service -p Environment --value 2>/dev/null || true)
    if grep -q 'PATH=/usr/lib/surfacectl/gpu/ksystemstats-no-nvidia:' <<<"$ksys_env"; then
        ok "KSystemStats uses the global NVIDIA guard"
    else
        bad "KSystemStats environment does not use the global NVIDIA guard"
    fi
    ksys_pid=$(systemctl --user show plasma-ksystemstats.service -p MainPID --value 2>/dev/null || true)
    if [[ $ksys_pid =~ ^[0-9]+$ && $ksys_pid -gt 0 ]] &&
       tr '\0' '\n' <"/proc/$ksys_pid/environ" 2>/dev/null | grep -q '^PATH=/usr/lib/surfacectl/gpu/ksystemstats-no-nvidia:'; then
        ok "running KSystemStats uses the global NVIDIA guard"
    else
        warning "running KSystemStats does not yet use the global NVIDIA guard"
    fi
else
    warning "KSystemStats user unit is not available in this session"
fi

section "Gaze polkit face feedback"
check_path /usr/local/libexec/surfacectl-polkit-kde-agent-6.8.4
check_path /etc/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf
grep -q 'surfacectl-polkit-kde-agent-6.8.4' \
    /etc/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf 2>/dev/null && \
    ok "global Gaze polkit drop-in is installed" || bad "global Gaze polkit drop-in is wrong or missing"
if systemctl --user cat plasma-polkit-agent.service >/dev/null 2>&1; then
    polkit_exec=$(systemctl --user show plasma-polkit-agent.service -p ExecStart --value 2>/dev/null || true)
    if grep -q 'surfacectl-polkit-kde-agent-6.8.4' <<<"$polkit_exec"; then
        ok "polkit agent uses the Gaze face-feedback wrapper"
    else
        bad "polkit agent does not use the Gaze face-feedback wrapper"
    fi
    if [[ $(pacman -Q polkit-kde-agent 2>/dev/null || true) == 'polkit-kde-agent 6.8.4-1' ]]; then
        if pgrep -af surfacectl-polkit-kde-agent-6.8.4 >/dev/null 2>&1; then
            ok "running polkit agent is the Gaze face-feedback build"
        else
            warning "Gaze polkit agent is not running yet (restart or logout may be required)"
        fi
    else
        warning "polkit-kde-agent version changed; vendor fallback is active"
    fi
else
    warning "polkit agent user unit is not available in this session"
fi

section "Global path hygiene"
fixed_paths=$(grep -RIlE '/home/[A-Za-z0-9._-]+|/run/user/1000|user-1000\.slice' \
    /usr/lib/surfacectl /usr/local/libexec /usr/bin/surface-* \
    /usr/lib/systemd/user/surface* /etc/systemd/user/surface* /etc/surface-dtx \
    /etc/systemd/user/plasma-ksystemstats.service.d \
    /etc/systemd/user/plasma-polkit-agent.service.d \
    /etc/systemd/user/plasma-kwin_wayland.service.d \
    /etc/systemd/user/wireplumber.service.d \
    2>/dev/null || true)
if [[ -z $fixed_paths ]]; then
    ok "no fixed account paths in shared SurfaceCTL files"
else
    bad "fixed account paths in shared files: $(tr '\n' ' ' <<<"$fixed_paths")"
fi

wp_env=$(systemctl --user show wireplumber.service -p Environment --value 2>/dev/null || true)
if grep -q 'DRI_PRIME=pci-0000_00_02_0' <<<"$wp_env" &&
   grep -q '__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json' <<<"$wp_env" &&
   grep -q 'LD_LIBRARY_PATH=/usr/lib/surfacectl/qr-scanner/libcamera' <<<"$wp_env"; then
    ok "WirePlumber has the global camera environment"
else
    bad "WirePlumber environment missing DRI_PRIME/EGL/libcamera: ${wp_env:-unavailable}"
fi
wp_pid=$(pgrep -u "$(id -u)" -n wireplumber 2>/dev/null || true)
if [[ -n $wp_pid ]]; then
    if ls -l "/proc/$wp_pid/fd" 2>/dev/null | grep -qE 'nvidia|renderD129'; then
        bad "WirePlumber currently holds an NVIDIA handle (PID $wp_pid)"
    else
        ok "WirePlumber has no NVIDIA handle"
    fi
else
    warning "WirePlumber process not found"
fi

section "Utilities"
quick=$(timeout 20s surface-quick-controls status 2>/dev/null || true)
check_json "Quick Controls status" "$quick" \
    'import json,sys; d=json.loads(sys.argv[1]); assert "rotationLocked" in d and "keepAwake" in d'
qr_out=$(timeout 60s surface-qr-scanner --self-test 2>&1 || true)
if grep -q 'tests passed' <<<"$qr_out"; then
    ok "QR Scanner self-test"
else
    bad "QR Scanner self-test failed: ${qr_out: -200}"
fi
[[ -d /usr/lib/surfacectl/qr-scanner/libcamera ]] && \
    ok "patched libcamera directory present" || warning "patched libcamera directory missing"

section "JW Library and Waydroid"
check_user_unit_available jw-library-launcher.service
check_user_unit_available jw-library-stop.service
check_user_unit_available jw-library-immersive.service
[[ -f /usr/share/kwin/scripts/jw-library-lifecycle/metadata.json ]] && \
    ok "JW KWin script installed" || bad "JW KWin script missing"

section "Gaze"
check_user_unit_available surfacectl-gaze-cue.service
gazed_state=$(systemctl is-active gazed.service 2>/dev/null || true)
[[ $gazed_state == active ]] && ok "external Gaze daemon active" || warning "external Gaze daemon is $gazed_state"

section "Display, tablet and lid"
check_user_unit surfacectl-display-recovery.service
check_user_unit surfacectl-tablet.service
check_user_unit surfacectl-lid-display.service
if /usr/lib/surfacectl/display-recovery/recovery --self-test >/dev/null 2>&1; then
    ok "display-recovery self-test"
else
    bad "display-recovery self-test failed"
fi
tablet_state=$(systemctl --user show surfacectl-tablet.service -p Result --value 2>/dev/null || true)
[[ $tablet_state == success ]] && ok "tablet service last result success" || warning "tablet service result: ${tablet_state:-unknown}"
lid_state=$(systemctl --user show surfacectl-lid-display.service -p Result --value 2>/dev/null || true)
[[ $lid_state == success ]] && ok "lid service last result success" || warning "lid service result: ${lid_state:-unknown}"

section "RTC"
check_path /usr/lib/surfacectl/rtc-sync/surface-rtc-sync.py
for old in /etc/systemd/system/surface-rtc-sync.service /etc/systemd/system/surface-rtc-sync.path /usr/local/libexec/surface-rtc-sync.py; do
    [[ -e $old ]] && bad "old RTC path still present: $old" || true
done
ok "old RTC paths checked"

section "KWin scripts, widget and TouchSwipe"
if have kpackagetool6; then
    kpackagetool6 --type KWin/Script --list --global 2>/dev/null | \
        grep -q '^surface8076-desktop-shortcuts$' && ok "global desktop-shortcuts script" || bad "global desktop-shortcuts script missing"
    kpackagetool6 --type KWin/Script --list --global 2>/dev/null | \
        grep -q '^surface8076-quickaccess$' && ok "global quickaccess script" || bad "global quickaccess script missing"
    kpackagetool6 --type Plasma/Applet --list --global 2>/dev/null | \
        grep -q '^com.surface8076.gpucontrol$' && ok "global GPU widget" || bad "global GPU widget missing"
else
    warning "kpackagetool6 unavailable"
fi
for old in \
    "$HOME/.local/share/kwin/scripts/surface8076-desktop-shortcuts" \
    "$HOME/.local/share/kwin/scripts/surface8076-quickaccess" \
    "$HOME/.local/share/kwin/scripts/jw-library-lifecycle" \
    "$HOME/.local/share/plasma/plasmoids/com.surface8076.gpucontrol"; do
    [[ -e $old ]] && bad "old per-user copy still present: $old" || true
done

section "Global KWin GPU environment"
check_path /usr/bin/surface-kwin-gpu-env
check_path /usr/lib/systemd/user/surface-kwin-gpu-env.service
for dropin in 90-surface-intel-only.conf 91-surface-mesa-egl.conf 92-surface-intel-render.conf; do
    check_path "/etc/systemd/user/plasma-kwin_wayland.service.d/$dropin"
done
kwin_want=/etc/systemd/user/plasma-kwin_wayland.service.wants/surface-kwin-gpu-env.service
if [[ -L $kwin_want && $(readlink -- "$kwin_want") == ../../../../usr/lib/systemd/user/surface-kwin-gpu-env.service ]]; then
    ok "global KWin GPU helper enabled"
else
    bad "global KWin GPU helper not enabled"
fi
kwin_runtime=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
intel_card=$(readlink -f /dev/dri/by-path/pci-0000:00:02.0-card 2>/dev/null || true)
intel_render=$(readlink -f /dev/dri/by-path/pci-0000:00:02.0-render 2>/dev/null || true)
if [[ -n $intel_card && -n $intel_render &&
      $(readlink -f "$kwin_runtime/surface-gpu/intel-card" 2>/dev/null) == "$intel_card" &&
      $(readlink -f "$kwin_runtime/surface-gpu/intel-render" 2>/dev/null) == "$intel_render" ]]; then
    ok "global KWin helper prepared Intel DRM links"
else
    bad "global KWin helper did not prepare the expected Intel DRM links"
fi
if systemctl --user cat plasma-kwin_wayland.service >/dev/null 2>&1; then
    kwin_env=$(systemctl --user show plasma-kwin_wayland.service -p Environment --value 2>/dev/null || true)
    if grep -q 'KWIN_DRM_DEVICES=/run/user/.*/surface-gpu/intel-card' <<<"$kwin_env" &&
       grep -q 'KWIN_RENDER_NODES=/run/user/.*/surface-gpu/intel-render' <<<"$kwin_env"; then
        ok "KWin uses global Intel-only DRM paths"
    else
        bad "KWin environment is not global Intel-only: ${kwin_env:-unavailable}"
    fi
    kwin_pid=$(pgrep -x kwin_wayland -n 2>/dev/null || true)
    if [[ -n $kwin_pid && -c /dev/nvidia0 ]]; then
        if fuser /dev/nvidia0 2>/dev/null | tr ' ' '\n' | grep -qx "$kwin_pid"; then
            bad "running KWin still holds /dev/nvidia0"
        else
            ok "running KWin has no NVIDIA handle"
        fi
    else
        warning "running KWin or /dev/nvidia0 not available"
    fi
else
    warning "KWin user service not available"
fi

section "KBoard"
check_path /usr/bin/kboard-intel
check_path /opt/surface-sddm-kboard/bin/kboard
check_path /opt/surface-sddm-kboard/bin/kboard-settings
grep -q '^Exec=/usr/bin/kboard-intel$' /usr/share/applications/org.devl0rd.kboard.desktop 2>/dev/null && \
    ok "global KBoard launcher entry" || bad "global KBoard launcher entry is wrong"

section "Steam GPU launcher"
if timeout 20s surface-steam-game-shell /bin/true >/dev/null 2>&1; then
    ok "Steam launcher smoke test"
else
    warning "Steam launcher exited non-zero (check GPU reserve/attachment)"
fi

section "Old installation residue"
for old in \
    "$HOME/.config/systemd/user/surfacectl-power.service" \
    "$HOME/.config/systemd/user/surfacectl-extra-maintenance.service" \
    "$HOME/.config/systemd/user/surfacectl-tablet.service" \
    "$HOME/.config/systemd/user/surfacectl-display-recovery.service" \
    "$HOME/.config/systemd/user/surfacectl-lid-display.service" \
    "$HOME/.config/systemd/user/surfacectl-gaze-cue.service" \
    "$HOME/.config/systemd/user/plasma-kwin_wayland.service.d/90-intel-only.conf" \
    "$HOME/.config/systemd/user/plasma-kwin_wayland.service.d/91-mesa-egl.conf" \
    "$HOME/.config/systemd/user/plasma-kwin_wayland.service.d/92-intel-render.conf" \
    "$HOME/.config/systemd/user/surface-dtx-userd.service.d/notifications.conf" \
    "$HOME/.config/systemd/user/plasma-ksystemstats.service.d/90-surface-no-nvidia.conf" \
    "$HOME/.config/systemd/user/plasma-polkit-agent.service.d/60-surfacectl-face-feedback.conf" \
    "$HOME/.config/systemd/user/onedrive.service.d/80-surface-background-priority.conf" \
    "$HOME/.local/bin/surface-dtx-userd-transient" \
    "$HOME/.local/libexec/ksystemstats-no-nvidia" \
    "$HOME/.local/libexec/surface-touch-rightclick" \
    "$HOME/.local/share/surface-gpu" \
    "$HOME/.local/share/surface-gpu-repair" \
    "$HOME/.local/share/surface-steam-gpu" \
    "$HOME/.local/bin/surface-qr-scanner" \
    "$HOME/.local/bin/surface-quick-controls" \
    "$HOME/.local/bin/surface-gpu-control" \
    "$HOME/.local/bin/surface-gpu-ensure-nodes" \
    "$HOME/.local/bin/surface-steam-game-shell" \
    "$HOME/.local/bin/kboard-intel" \
    "$HOME/.local/share/surfacectl/display-recovery"; do
    [[ -e $old ]] && bad "old per-user path still present: $old" || true
done
for old in "$HOME"/.local/share/surface-*-source "$HOME"/.local/share/surface-*-backup-*; do
    [[ -e $old ]] && bad "old local SurfaceCTL source/backup still present: $old" || true
done
for old in "$HOME"/.local/lib/libKBoard* "$HOME"/.local/state/kboard-* \
           "$HOME/src/KBoard" "$HOME/.local/src/gaze-setup" \
           "$HOME/.local/src/surface-dtx-daemon"; do
    [[ -e $old || -L $old ]] && bad "old local build/install artifact still present: $old" || true
done
ok "old per-user paths checked"

section "Intentionally out of scope"
echo "Per-user preferences, KDE auto-suspend choices, KWin script/widget enablement,"
echo "KBoard input-method selection, Steam launch options, Waydroid app data and"
echo "Gaze enrollment are not part of this global-installation check."

section "Result"
printf 'PASS=%d WARN=%d FAIL=%d\n' "$pass" "$warn" "$fail"
if (( fail > 0 )); then
    echo "The global installation has failures that need correction."
    exit 1
fi
if (( warn > 0 )); then
    echo "Global installation is healthy. Warnings are per-user desktop setup items for this account."
    exit 0
fi
echo "All checks passed."
