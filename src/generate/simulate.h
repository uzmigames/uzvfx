#pragma once

// Pictures of smoke and fire that were simulated on a grid (shaders/generate/fluid.hlsl), as a sheet of frames. It needs a
// GPU: the same source gives the same shapes on another card, but not the same bytes.

#include "core/json.h"
#include "gpu/shaders.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace uzvfx::generate {

/// Values of 8 bits, rows without padding. What moves or points somewhere is 128 when it does not, and 1 and 255 are the
/// farthest to the left or up, and to the right or down.
struct Sheet {
    uint32_t width = 0, height = 0, columns = 0, rows = 0;
    bool loop = false;
    /// r heat, g how much it covers, b and a the way to the next frame: 255 is `kFarthest` of the frame.
    std::vector<std::byte> body;
    /// r and g where it is lit from, b how much light gets there.
    std::vector<std::byte> light;
};
inline constexpr float kFarthest = 0.125f;

/// If `source` (schemas/texture.schema.json) is one of these. It must have passed `Check`.
bool IsSimulation(const json::Value& source);
Sheet Simulate(gpu::Device& device, gpu::Shaders& shaders, const json::Value& source);

}  // namespace uzvfx::generate
