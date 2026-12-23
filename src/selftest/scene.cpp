#include "selftest/scene.h"

#include "gpu/commands.h"

namespace uzvfx::selftest {

using namespace gpu;

namespace {

constexpr char kSource[] = {
#embed "../../shaders/selftest/scene.hlsl"
};

constexpr uint32_t kParticles = 900;
constexpr float kStep = 1.0f / 60.0f;

/// `Constants` of scene.hlsl.
struct Constants {
    uint32_t particles = 0, args = 0, depth = 0, color = 0;
    uint32_t count = kParticles, step = 0, pass = 0, size = kSceneSize;
    float time = 0, dt = kStep, pad0 = 0, pad1 = 0;
};

}  // namespace

std::vector<std::vector<std::byte>> DrawScene(Device& device, Shaders& shaders) {
    const auto shader = [&](const char* entry, Stage stage) {
        return shaders.Create(device, {"scene.hlsl", {kSource, sizeof(kSource)}, entry, stage});
    };
    const auto simulate = CreateComputePipeline(device, "simulate", shader("SimulateCS", Stage::Compute));
    const auto writeArguments = CreateComputePipeline(device, "arguments", shader("ArgsCS", Stage::Compute));
    const auto draw = [&](const char* name, const char* vertex, const char* pixel, BlendMode blend, Format color, Format depth) {
        DrawPipelineDesc desc;
        desc.name = name;
        desc.vertex = shader(vertex, Stage::Vertex);
        desc.pixel = shader(pixel, Stage::Pixel);
        desc.blend = blend;
        desc.color = color;
        desc.depth = depth;
        return CreateDrawPipeline(device, desc);
    };
    constexpr Format kHdr = Format::RGBA16Float, kNone = Format::Unknown;
    const auto solid = draw("scene", "SceneVS", "ScenePS", BlendMode::Solid, kHdr, Format::D32Float);
    const auto ring = draw("ring", "RingVS", "RingPS", BlendMode::Cover, kHdr, kNone);
    const auto sprites = draw("sprites", "SpriteVS", "SpritePS", BlendMode::Cover, kHdr, kNone);
    const auto toneMap = draw("tone map", "FullVS", "ToneMapPS", BlendMode::Solid, Format::RGBA8Unorm, kNone);

    constexpr uint16_t kQuad[] = {0, 1, 2, 2, 1, 3};
    constexpr uint32_t kParticleBytes = 48;
    Buffer& particles = device.CreateBuffer("particles", uint64_t{kParticles} * kParticleBytes, kParticleBytes, BufferUsage::StructuredBuffer | BufferUsage::UnorderedAccess);
    Buffer& arguments = device.CreateBuffer("arguments", sizeof(uz::RHIDrawIndexedIndirectArgs), 4, BufferUsage::StructuredBuffer | BufferUsage::UnorderedAccess | BufferUsage::IndirectArgs);
    Buffer& indices = device.CreateBuffer("indices", std::as_bytes(std::span(kQuad)), 2, BufferUsage::IndexBuffer);
    Texture& hdr = device.CreateTexture("hdr", kSceneSize, kSceneSize, kHdr, TextureUsage::RenderTarget | TextureUsage::ShaderResource);
    Texture& depth = device.CreateTexture("depth", kSceneSize, kSceneSize, Format::D32Float, TextureUsage::DepthStencil | TextureUsage::ShaderResource);
    Texture& picture = device.CreateTexture("picture", kSceneSize, kSceneSize, Format::RGBA8Unorm, TextureUsage::RenderTarget | TextureUsage::CopySrc);
    // The core creates depth textures ready to be written.
    depth.state = State::DepthStencilWrite;

    std::vector<std::vector<std::byte>> frames;
    uint32_t step = 0;
    for (const uint32_t until : kSceneSteps) {
        device.Submit([&](Commands& commands) {
            Constants constants;
            for (; step < until; ++step) {
                constants.particles = commands.Write(particles);
                constants.step = step;
                constants.time = static_cast<float>(step) * kStep;
                commands.Dispatch(simulate, constants, (kParticles + 63) / 64);
            }
            constants.args = commands.Write(arguments);
            commands.Dispatch(writeArguments, constants, 1);
            commands.Use(arguments, State::IndirectArgument);

            constants.time = static_cast<float>(until) * kStep;
            constants.particles = commands.Read(particles);
            commands.BeginPass({&hdr, true, &depth, true});
            commands.Draw(solid, constants, 6 + 32 * 4 * 6);
            commands.EndPass();

            constants.depth = commands.Read(depth);
            commands.BeginPass({.color = &hdr});
            commands.Draw(ring, constants, 64 * 6);
            commands.DrawIndirect(sprites, constants, indices, arguments);
            commands.EndPass();

            constants.color = commands.Read(hdr);
            commands.BeginPass({&picture, true});
            commands.Draw(toneMap, constants, 3);
            commands.EndPass();
        });
        frames.push_back(device.Read(picture));
    }
    return frames;
}

}  // namespace uzvfx::selftest
