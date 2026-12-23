#pragma once

// Draws the moments of a `Recorder` in the review scene and measures them. A material becomes one shader, made of
// the layers in the package; its numbers travel beside it, so a changed curve compiles nothing.

#include "gpu/commands.h"
#include "gpu/shaders.h"
#include "render/assets.h"
#include "render/snapshot.h"

#include <functional>
#include <map>
#include <memory>

namespace uzvfx::render {

/// One picture inside a larger one.
struct Shot {
    size_t snapshot = 0;
    Camera camera;
    gpu::Area area;
    uint32_t emitters = ~0u;       ///< One bit per emitter to draw.
    size_t material = SIZE_MAX;    ///< If given, only what uses this material is drawn, without lights.
    uint32_t layers = ~0u;         ///< One bit per layer of that material to apply.
};

struct Measurement {
    double coverage = 0;     ///< Share of the picture that the effect changes.
    double light = 0;        ///< Luminance added, mean over what it covers; negative when it darkens.
    double peak = 0;         ///< Highest luminance in what it covers.
    double overdraw = 0;     ///< Times that a pixel is painted, mean over those painted at all, seen or not.
    double mostOverdraw = 0;
};

struct Drawing {
    uint32_t width = 0, height = 0;
    std::vector<std::byte> rgba;
    std::vector<Measurement> measurements;  ///< One per shot.
};

/// Lit, seen through and without a surface of its own: light goes around and through it (common.hlsl).
bool IsSmoke(const Material& material, Renderer::Kind kind);
/// The HLSL of a material on a kind of renderer, whole.
std::string MaterialSource(const Effect& effect, const Material& material, const package::Files& files, Renderer::Kind kind);

class SceneRenderer {
public:
    /// All of these must live as long as the renderer.
    SceneRenderer(gpu::Device& device, gpu::Shaders& shaders, const Effect& effect, const package::Files& files, const std::vector<Picture>& pictures,
                  const std::vector<Triangles>& meshes, const Recorder& recorder);
    ~SceneRenderer();

    /// `light`, if given, gets each shot as it is before the bloom and the tone mapping: RGBA of 16-bit floats, and
    /// `kDetail` pixels for each one on both sides.
    Drawing Draw(uint32_t width, uint32_t height, std::span<const Shot> shots, const std::function<void(size_t shot, const std::vector<std::byte>& light)>& light = {});
    static constexpr uint32_t kDetail = 2;

private:
    struct Targets;
    struct Pipelines {
        uz::RHIPipelineHandle draw, count;
        uint32_t bindings = 0;
    };
    struct Constants;
    struct PostConstants;

    Targets& TargetsOf(uint32_t width, uint32_t height);
    void DrawEffect(gpu::Commands& commands, const Shot& shot, Constants constants, bool distortion, bool solid, bool count);

    gpu::Device& m_device;
    const Effect& m_effect;
    const Recorder& m_recorder;
    std::vector<std::vector<Pipelines>> m_pipelines;  ///< Per emitter and renderer.
    gpu::Buffer *m_particles = nullptr, *m_inputs = nullptr, *m_segments = nullptr, *m_lights = nullptr;
    std::vector<gpu::Buffer*> m_vertices, m_indices;
    std::vector<uint32_t> m_corners;
    uz::RHIPipelineHandle m_scene, m_distort, m_down, m_up, m_toneMap, m_measure;
    std::map<std::pair<uint32_t, uint32_t>, std::unique_ptr<Targets>> m_targets;
};

}  // namespace uzvfx::render
