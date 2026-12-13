"""Human-readable descriptions of battery policy."""
from battery_limits import limits, range_note
MODES = {
    "default": (
        "Default", "Keyboard first",
        "Microsoft's original behaviour. Normally uses the keyboard battery first to save tablet charge; the firmware may use both as needed.",
        "Best for: preserving tablet charge before detaching, or keeping Microsoft’s original behaviour."
    ),
    "balanced": (
        "Balanced", "Share discharge",
        "Allows the firmware to draw from both batteries and bring their charge percentages closer together. It may use the more charged battery first; this is not a fixed 50/50 power split.",
        "Best for: staying attached to the keyboard and spreading battery use."
    ),
    "automatic": (
        "Automatic", "Adapt to usage",
        "Uses balancing when NVIDIA is awake or tablet charge is not significantly lower than keyboard charge. Otherwise it preserves tablet charge. SurfaceCTL switches between the two native firmware preferences for you.",
        "Best for: alternating between laptop use, gaming and tablet use."
    ),

}
RANGE_NOTE = range_note()
SCOPE_NOTE = ("These modes control battery discharge, not charging order or CPU power profiles. "
              "The firmware still manages actual power delivery and its own protections. "
              "NVIDIA reserve protection remains separate.")

def explain_status(mode, state, ac, batteries, installed=True, service_live=True, base_state=None, settings=None):
    """Describe the saved choice separately from the last confirmed firmware state."""
    if mode == "detach":
        mode = "default"
    title = MODES.get(mode, MODES["default"])[0]
    if not installed:
        return title, "Battery control unavailable: administrator setup required."
    if not service_live:
        return title, "Background service not reporting. Current control state cannot be confirmed."
    if base_state == "detached":
        return title, "Paused: keyboard detached. Tablet battery in use; resumes when reattached."
    if state.get("sleeping"):
        return title, "Paused for sleep." if state.get("verified") else "Sleep transition: firmware state not confirmed."
    if mode == "default" and not state.get("managed"):
        if state and state.get("verified") is False:
            return title, "Controller status not verified: " + str(state.get("message","waiting for confirmation"))
        return title, "Original firmware behaviour; no SurfaceCTL override."
    if state.get("verified") is not True:
        return title, "Waiting for confirmed firmware state." if not state else "Firmware state not verified: " + str(state.get("message","waiting for confirmation"))
    if state.get("managed"):
        if mode == "default":
            return title, "Returning to Microsoft default; override release pending."
        pref=state.get("preference")
        if pref==1:
            return title, "Active: firmware balancing enabled."
        if pref==2:
            return title, "Active: tablet preservation enabled."
        return title, "Firmware preference unknown."
    if mode in ("balanced","automatic"):
        if ac is True:
            return title, "Paused: charger connected. Firmware default in use."
        caps={b.get("id"):b.get("capacity") for b in batteries or []}
        if any(type(caps.get(k)) is not int or not 0<=caps[k]<=100 for k in ("BAT1","BAT2")):
            return title, "Paused: both battery readings required."
        t,b=limits(settings)
        if caps["BAT1"]<t or caps["BAT2"]<b:
            return title, f"Paused: tablet must reach {t}% and keyboard {b}% to start balancing."
        return title, "Firmware default for now; waiting for eligible laptop conditions."
    return title, "Original firmware behaviour."
