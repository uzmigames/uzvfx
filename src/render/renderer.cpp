#include "render/renderer.h"

#include <algorithm>
#include <array>
#include <cstring>

namespace uzvfx::render {

using namespace gpu;

namespace {

constexpr char kCommon[] = {
#embed "../../shaders/review/common.hlsl"
};
constexpr char kScene[] = {
#embed "../../shaders/review/scene.hlsl"
};
constexpr char kInputs[] = {
#embed "../../shaders/review/inputs.hlsl"
};
constexpr char kRoundNormal[] = {
#embed "../../shaders/review/round_normal.hlsl"
};
constexpr char kDraw[] = {
#embed "../../shaders/review/draw.hlsl"
};
constexpr char kPost[] = {
#embed "../../shaders/review/post.hlsl"
};
constexpr char kContract[] = {
#embed "../../shaders/layers/layer.hlsl"
};
template <size_t size>
constexpr std::string_view Text(const char (&source)[size]) {
    return {source, size};
}

constexpr Format kLight = Format::RGBA16Float;
constexpr Format kCount = Format::R32Float;  // half floats stop counting at 2048
constexpr uint32_t kSceneVertices = 6 + 24 * 11 * 6;  // floor, and the figure of scene.hlsl
constexpr uint32_t kBloomSizes = 6;
constexpr float kBloom = 0.08f;
constexpr uint32_t kTile = 16;

/// `Frame` of common.hlsl.
struct GpuFrame {
    Vec3 eye;
    float tanX = 0;
    Vec3 right;
    float tanY = 0;
    Vec3 up;
    uint32_t firstLight = 0;
    Vec3 forward;
    uint32_t lights = 0;
    Vec3 figure;
    uint32_t emitters = 0;
};
/// `Tile` of post.hlsl.
struct Tile {
    uint32_t covered = 0;
    float light = 0, peak = 0;
    uint32_t painted = 0;
    float times = 0, mostTimes = 0;
    uint32_t unused[2] = {};
};

template <class Item>
Buffer& Structured(Device& device, const char* name, const std::vector<Item>& items) {
    static const Item kNone{};
    const std::span<const Item> data = items.empty() ? std::span(&kNone, 1) : std::span(items);
    return device.CreateBuffer(name, std::as_bytes(data), sizeof(Item), BufferUsage::StructuredBuffer);
}

bool IsSolid(const Material& material) { return WritesDepth(material.blend); }

const char* VertexEntry(Renderer::Kind kind) {
    switch (kind) {
        case Renderer::Kind::Mesh: return "MeshVS";
        case Renderer::Kind::Ribbon: return "RibbonVS";
        case Renderer::Kind::Decal: return "DecalVS";
        default: return "SpriteVS";
    }
}

}  // namespace

bool IsSmoke(const Material& material, Renderer::Kind kind) { return material.lit && !IsSolid(material) && (kind == Renderer::Kind::Sprite || kind == Renderer::Kind::Ribbon); }

std::string MaterialSource(const Effect& effect, const Material& material, const package::Files& files, Renderer::Kind kind) {
    std::string text(Text(kCommon));
    text.append(Text(kInputs)).append(Text(kContract)).append(Text(kRoundNormal));
    text += "static const uint kBlend = " + std::to_string(static_cast<int>(material.blend)) + ";\n";
    text += std::string("static const bool kLit = ") + (material.lit ? "true" : "false") + ", kSmoke = " + (IsSmoke(material, kind) ? "true" : "false") + ", kTwoSided = " + (material.twoSided ? "true" : "false") +
            ", kDecal = " + (kind == Renderer::Kind::Decal ? "true" : "false") + ", kRibbon = " + (kind == Renderer::Kind::Ribbon ? "true" : "false") + ";\n";
    // Each file in a space of its own, so that two of them may use the same name.
    std::map<std::string, std::string> spaces;
    for (const Layer& layer : material.layers) {
        const auto [found, added] = spaces.emplace(layer.file, "file_" + std::to_string(spaces.size()));
        if (added) text += "namespace " + found->second + " {\n#line 1 \"" + layer.file + "\"\n" + files.at(layer.file) + "\n}\n";
    }
    text += "#line 1 \"generated\"\nvoid RunLayers(inout Layer l, uint2 pair, float share) {\n";
    uint32_t value = 0, binding = 1;
    for (size_t i = 0; i < material.layers.size(); ++i) {
        const Layer& layer = material.layers[i];
        text += "    if (c.layers & " + std::to_string(1u << i) + "u) " + spaces.at(layer.file) + "::" + layer.function + "(l";
        for (const LayerInput& input : layer.inputs) {
            if (input.numbers > 0) {
                text += ", Value(" + std::to_string(value++) + ", pair, share)." + std::string("xyzw").substr(0, static_cast<size_t>(input.numbers));
                continue;
            }
            text += ", BoundTexture(" + std::to_string(binding++) + "), " + (effect.textures[input.texture].tiling ? "wrapped" : "clamped");
            if (input.channel >= 0) text += ", Binding(" + std::to_string(binding++) + ")";
            if (input.sheet) text += ", Binding(" + std::to_string(binding++) + ")";
        }
        text += ");\n";
    }
    return text + "}\n#line 1 \"draw.hlsl\"\n" + std::string(Text(kDraw));
}

struct SceneRenderer::Targets {
    Texture *alone = nullptr, *light = nullptr, *moved = nullptr, *offsets = nullptr, *painted = nullptr, *depth = nullptr;
    std::array<Texture*, kBloomSizes> bloom{};
};

/// `Constants` of common.hlsl.
struct SceneRenderer::Constants {
    uint32_t frames = 0, frame = 0, lights = 0, particles = 0;
    uint32_t firstParticle = 0, inputs = 0, firstInput = 0, inputsPerParticle = 0;
    uint32_t bindings = 0, layers = 0, depth = 0, geometry = 0;
    uint32_t firstSegment = 0, indices = 0, facing = 0;
};
/// `Constants` of post.hlsl.
struct SceneRenderer::PostConstants {
    uint32_t source = 0, other = 0, painted = 0, results = 0;
    uint32_t firstResult = 0, tilesAcross = 0;
    float texelX = 0, texelY = 0;
    float strength = 0;
};

SceneRenderer::SceneRenderer(Device& device, Shaders& shaders, const Effect& effect, const package::Files& files, const std::vector<Picture>& pictures,
                             const std::vector<Triangles>& meshes, const Recorder& recorder)
    : m_device(device), m_effect(effect), m_recorder(recorder) {
    std::vector<uint32_t> textures;
    for (size_t i = 0; i < pictures.size(); ++i) {
        const Texture& texture = device.CreateTexture(effect.textures[i].id.c_str(), pictures[i].width, pictures[i].height, kLight, pictures[i].mips);
        textures.push_back(device.Rhi().GetTextureSRVIndex(texture.handle));
    }
    for (const Triangles& mesh : meshes) {
        m_vertices.push_back(&Structured(device, "vertices", mesh.vertices));
        m_indices.push_back(&Structured(device, "indices", mesh.indices));
        m_corners.push_back(static_cast<uint32_t>(mesh.indices.size()));
    }

    // The bindings of every draw go behind the inputs of the particles.
    std::vector<Numbers> inputs = recorder.inputs;
    std::map<std::pair<size_t, Renderer::Kind>, Pipelines> made;
    for (const Emitter& emitter : effect.emitters) {
        std::vector<Pipelines>& list = m_pipelines.emplace_back();
        for (const Renderer& renderer : emitter.renderers) {
            Pipelines& pipelines = list.emplace_back();
            if (renderer.kind == Renderer::Kind::Light) continue;
            const Material& material = effect.materials[renderer.material];
            const auto [found, added] = made.try_emplace({renderer.material, renderer.kind});
            if (added) {
                const std::string source = MaterialSource(effect, material, files, renderer.kind);
                DrawPipelineDesc desc;
                desc.name = material.id.c_str();
                desc.vertex = shaders.Create(device, {"material " + material.id, source, VertexEntry(renderer.kind), Stage::Vertex});
                desc.pixel = shaders.Create(device, {"material " + material.id, source, "MaterialPS", Stage::Pixel});
                desc.blend = material.blend;
                desc.color = kLight;
                if (IsSolid(material)) desc.depth = Format::D32Float;
                if (!material.twoSided && renderer.kind == Renderer::Kind::Mesh) desc.cull = uz::RHICullMode::Back;
                found->second.draw = CreateDrawPipeline(device, desc);
                const std::string other = MaterialSource(effect, {}, files, renderer.kind);
                desc.name = "count";
                desc.vertex = shaders.Create(device, {"count", other, VertexEntry(renderer.kind), Stage::Vertex});
                desc.pixel = shaders.Create(device, {"count", other, "CountPS", Stage::Pixel});
                desc.blend = BlendMode::Distort;
                desc.color = kCount;
                desc.depth = Format::Unknown;
                found->second.count = CreateDrawPipeline(device, desc);
            }
            pipelines = found->second;
            pipelines.bindings = static_cast<uint32_t>(inputs.size());
            inputs.push_back({renderer.pivotX, renderer.pivotY, renderer.stretch, renderer.depth});
            for (const Layer& layer : material.layers) {
                for (const LayerInput& input : layer.inputs) {
                    if (input.numbers > 0) continue;
                    inputs.push_back({static_cast<float>(textures[input.texture])});
                    if (input.channel >= 0) {
                        Numbers channel{};
                        channel[static_cast<size_t>(input.channel)] = 1;
                        inputs.push_back(channel);
                    }
                    if (input.sheet) inputs.push_back(effect.textures[input.texture].sheet);
                }
            }
        }
    }
    m_particles = &Structured(device, "particles", recorder.particles);
    m_inputs = &Structured(device, "inputs", inputs);
    m_segments = &Structured(device, "segments", recorder.segments);
    m_lights = &Structured(device, "lights", recorder.lights);

    const std::string scene = std::string(Text(kCommon)) + std::string(Text(kScene));
    DrawPipelineDesc desc;
    desc.name = "scene";
    desc.vertex = shaders.Create(device, {"scene.hlsl", scene, "SceneVS", Stage::Vertex});
    desc.pixel = shaders.Create(device, {"scene.hlsl", scene, "ScenePS", Stage::Pixel});
    desc.blend = BlendMode::Solid;
    desc.color = kLight;
    desc.depth = Format::D32Float;
    m_scene = CreateDrawPipeline(device, desc);
    const auto post = [&](const char* entry, BlendMode blend, Format color) {
        DrawPipelineDesc full;
        full.name = entry;
        full.vertex = shaders.Create(device, {"post.hlsl", Text(kPost), "FullVS", Stage::Vertex});
        full.pixel = shaders.Create(device, {"post.hlsl", Text(kPost), entry, Stage::Pixel});
        full.blend = blend;
        full.color = color;
        return CreateDrawPipeline(device, full);
    };
    m_distort = post("DistortPS", BlendMode::Solid, kLight);
    m_down = post("DownPS", BlendMode::Solid, kLight);
    m_up = post("UpPS", BlendMode::Alpha, kLight);
    m_toneMap = post("ToneMapPS", BlendMode::Solid, Format::RGBA8Unorm);
    m_measure = CreateComputePipeline(device, "measure", shaders.Create(device, {"post.hlsl", Text(kPost), "MeasureCS", Stage::Compute}));
}

SceneRenderer::~SceneRenderer() = default;

SceneRenderer::Targets& SceneRenderer::TargetsOf(uint32_t width, uint32_t height) {
    std::unique_ptr<Targets>& targets = m_targets[{width, height}];
    if (targets) return *targets;
    targets = std::make_unique<Targets>();
    const auto color = [&](const char* name, uint32_t w, uint32_t h, Format format = kLight) {
        return &m_device.CreateTexture(name, std::max(1u, w), std::max(1u, h), format, TextureUsage::RenderTarget | TextureUsage::ShaderResource);
    };
    const uint32_t w = width * kDetail, h = height * kDetail;
    targets->alone = color("scene alone", w, h);
    targets->light = color("light", w, h);
    targets->moved = &m_device.CreateTexture("moved", w, h, kLight, TextureUsage::RenderTarget | TextureUsage::ShaderResource | TextureUsage::CopySrc);
    targets->offsets = color("offsets", w, h);
    targets->painted = color("painted", w, h, kCount);
    targets->depth = &m_device.CreateTexture("depth", w, h, Format::D32Float, TextureUsage::DepthStencil | TextureUsage::ShaderResource);
    targets->depth->state = State::DepthStencilWrite;  // as the core creates it
    for (uint32_t i = 0; i < kBloomSizes; ++i) targets->bloom[i] = color("bloom", w >> (i + 1), h >> (i + 1));
    return *targets;
}

/// `solid` draws the materials that write depth, `distortion` those that bend, and neither draws the rest.
/// `count` draws one per pixel for all that is not solid.
void SceneRenderer::DrawEffect(Commands& commands, const Shot& shot, Constants constants, bool distortion, bool solid, bool count) {
    for (const render::Draw& draw : m_recorder.snapshots[shot.snapshot].draws) {
        const Renderer& renderer = m_effect.emitters[draw.emitter].renderers[draw.renderer];
        const Material& material = m_effect.materials[renderer.material];
        if (!(shot.emitters >> draw.emitter & 1) || IsSolid(material) != solid || (shot.material != SIZE_MAX && shot.material != renderer.material)) continue;
        if (!count && (material.blend == BlendMode::Distort) != distortion) continue;
        const Pipelines& pipelines = m_pipelines[draw.emitter][draw.renderer];
        constants.firstParticle = draw.firstParticle;
        constants.firstInput = draw.firstInput;
        constants.inputsPerParticle = InputsPerParticle(material);
        constants.bindings = pipelines.bindings;
        constants.layers = shot.layers;
        constants.facing = static_cast<uint32_t>(renderer.facing);
        uint32_t vertices = 6;
        if (renderer.kind == Renderer::Kind::Decal) vertices = 3;
        if (renderer.kind == Renderer::Kind::Mesh) {
            constants.geometry = commands.Read(*m_vertices[renderer.mesh]);
            constants.indices = commands.Read(*m_indices[renderer.mesh]);
            vertices = m_corners[renderer.mesh];
        }
        if (renderer.kind == Renderer::Kind::Ribbon) {
            constants.geometry = commands.Read(*m_segments);
            constants.firstSegment = draw.firstSegment;
        }
        commands.Draw(count ? pipelines.count : pipelines.draw, constants, vertices, draw.instances);
    }
}

Drawing SceneRenderer::Draw(uint32_t width, uint32_t height, std::span<const Shot> shots, const std::function<void(size_t, const std::vector<std::byte>&)>& light) {
    std::vector<GpuFrame> frames;
    std::vector<uint32_t> firstTile;
    uint32_t tiles = 0;
    const Vec3 figure = FigurePlace(m_effect.boundsMin);
    for (const Shot& shot : shots) {
        const Snapshot& snapshot = m_recorder.snapshots[shot.snapshot];
        const Camera& camera = shot.camera;
        frames.push_back({camera.eye, camera.tanX, camera.right, camera.tanY, camera.up, snapshot.firstLight, camera.forward, snapshot.lights, figure, shot.material == SIZE_MAX ? shot.emitters : 0});
        firstTile.push_back(tiles);
        tiles += ((shot.area.width * kDetail + kTile - 1) / kTile) * ((shot.area.height * kDetail + kTile - 1) / kTile);
    }
    Buffer& frameBuffer = Structured(m_device, "frames", frames);
    Buffer& results = m_device.CreateBuffer("tiles", uint64_t{tiles} * sizeof(Tile), sizeof(Tile), BufferUsage::StructuredBuffer | BufferUsage::UnorderedAccess | BufferUsage::CopySrc);
    Texture& picture = m_device.CreateTexture("picture", width, height, Format::RGBA8Unorm, TextureUsage::RenderTarget | TextureUsage::CopySrc);

    for (size_t i = 0; i < shots.size(); ++i) {
        const Shot& shot = shots[i];
        Targets& targets = TargetsOf(shot.area.width, shot.area.height);
        m_device.Submit([&](Commands& commands) {
            Constants constants;
            constants.frames = commands.Read(frameBuffer);
            constants.frame = static_cast<uint32_t>(i);
            constants.lights = commands.Read(*m_lights);
            constants.particles = commands.Read(*m_particles);
            constants.inputs = commands.Read(*m_inputs);

            commands.BeginPass({targets.alone, true, targets.depth, true});
            commands.Draw(m_scene, constants, kSceneVertices);
            commands.EndPass();
            commands.BeginPass({targets.light, true, targets.depth, true});
            commands.Draw(m_scene, constants, kSceneVertices);
            DrawEffect(commands, shot, constants, false, true, false);
            commands.EndPass();

            constants.depth = commands.Read(*targets.depth);
            commands.BeginPass({.color = targets.light});
            DrawEffect(commands, shot, constants, false, false, false);
            commands.EndPass();
            commands.BeginPass({targets.offsets, true});
            DrawEffect(commands, shot, constants, true, false, false);
            commands.EndPass();
            commands.BeginPass({targets.painted, true});
            DrawEffect(commands, shot, constants, false, false, true);
            commands.EndPass();

            PostConstants post;
            const auto full = [&](uz::RHIPipelineHandle pipeline, Texture& from, Texture& to, bool clear, std::optional<Area> area = {}) {
                post.source = commands.Read(from);
                post.texelX = 1.0f / static_cast<float>(from.width);
                post.texelY = 1.0f / static_cast<float>(from.height);
                commands.BeginPass({.color = &to, .clearColor = clear, .area = area});
                commands.Draw(pipeline, post, 3);
                commands.EndPass();
            };
            post.other = commands.Read(*targets.offsets);
            full(m_distort, *targets.light, *targets.moved, true);

            post.source = commands.Read(*targets.alone);
            post.other = commands.Read(*targets.moved);
            post.painted = commands.Read(*targets.painted);
            post.results = commands.Write(results);
            post.firstResult = firstTile[i];
            post.tilesAcross = (targets.light->width + kTile - 1) / kTile;
            commands.Dispatch(m_measure, post, post.tilesAcross, (targets.light->height + kTile - 1) / kTile);

            for (uint32_t size = 0; size < kBloomSizes; ++size) full(m_down, size == 0 ? *targets.moved : *targets.bloom[size - 1], *targets.bloom[size], true);
            // Each size gives way to the wider one below it.
            post.strength = 0.55f;
            for (uint32_t size = kBloomSizes - 1; size > 0; --size) full(m_up, *targets.bloom[size], *targets.bloom[size - 1], false);
            post.strength = kBloom;
            post.other = commands.Read(*targets.bloom[0]);
            full(m_toneMap, *targets.moved, picture, i == 0, shot.area);
        });
        if (light) light(i, m_device.Read(*targets.moved));
    }

    Drawing drawing{width, height, m_device.Read(picture), {}};
    const std::vector<std::byte> bytes = m_device.Read(results);
    for (size_t i = 0; i < shots.size(); ++i) {
        const uint64_t pixels = uint64_t{shots[i].area.width} * shots[i].area.height * kDetail * kDetail;
        const uint32_t end = i + 1 < shots.size() ? firstTile[i + 1] : tiles;
        Measurement& measurement = drawing.measurements.emplace_back();
        uint64_t covered = 0, painted = 0;
        for (uint32_t t = firstTile[i]; t < end; ++t) {
            Tile tile;
            std::memcpy(&tile, &bytes[size_t{t} * sizeof(Tile)], sizeof(Tile));
            covered += tile.covered;
            measurement.light += tile.light;
            painted += tile.painted;
            measurement.overdraw += tile.times;
            measurement.peak = std::max(measurement.peak, double{tile.peak});
            measurement.mostOverdraw = std::max(measurement.mostOverdraw, double{tile.mostTimes});
        }
        measurement.coverage = static_cast<double>(covered) / static_cast<double>(pixels);
        if (covered > 0) measurement.light /= static_cast<double>(covered);
        if (painted > 0) measurement.overdraw /= static_cast<double>(painted);
    }
    return drawing;
}

}  // namespace uzvfx::render
