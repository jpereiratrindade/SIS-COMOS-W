// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "sis/graph/core.hpp"
namespace sis::graph {
// Only exit statuses, not a privileged API. The existing COMOS root supervisor
// is responsible for checking policy, cleaning the seat and stopping init.
// No host reboot/poweroff command is ever executed by this library.
[[nodiscard]] constexpr std::optional<int> seat_exit_code(Operation op, bool native_seat) noexcept {
    if(!native_seat) return {};
    switch(op) {
        case Operation::restart_workspace: return 40;
        case Operation::return_console: return 41;
        case Operation::reboot_system: return 42;
        case Operation::power_off: return 43;
        default: return {};
    }
}
}
