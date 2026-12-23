#pragma once

// Textures from their source (schemas/texture.schema.json): noise that repeats, masks, ramps and flow maps. On the
// CPU, so the same source gives the same bytes on any machine.

#include "core/json.h"
#include "package/schema.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace uzvfx::generate {

struct Texture {
    uint32_t width = 0, height = 0, channels = 0;
    std::vector<std::byte> pixels;
    bool srgb = false;    ///< Holds colours, so its `color_space` is srgb.
    bool tiling = false;  ///< Every channel repeats without a seam.
};

/// Empty when the source can be made.
std::vector<package::Problem> Check(const json::Value& source);

/// `source` must have passed `Check`.
Texture Make(const json::Value& source);

}  // namespace uzvfx::generate
