"""User-level discharge arbitration limits, separate from hardware protection."""
HARD_MINIMUM = 6  # Release at 5% or below, independent of user preferences.
DEFAULT_MINIMUM = 15
DEFAULT_HYSTERESIS = 5
DEFAULT_TABLET_RESERVE = 10

def limits(settings=None, active=False):
    """Return tablet/base minimum charge for entering or maintaining arbitration.
    Zero removes the corresponding user-selected floor, not the emergency floor.
    Hysteresis applies to the effective floor and saturates at 100%.
    """
    s=settings or {}
    minimum=max(HARD_MINIMUM,s.get("battery_balance_min_percent",DEFAULT_MINIMUM))
    tablet=max(minimum,s.get("battery_tablet_reserve_percent",DEFAULT_TABLET_RESERVE))
    extra=0 if active else s.get("battery_balance_hysteresis_percent",DEFAULT_HYSTERESIS)
    return min(100,tablet+extra),min(100,minimum+extra)

def range_note(settings=None):
    entry=limits(settings)
    hold=limits(settings,active=True)
    s=settings or {}
    note=(f"Start at tablet {entry[0]}%, keyboard {entry[1]}%. "
          f"Release below tablet {hold[0]}% or keyboard {hold[1]}%. "
          "Charging or detachment always releases control.")
    if s.get("battery_balance_min_percent",DEFAULT_MINIMUM)==0:
        note+=" No user cutoff. Battery protection and tablet reserve still apply."
    return note
