// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "sis/graph/vector.hpp"
#include <cstdint>
#include <optional>
namespace sis::graph {
// Exact pixel damage in a single bounding rectangle. No transport dependency.
struct Damage {
    Rect bounds{};
    std::uint64_t changed{};
    bool full{};
    bool operator==(const Damage&) const = default;
};
[[nodiscard]] Damage frame_damage(const Image* previous, const Image& next);
class FrameHistory {
    std::optional<Image> latest_;
public:
    // Retain the latest complete CPU image; callers own transport buffer lifetime.
    [[nodiscard]] Damage submit(Image next);
    [[nodiscard]] const Image* latest() const noexcept {return latest_ ? &*latest_ : nullptr;}
};
}
