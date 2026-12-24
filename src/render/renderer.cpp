#include "render/renderer.h"

#include <algorithm>
#include <array>
#include <cmath>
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
constexpr char kStage[] = {
#embed "../../shaders/view/stage.hlsl"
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
constexpr uint32_t kBloomSizes = 6, kMirrorSizes = 4;
constexpr float kBloom = 0.08f;
constexpr uint32_t kTile = 16;

/// `Frame` of common.hlsl. The light is that of the review scene.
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
    Vec3 sky{0.10f, 0.12f, 0.16f};
    float air = 0;
    Vec3 ground{0.05f, 0.052f, 0.06f};
    uint32_t flags = 0;
    Vec3 key{0.22f, 0.22f, 0.22f};
    float wet = 0;
    Vec3 toKey = Normalize({-0.45f, 0.5f, 0.75f});
    float pool = 0;  ///< Centimetres that the strong light reaches around the middle; 0 is everywhere.
    Vec3 horizon{};
    float unusedB = 0;
    uint32_t mirror[kMirrorSizes] = {};
};
constexpr uint32_t kMirrored = 1, kFigureStands = 2, kLines = 4, kReflects = 8;  // `flags`

GpuFrame FrameOf(const Shot& shot, const Snapshot& snapshot, Vec3 figure) {
    const Camera& camera = shot.camera;
    return {camera.eye, camera.tanX, camera.right, camera.tanY, camera.up, snapshot.firstLight, camera.forward, snapshot.lights, figure, shot.material == SIZE_MAX ? shot.emitters : 0};
}

/// The light of a set of stone. By night it is a dungeon: one dim warm light from above and behind, that leaves the edge of
/// the picture in the dark, as bright as the places of the game that the effects are for (docs/art-direction.md).
void LightSet(GpuFrame& frame, const Look& look) {
    if (look.set == Look::Set::Night) {
        frame.sky = {0.0105f, 0.0095f, 0.0095f};
        frame.ground = {0.007f, 0.0055f, 0.0045f};
        frame.key = {0.20f, 0.172f, 0.148f};
        frame.toKey = Normalize({-0.34f, -0.50f, 0.80f});
        frame.pool = 900;
        frame.horizon = {0.0028f, 0.0022f, 0.0020f};
        frame.air = 0.02f;
        frame.wet = 0.62f;
    } else {
        frame.sky = {0.34f, 0.41f, 0.52f};
        frame.ground = {0.17f, 0.16f, 0.14f};
        frame.key = {1.25f, 1.10f, 0.88f};
        frame.toKey = Normalize({-0.55f, 0.35f, 0.72f});
        frame.horizon = {0.44f, 0.52f, 0.62f};
        frame.air = 0.004f;
    }
    frame.flags = (look.figure ? kFigureStands : 0) | (look.lines ? kLines : 0) | (look.reflections ? kReflects : 0);
}

/// Below the floor, looking up at what the floor of `frame` shows. Turned by half a turn instead of mirrored, so that the
/// front of a triangle stays its front; stage.hlsl looks a place up through this same camera.
GpuFrame Mirrored(GpuFrame frame) {
    const auto below = [](Vec3 v) { return Vec3{v.x, v.y, -v.z}; };
    frame.eye = below(frame.eye);
    frame.forward = below(frame.forward);
    frame.right = below(frame.right);
    frame.up = below(frame.up) * -1;
    frame.flags = (frame.flags & kFigureStands) | kMirrored;
    return frame;
}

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
        case Renderer::Kind::Decal:
        case Renderer::Kind::Volume: return "DecalVS";
        default: return "SpriteVS";
    }
}

/// Whether a layer gives `field` a value of its own.
bool Writes(std::string_view text, std::string_view field) {
    const std::string name = "." + std::string(field);
    for (size_t at = text.find(name); at != std::string_view::npos; at = text.find(name, at + 1)) {
        const size_t next = text.find_first_not_of(" *+-/", at + name.size());
        if (next < text.size() && text[next] == '=' && text[next + 1] != '=') return true;
    }
    return false;
}

}  // namespace

bool Bends(const Material& material, const package::Files& files) {
    return std::any_of(material.layers.begin(), material.layers.end(), [&](const Layer& layer) { return Writes(files.at(layer.file), "normal"); });
}

bool IsSmoke(const Material& material, const package::Files& files, Renderer::Kind kind) {
    return material.lit && !IsSolid(material) && (kind == Renderer::Kind::Sprite || kind == Renderer::Kind::Ribbon) && !Bends(material, files);
}

std::string MaterialSource(const Effect& effect, const Material& material, const package::Files& files, Renderer::Kind kind) {
    std::string text(Text(kCommon));
    text.append(Text(kInputs)).append(Text(kContract)).append(Text(kRoundNormal));
    text += "static const uint kBlend = " + std::to_string(static_cast<int>(material.blend)) + ";\n";
    text += std::string("static const bool kLit = ") + (material.lit ? "true" : "false") + ", kSmoke = " + (IsSmoke(material, files, kind) ? "true" : "false") + ", kTwoSided = " + (material.twoSided ? "true" : "false") +
            ", kDecal = " + (kind == Renderer::Kind::Decal ? "true" : "false") + ", kVolume = " + (kind == Renderer::Kind::Volume ? "true" : "false") + ", kRibbon = " + (kind == Renderer::Kind::Ribbon ? "true" : "false") + ";\n";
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
    explicit Targets(Device& device) : group(device) {}
    Group group;
    uint32_t width = 0, height = 0;
    Texture *alone = nullptr, *light = nullptr, *moved = nullptr, *offsets = nullptr, *painted = nullptr, *depth = nullptr;
    std::array<Texture*, kBloomSizes> bloom{};
    std::array<Texture*, kMirrorSizes> mirror{};  ///< Only for `Show`.
    Texture* mirrorDepth = nullptr;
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
    float exposure = 1, vignette = 0, grain = 0;
    uint32_t moment = 0;
};

SceneRenderer::SceneRenderer(Device& device, Shaders& shaders, const Effect& effect, const package::Files& files, const std::vector<Picture>& pictures,
                             const std::vector<Triangles>& meshes)
    : m_device(device), m_effect(effect) {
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
            pipelines.bindings = static_cast<uint32_t>(m_bindings.size());
            m_bindings.push_back({renderer.pivotX, renderer.pivotY, renderer.stretch, renderer.depth});
            for (const Layer& layer : material.layers) {
                for (const LayerInput& input : layer.inputs) {
                    if (input.numbers > 0) continue;
                    m_bindings.push_back({static_cast<float>(textures[input.texture])});
                    if (input.channel >= 0) {
                        Numbers channel{};
                        channel[static_cast<size_t>(input.channel)] = 1;
                        m_bindings.push_back(channel);
                    }
                    if (input.sheet) m_bindings.push_back(effect.textures[input.texture].sheet);
                }
            }
        }
    }
    const std::string scene = std::string(Text(kCommon)) + std::string(Text(kScene)), stage = scene + std::string(Text(kStage));
    const auto surroundings = [&](const char* name, const std::string& source, const char* vertex, const char* pixel, BlendMode blend) {
        DrawPipelineDesc desc;
        desc.name = name;
        desc.vertex = shaders.Create(device, {name, source, vertex, Stage::Vertex});
        desc.pixel = shaders.Create(device, {name, source, pixel, Stage::Pixel});
        desc.blend = blend;
        desc.color = kLight;
        if (WritesDepth(blend)) desc.depth = Format::D32Float;
        return CreateDrawPipeline(device, desc);
    };
    m_scene = surroundings("scene.hlsl", scene, "SceneVS", "ScenePS", BlendMode::Solid);
    m_stage = surroundings("stage.hlsl", stage, "StageVS", "StagePS", BlendMode::Solid);
    m_air = surroundings("stage.hlsl", stage, "StageVS", "AirPS", BlendMode::Additive);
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
    m_overdraw = post("OverdrawPS", BlendMode::Solid, Format::RGBA8Unorm);
    m_measure = CreateComputePipeline(device, "measure", shaders.Create(device, {"post.hlsl", Text(kPost), "MeasureCS", Stage::Compute}));
}

SceneRenderer::~SceneRenderer() = default;

void SceneRenderer::Load(const Recorder& recorder) {
    m_recorder = &recorder;
    std::vector<Numbers> inputs = m_bindings;
    inputs.insert(inputs.end(), recorder.inputs.begin(), recorder.inputs.end());
    m_particles = &Structured(m_device, "particles", recorder.particles);
    m_inputs = &Structured(m_device, "inputs", inputs);
    m_segments = &Structured(m_device, "segments", recorder.segments);
    m_lights = &Structured(m_device, "lights", recorder.lights);
}

SceneRenderer::Targets& SceneRenderer::TargetsOf(uint32_t width, uint32_t height) {
    std::unique_ptr<Targets>& targets = m_targets[{width, height}];
    if (!targets) targets = MakeTargets(width, height);
    return *targets;
}

std::unique_ptr<SceneRenderer::Targets> SceneRenderer::MakeTargets(uint32_t width, uint32_t height) {
    auto targets = std::make_unique<Targets>(m_device);
    targets->width = width;
    targets->height = height;
    targets->group.Fill([&] {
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
    });
    return targets;
}

/// `solid` draws the materials that write depth, `distortion` those that bend, and neither draws the rest.
/// `count` draws one per pixel for all that is not solid.
void SceneRenderer::DrawEffect(Commands& commands, const Shot& shot, Constants constants, bool distortion, bool solid, bool count) {
    for (const render::Draw& draw : m_recorder->snapshots[shot.snapshot].draws) {
        const Renderer& renderer = m_effect.emitters[draw.emitter].renderers[draw.renderer];
        const Material& material = m_effect.materials[renderer.material];
        if (!(shot.emitters >> draw.emitter & 1) || IsSolid(material) != solid || (shot.material != SIZE_MAX && shot.material != renderer.material)) continue;
        if (!count && (material.blend == BlendMode::Distort) != distortion) continue;
        const Pipelines& pipelines = m_pipelines[draw.emitter][draw.renderer];
        constants.firstParticle = draw.firstParticle;
        constants.firstInput = static_cast<uint32_t>(m_bindings.size()) + draw.firstInput;
        constants.inputsPerParticle = InputsPerParticle(material);
        constants.bindings = pipelines.bindings;
        constants.layers = shot.layers;
        constants.facing = static_cast<uint32_t>(renderer.facing);
        uint32_t vertices = 6;
        if (renderer.kind == Renderer::Kind::Decal || renderer.kind == Renderer::Kind::Volume) vertices = 3;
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

void SceneRenderer::Paint(Commands& commands, const Shot& shot, Targets& targets, Constants constants, uz::RHIPipelineHandle scene, uint32_t vertices, bool air) {
    commands.BeginPass({targets.light, true, targets.depth, true});
    commands.Draw(scene, constants, vertices);
    DrawEffect(commands, shot, constants, false, true, false);
    commands.EndPass();

    constants.depth = commands.Read(*targets.depth);
    commands.BeginPass({.color = targets.light});
    DrawEffect(commands, shot, constants, false, false, false);
    if (air) commands.Draw(m_air, constants, 3);
    commands.EndPass();
    commands.BeginPass({targets.offsets, true});
    DrawEffect(commands, shot, constants, true, false, false);
    commands.EndPass();
    PostConstants post;
    post.other = commands.Read(*targets.offsets);
    Full(commands, m_distort, post, *targets.light, *targets.moved, true);
}

void SceneRenderer::Count(Commands& commands, const Shot& shot, Targets& targets, Constants constants) {
    constants.depth = commands.Read(*targets.depth);
    commands.BeginPass({targets.painted, true});
    DrawEffect(commands, shot, constants, false, false, true);
    commands.EndPass();
}

void SceneRenderer::Full(Commands& commands, uz::RHIPipelineHandle pipeline, PostConstants post, Texture& from, Texture& to, bool clear, std::optional<Area> area) {
    post.source = commands.Read(from);
    post.texelX = 1.0f / static_cast<float>(from.width);
    post.texelY = 1.0f / static_cast<float>(from.height);
    commands.BeginPass({.color = &to, .clearColor = clear, .area = area});
    commands.Draw(pipeline, post, 3);
    commands.EndPass();
}

void SceneRenderer::Finish(Commands& commands, Targets& targets, PostConstants post, Texture& picture, bool clear, Area area) {
    for (uint32_t size = 0; size < kBloomSizes; ++size) Full(commands, m_down, post, size == 0 ? *targets.moved : *targets.bloom[size - 1], *targets.bloom[size], true);
    // Each size gives way to the wider one below it.
    PostConstants wider;
    wider.strength = 0.55f;
    for (uint32_t size = kBloomSizes - 1; size > 0; --size) Full(commands, m_up, wider, *targets.bloom[size], *targets.bloom[size - 1], false);
    post.other = commands.Read(*targets.bloom[0]);
    Full(commands, m_toneMap, post, *targets.moved, picture, clear, area);
}

void SceneRenderer::Show(Commands& commands, const Shot& shot, const Look& look, Texture& picture) {
    if (!m_shown || m_shown->width != picture.width || m_shown->height != picture.height) {
        m_shown.reset();
        m_shown = MakeTargets(picture.width, picture.height);
        m_shown->group.Fill([&] {
            for (uint32_t i = 0; i < kMirrorSizes; ++i) {
                m_shown->mirror[i] = &m_device.CreateTexture("mirror", std::max(1u, picture.width >> i), std::max(1u, picture.height >> i), kLight, TextureUsage::RenderTarget | TextureUsage::ShaderResource);
            }
            m_shown->mirrorDepth = &m_device.CreateTexture("mirror depth", picture.width, picture.height, Format::D32Float, TextureUsage::DepthStencil | TextureUsage::ShaderResource);
            m_shown->mirrorDepth->state = State::DepthStencilWrite;
        });
    }
    Targets& targets = *m_shown;
    const bool review = look.set == Look::Set::Review, mirror = !review && look.reflections;
    std::vector<GpuFrame> frames{FrameOf(shot, m_recorder->snapshots[shot.snapshot], review || !look.stand ? FigurePlace(m_effect.boundsMin) : *look.stand)};
    if (!review) LightSet(frames[0], look);
    for (uint32_t i = 0; i < kMirrorSizes; ++i) frames[0].mirror[i] = m_device.Rhi().GetTextureSRVIndex(targets.mirror[i]->handle);
    frames.push_back(Mirrored(frames[0]));

    Constants constants;
    constants.frames = commands.Read(Structured(m_device, "frames", frames));
    constants.lights = commands.Read(*m_lights);
    constants.particles = commands.Read(*m_particles);
    constants.inputs = commands.Read(*m_inputs);
    if (mirror) {
        Constants below = constants;
        below.frame = 1;
        commands.BeginPass({targets.mirror[0], true, targets.mirrorDepth, true});
        commands.Draw(m_stage, below, 3 + kSceneVertices);
        DrawEffect(commands, shot, below, false, true, false);
        commands.EndPass();
        below.depth = commands.Read(*targets.mirrorDepth);
        commands.BeginPass({.color = targets.mirror[0]});
        DrawEffect(commands, shot, below, false, false, false);
        commands.EndPass();
        for (uint32_t i = 1; i < kMirrorSizes; ++i) Full(commands, m_down, {}, *targets.mirror[i - 1], *targets.mirror[i], true);
        for (Texture* size : targets.mirror) commands.Read(*size);
    }
    Paint(commands, shot, targets, constants, review ? m_scene : m_stage, review ? kSceneVertices : 3 + kSceneVertices, !review);

    PostConstants post;
    if (look.overdraw) {
        Count(commands, shot, targets, constants);
        post.painted = commands.Read(*targets.painted);
        Full(commands, m_overdraw, post, *targets.moved, picture, true);
        return;
    }
    post.strength = std::min(kBloom * look.glow, 1.0f);
    post.exposure = std::exp2(look.exposure);
    if (!review) {
        post.vignette = 0.45f;
        post.grain = 2.0f / 255;
        post.moment = ++m_moment;
    }
    Finish(commands, targets, post, picture, true, {0, 0, picture.width, picture.height});
}

double SceneRenderer::PaintingTime(const Shot& shot) {
    Buffer& frames = Structured(m_device, "frame", std::vector<GpuFrame>{FrameOf(shot, m_recorder->snapshots[shot.snapshot], FigurePlace(m_effect.boundsMin))});
    Targets& targets = TargetsOf(shot.area.width, shot.area.height);
    return m_device.Time([&](Commands& commands) {
        Constants constants;
        constants.frames = commands.Read(frames);
        constants.lights = commands.Read(*m_lights);
        constants.particles = commands.Read(*m_particles);
        constants.inputs = commands.Read(*m_inputs);
        Paint(commands, shot, targets, constants, m_scene, kSceneVertices, false);
    });
}

double SceneRenderer::Cost(const Shot& shot) {
    Shot nothing = shot;
    nothing.emitters = 0;
    return std::max(PaintingTime(shot) - PaintingTime(nothing), 0.0);
}

Drawing SceneRenderer::Draw(uint32_t width, uint32_t height, std::span<const Shot> shots, const std::function<void(size_t, const std::vector<std::byte>&)>& light) {
    std::vector<GpuFrame> frames;
    std::vector<uint32_t> firstTile;
    uint32_t tiles = 0;
    const Vec3 figure = FigurePlace(m_effect.boundsMin);
    for (const Shot& shot : shots) {
        frames.push_back(FrameOf(shot, m_recorder->snapshots[shot.snapshot], figure));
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
            Paint(commands, shot, targets, constants, m_scene, kSceneVertices, false);
            Count(commands, shot, targets, constants);

            PostConstants post;
            post.source = commands.Read(*targets.alone);
            post.other = commands.Read(*targets.moved);
            post.painted = commands.Read(*targets.painted);
            post.results = commands.Write(results);
            post.firstResult = firstTile[i];
            post.tilesAcross = (targets.light->width + kTile - 1) / kTile;
            commands.Dispatch(m_measure, post, post.tilesAcross, (targets.light->height + kTile - 1) / kTile);
            post.strength = kBloom;
            Finish(commands, targets, post, picture, i == 0, shot.area);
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
