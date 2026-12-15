// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "sis/graph/core.hpp"
#include <cstdint>
#include <iosfwd>
#include <string_view>
#include <vector>

namespace sis::graph {
struct Color { std::uint8_t r{},g{},b{},a{255}; bool operator==(const Color&) const = default; };
struct Vertex { double x{},y{}; };
enum class Verb { move, line, cubic, close };
struct Segment { Verb verb; Vertex a{}, b{}, c{}; };
struct Path { Color color; std::vector<Segment> segments; };
struct Scene { int width{}, height{}; std::vector<Path> paths; };
inline constexpr int cell_width=12, cell_height=22, max_dimension=4096;
// Scene is a bounded, passive display list. No I/O or authority in its commands.
void validate(const Scene&);
void rectangle(Scene&, double x, double y, double w, double h, Color);
void circle(Scene&, double x, double y, double radius, Color);
void label(Scene&, double x, double y, double scale, std::string_view, Color);
void label_fit(Scene&, double x, double y, double scale, std::string_view, Color, double width);
[[nodiscard]] Size cells(int width, int height) noexcept;
[[nodiscard]] Point pointer_cell(int x,int y) noexcept;
[[nodiscard]] Scene workspace(const State&, int width, int height, std::string_view status={});
struct Image { int width{},height{}; std::vector<Color> pixels; };
[[nodiscard]] Image rasterize(const Scene&, unsigned samples=4);
void write_ppm(std::ostream&, const Image&);
void write_json(std::ostream&, const Scene&);
void write_svg(std::ostream&, const Scene&);
} // namespace sis::graph
