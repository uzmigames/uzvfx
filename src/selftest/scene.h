#pragma once

// The scene of spikes/render-core: GPU particles with indirect draw, a mesh emitter, soft fade against
// the scene depth, premultiplied alpha in HDR, bloom and tone mapping.

#include "gpu/device.h"
#include "gpu/shaders.h"

#include <array>
#include <cstdint>
#include <vector>

namespace uzvfx::selftest {

inline constexpr uint32_t kSceneSize = 640;
/// Simulation step (1/60 s) at which each frame is drawn.
inline constexpr std::array<uint32_t, 6> kSceneSteps = {12, 30, 54, 90, 126, 162};

/// The frames, RGBA of 8 bits per channel.
std::vector<std::vector<std::byte>> DrawScene(gpu::Device& device, gpu::Shaders& shaders);

}  // namespace uzvfx::selftest
