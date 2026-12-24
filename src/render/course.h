#pragma once

// What the review and the window need of an effect before they draw it: its textures and meshes in memory, and what
// happens when. No GPU.

#include "core/json.h"
#include "render/assets.h"
#include "render/snapshot.h"

#include <cstdint>
#include <string>
#include <vector>

namespace uzvfx::render {

struct Assets {
    std::vector<Picture> pictures;
    std::vector<Triangles> meshes;
    std::vector<float> reach;  ///< Of each mesh.
};

/// Throws `PackageError` when a file cannot be read, or when all of them take too much memory.
Assets LoadAssets(const Effect& effect, const package::Files& files);

/// What happens when, in steps of the simulation, and what one run through it shows.
struct Course {
    int64_t cycles = 1;
    int64_t first = 0, last = 0;  ///< The part to show.
    Box box;
    Box body;                     ///< Where most of what it paints is: without the last spark and the thin end of the smoke.
    size_t most = 0, lost = 0;
    double tail = 0;              ///< Seconds from the end of the last phase to that of the last particle.
    json::Object events;          ///< The step at which each happens.
    std::vector<uint32_t> alive;  ///< Particles after each step, from the first one of all.
    std::string problem;          ///< Why it cannot be drawn.
};

/// `particles` is the estimate of the validation.
Course RunThrough(const Effect& effect, int64_t particles, const std::vector<float>& reach);

}  // namespace uzvfx::render
