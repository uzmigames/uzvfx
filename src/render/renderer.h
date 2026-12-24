#pragma once

// Draws the moments of a `Recorder`: in the review scene, measured, or in a set for someone who looks at them. A material
// becomes one shader, made of the layers in the package; its numbers travel beside it, so a changed curve compiles nothing.

#include "gpu/commands.h"
#include "gpu/shaders.h"
#include "render/assets.h"
#include "render/snapshot.h"

#include <functional>
#include <map>
#include <memory>
#include <optional>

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

/// What stands around an effect that someone looks at, and how the light becomes a picture.
struct Look {
    enum class Set : uint8_t { Night, Day, Review };  ///< The first two are a floor of stone.
    Set set = Set::Night;
    float exposure = 0;  ///< Stops.
    float glow = 1;      ///< Of the bloom; 1 is that of the review.
    bool figure = true, lines = false, reflections = true;  ///< Not of the review scene, which never changes.
    bool overdraw = false;  ///< Shows how many times each pixel is painted.
    std::optional<Vec3> stand = std::nullopt;  ///< Of the figure; without it, beside the bounds as in the review.
};

/// Lit, seen through and without a surface of its own: light goes around and through it (common.hlsl).
bool IsSmoke(const Material& material, const package::Files& files, Renderer::Kind kind);
/// Whether one of its layers says itself where the surface faces.
bool Bends(const Material& material, const package::Files& files);
/// The HLSL of a material on a kind of renderer, whole.
std::string MaterialSource(const Effect& effect, const Material& material, const package::Files& files, Renderer::Kind kind);

class SceneRenderer {
public:
    /// All of these must live as long as the renderer.
    SceneRenderer(gpu::Device& device, gpu::Shaders& shaders, const Effect& effect, const package::Files& files, const std::vector<Picture>& pictures,
                  const std::vector<Triangles>& meshes);
    ~SceneRenderer();

    /// The moments to draw from now on. The recorder must live as long as they are drawn, and so must the group that the
    /// device fills now.
    void Load(const Recorder& recorder);

    /// `light`, if given, gets each shot as it is before the bloom and the tone mapping: RGBA of 16-bit floats, and
    /// `kDetail` pixels for each one on both sides.
    Drawing Draw(uint32_t width, uint32_t height, std::span<const Shot> shots, const std::function<void(size_t shot, const std::vector<std::byte>& light)>& light = {});
    static constexpr uint32_t kDetail = 2;

    /// Milliseconds of the GPU for the effect alone, on a picture of `shot.area` times `kDetail`: the scene is taken off.
    double Cost(const Shot& shot);

    /// Draws a moment over all of `picture`, for a window: measures nothing and reads nothing back.
    void Show(gpu::Commands& commands, const Shot& shot, const Look& look, gpu::Texture& picture);

private:
    struct Targets;
    struct Pipelines {
        uz::RHIPipelineHandle draw, count;
        uint32_t bindings = 0;
    };
    struct Constants;
    struct PostConstants;

    double PaintingTime(const Shot& shot);
    Targets& TargetsOf(uint32_t width, uint32_t height);
    std::unique_ptr<Targets> MakeTargets(uint32_t width, uint32_t height);
    /// The scene of `Constants::frame` with the effect in it, bent by what refracts, in `Targets::moved`.
    void Paint(gpu::Commands& commands, const Shot& shot, Targets& targets, Constants constants, uz::RHIPipelineHandle scene, uint32_t vertices, bool air);
    void Count(gpu::Commands& commands, const Shot& shot, Targets& targets, Constants constants);
    /// One pass over all of `to`, or over a part of it.
    void Full(gpu::Commands& commands, uz::RHIPipelineHandle pipeline, PostConstants post, gpu::Texture& from, gpu::Texture& to, bool clear, std::optional<gpu::Area> area = {});
    /// Spreads the light of `Targets::moved`, and makes the picture of it.
    void Finish(gpu::Commands& commands, Targets& targets, PostConstants post, gpu::Texture& picture, bool clear, gpu::Area area);
    void DrawEffect(gpu::Commands& commands, const Shot& shot, Constants constants, bool distortion, bool solid, bool count);

    gpu::Device& m_device;
    const Effect& m_effect;
    const Recorder* m_recorder = nullptr;
    std::vector<Numbers> m_bindings;  ///< Of every draw; they go before the inputs of the particles.
    std::vector<std::vector<Pipelines>> m_pipelines;  ///< Per emitter and renderer.
    gpu::Buffer *m_particles = nullptr, *m_inputs = nullptr, *m_segments = nullptr, *m_lights = nullptr;
    std::vector<gpu::Buffer*> m_vertices, m_indices;
    std::vector<uint32_t> m_corners;
    uz::RHIPipelineHandle m_scene, m_stage, m_air, m_distort, m_down, m_up, m_toneMap, m_overdraw, m_measure;
    std::map<std::pair<uint32_t, uint32_t>, std::unique_ptr<Targets>> m_targets;
    std::unique_ptr<Targets> m_shown;  ///< Of `Show`; made again when the size of the picture changes.
    uint32_t m_moment = 0;             ///< Of the grain.
};

}  // namespace uzvfx::render
