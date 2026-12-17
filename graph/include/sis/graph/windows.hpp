// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "sis/graph/vector.hpp"
#include <optional>
#include <vector>
namespace sis::graph {
using WindowId=std::uint32_t;
enum class WindowKind { resources, research, console };
enum class GrabKind { move, resize, close, maximize };
struct SurfaceWindow {
    WindowId id{}; WindowKind kind{}; Rect frame{}; std::optional<Rect> restore;
    bool operator==(const SurfaceWindow&) const = default;
};
struct Grab {
    WindowId id{}; GrabKind kind{}; Point origin{}; Rect original{};
    bool operator==(const Grab&) const = default;
};
// Pixel-coordinate, in-process surfaces. No external client or OS authority.
struct Desktop {
    Size extent{}; std::vector<SurfaceWindow> stack; std::optional<Grab> grab;
    WindowId next_id{1};
    bool operator==(const Desktop&) const = default;
};
inline constexpr int desktop_bar=44, window_title=24;
inline constexpr std::size_t max_windows=12;
[[nodiscard]] Desktop desktop_initial(Size);
[[nodiscard]] bool desktop_invariant(const Desktop&) noexcept;
[[nodiscard]] std::optional<WindowId> window_open(Desktop&, WindowKind);
void window_close(Desktop&, WindowId);
void window_cycle(Desktop&);
void desktop_resize(Desktop&,Size);
void desktop_down(Desktop&,Point);
void desktop_motion(Desktop&,Point);
void desktop_up(Desktop&,Point);
void desktop_cancel(Desktop&);
[[nodiscard]] Scene desktop_scene(const Desktop&,const State&,std::string_view status={},std::string_view console={});
}
