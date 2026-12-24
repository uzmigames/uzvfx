#pragma once

// Moments of a simulation in the form the GPU reads: sorted particles, the inputs of the materials for each one,
// ribbons and lights. No GPU here, so tests can look at it.

#include "render/simulation.h"

#include <cstdint>
#include <vector>

namespace uzvfx::render {

/// A camera, in the axes of the format. `tanX` and `tanY` are half of the picture at distance 1.
struct Camera {
    Vec3 eye, right, up, forward;
    float tanX = 1, tanY = 1;
};

/// Looks down 45 degrees towards -Y, so that +X, the front of an effect, points to the right of the picture.
/// From as near as the box allows.
Camera CloseCamera(Vec3 boundsMin, Vec3 boundsMax, float aspect);
/// The same direction from the distance of the game, at the root of the effect.
Camera GameCamera(float aspect);

/// Where the figure of the review scene stands: beside the effect.
Vec3 FigurePlace(Vec3 boundsMin);

/// `Particle` of shaders/review/common.hlsl.
struct GpuParticle {
    Vec3 position;
    float age = 0;
    Vec3 velocity;
    float seconds = 0;
    float width = 0, height = 0, rotation = 0, random = 0;
    Vec3 color;
    float opacity = 0;
    Vec3 axisX;
    float scale = 0;
    Vec3 axisY;
    float startFrame = 0;
    Vec3 axisZ;
    float unused = 0;
};

/// `Segment` of shaders/review/draw.hlsl: a piece of a ribbon between two of its particles.
struct GpuSegment {
    Vec3 from;
    float widthFrom = 0;
    Vec3 to;
    float widthTo = 0;
    Vec3 tangentFrom;
    float uFrom = 0;
    Vec3 tangentTo;
    float uTo = 0;
    uint32_t first = 0, second = 0;
    float shareFrom = 0, shareTo = 0;
    float alongFrom = 0, alongTo = 0;
    float unused[2] = {};
};

inline constexpr uint32_t kNotOnSmoke = 0x100;
struct GpuLight {
    Vec3 position;
    float radius = 0;
    Vec3 color;
    uint32_t emitter = 0;  ///< And `kNotOnSmoke`.
};

/// One renderer of one emitter at one moment.
struct Draw {
    size_t emitter = 0, renderer = 0;
    uint32_t firstParticle = 0, firstInput = 0, firstSegment = 0;
    uint32_t instances = 0;  ///< Particles, or segments of a ribbon.
};

struct Box {
    Vec3 min{1e30f, 1e30f, 1e30f}, max{-1e30f, -1e30f, -1e30f};
    bool IsEmpty() const { return min.x > max.x; }
    void Add(Vec3 center, Vec3 reach);
    void Add(const Box& other);
};

struct Snapshot {
    double time = 0;
    size_t alive = 0;
    Box box;
    std::vector<Draw> draws;
    uint32_t firstLight = 0, lights = 0;
};

/// The space that the particles take. `reach` has the size of each mesh.
Box Extent(const Effect& effect, const Simulation& simulation, const std::vector<float>& reach);

/// A particle as a ball, and how much of the picture it may paint.
struct Ball {
    Vec3 center;
    float reach = 0, weight = 0;
};
/// Those of all particles that are drawn.
void AddBalls(const Effect& effect, const Simulation& simulation, const std::vector<float>& reach, std::vector<Ball>& balls);

/// Numbers that a particle carries for a material: one entry per input that is not a texture.
uint32_t InputsPerParticle(const Material& material);

class Recorder {
public:
    Recorder(const Effect& effect, std::vector<float> reach, Vec3 forward) : m_effect(effect), m_reach(std::move(reach)), m_forward(forward) {}
    /// The simulation may be of another copy of the effect, with other random numbers.
    /// Throws `PackageError` when all moments together take too much memory.
    void Take(const Simulation& simulation);

    std::vector<Snapshot> snapshots;
    std::vector<GpuParticle> particles;
    std::vector<Numbers> inputs;
    std::vector<GpuSegment> segments;
    std::vector<GpuLight> lights;

private:
    void AddRibbon(const Emitter& emitter, const Renderer& renderer, const std::vector<const Particle*>& order, Draw& draw);

    const Effect& m_effect;
    std::vector<float> m_reach;
    Vec3 m_forward;
    size_t m_bytes = 0;
};

}  // namespace uzvfx::render
