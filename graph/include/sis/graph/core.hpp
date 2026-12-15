// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>
#include <variant>

namespace sis::graph {
// Coordinates are logical cells; a presentation adapter maps its own units.
struct Point { int x{}, y{}; bool operator==(const Point&) const = default; };
struct Size { int w{80}, h{24}; bool operator==(const Size&) const = default; };
struct Rect {
    int x{}, y{}, w{}, h{};
    [[nodiscard]] bool contains(Point p) const noexcept;
    bool operator==(const Rect&) const = default;
};
enum class Focus : std::uint8_t { resources, research, terminal };
enum class Overlay : std::uint8_t { none, menu, confirm };
enum class Operation : std::uint8_t { inspect_system, inspect_display, return_console, restart_workspace, reboot_system, power_off };
enum class Target : std::uint8_t { none, toggle_menu, resources, research, terminal,
    menu_0, menu_1, menu_2, menu_3, menu_4, menu_5, confirm_yes, confirm_no };
struct State {
    Size size{};
    Focus focus{Focus::research};
    Overlay overlay{Overlay::none};
    std::size_t menu_index{};
    std::optional<Operation> pending{};
    std::optional<Target> pressed{};
    bool operator==(const State&) const = default;
};
struct Layout {
    Rect menu_button, resources, research, terminal, overlay;
    std::array<Rect,6> menu_items{};
    Rect yes, no;
};
enum class Key : std::uint8_t { menu, escape, next, previous, activate, yes, no };
struct KeyEvent { Key key; };
struct PointerDown { Point p; };
struct PointerUp { Point p; };
struct Resize { Size size; };
struct FocusLost {};
using Event = std::variant<KeyEvent, PointerDown, PointerUp, Resize, FocusLost>;
// An effect is a request for an external policy evaluator, NEVER authorization.
struct Request { Operation operation; bool operator==(const Request&) const = default; };
struct Transition {
    State state;
    std::optional<Request> request;
    bool operator==(const Transition&) const = default;
};
[[nodiscard]] State initial(Size size = {}) noexcept;
[[nodiscard]] Layout layout(const State& s) noexcept;
[[nodiscard]] Target hit(const State& s, Point p) noexcept;
[[nodiscard]] bool invariant(const State& s) noexcept;
[[nodiscard]] Transition reduce(const State& s, const Event& event) noexcept;
[[nodiscard]] std::string_view name(Operation op) noexcept;
[[nodiscard]] std::string_view operation_label(Operation op) noexcept;
[[nodiscard]] std::string_view name(Focus focus) noexcept;
[[nodiscard]] std::string_view name(Overlay overlay) noexcept;
inline constexpr std::array<Operation,6> operations{Operation::inspect_system,
    Operation::inspect_display, Operation::return_console, Operation::restart_workspace, Operation::reboot_system, Operation::power_off};
} // namespace sis::graph
