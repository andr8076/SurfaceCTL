#pragma once
#include <optional>
// No actions while lid state is unknown or the machine is sleeping.
// Restore only a panel we have requested to blank, never external outputs.
struct LidPolicy {
    enum class Action { None, Off, On };
    std::optional<bool> closed;
    bool sleeping = false;
    bool ownsBlank = false;
    Action decide(bool supported, bool on) {
        if (!supported || sleeping || !closed.has_value()) return Action::None;
        if (*closed) {
            if (on) { ownsBlank = true; return Action::Off; }
            return Action::None;
        }
        if (ownsBlank) {
            ownsBlank = false;
            // Even an unacknowledged OFF request may still be in flight.
            return Action::On;
        }
        return Action::None;
    }
};
