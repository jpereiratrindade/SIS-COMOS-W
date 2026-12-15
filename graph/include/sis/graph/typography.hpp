// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "sis/graph/vector.hpp"
namespace sis::graph {
// A single shaped horizontal run. Coordinates are logical pixels; outlines are
// inserted as ordinary passive Display List paths. Never loads font references
// from a scene. Returns the advance of the emitted complete clusters.
[[nodiscard]] double outline_label(Scene&, double x, double y, double em,
                                   std::string_view utf8, Color, double width);
[[nodiscard]] bool outline_typography_enabled() noexcept;
}
