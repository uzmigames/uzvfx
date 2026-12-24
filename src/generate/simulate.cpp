#include "generate/simulate.h"

#include "core/json_access.h"
#include "gpu/commands.h"
#include "render/math.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>

namespace uzvfx::generate {

using namespace gpu;
using namespace json;
using render::Vec3;

namespace {

constexpr char kFluid[] = {
#embed "../../shaders/generate/fluid.hlsl"
};
constexpr int kPressureRounds = 34;
constexpr uint32_t kRays = 2;

/// `Settings` of fluid.hlsl.
struct Settings {
    uint32_t size[3] = {}, sources = 0;
    float cell = 0, step = 0, time = 0, floor = -1;
    float lift = 0, weight = 0, swirl = 0, drag = 0;
    float turbulence = 0, turbulenceSize = 1, turbulenceSpeed = 0, wind = 0;
    float cooling = 0, fade = 0, burn = 0, burnHeat = 0;
    float burnSmoke = 0, expansion = 0, ignition = 0, thickness = 0;
    float glow = 0, softness = 0, unusedA = 0, gather = 0;
    uint32_t picture = 0, rays = kRays, seed = 0, top = 0;
};
/// `Source` of fluid.hlsl.
struct Source {
    Vec3 at;
    float radius = 0;
    Vec3 push;
    float outward = 0;
    float smoke = 0, heat = 0, fuel = 0, uneven = 0;
    float from = 0, to = 0, cells = 0, flat = 1;
    float ring = 0, spin = 0, unused[2] = {};
};
/// `Constants` of fluid.hlsl.
struct Constants {
    uint32_t settings = 0, sources = 0, a = 0, b = 0, c = 0, d = 0, outA = 0, outB = 0, first = 0, second = 0;
    float sign = 1;
};
/// `Pixel` of fluid.hlsl.
struct Pixel {
    float heat = 0, covers = 0, motion[2] = {}, sides[4] = {};
};

float Number(const Object& object, std::string_view key, float otherwise) {
    const Value* found = Find(object, key);
    return found ? static_cast<float>(AsNumber(*found)) : otherwise;
}
Vec3 Three(const Object& object, std::string_view key) {
    const Value* found = Find(object, key);
    if (!found) return {};
    const Array& numbers = AsArray(*found);
    return {static_cast<float>(AsNumber(numbers[0])), static_cast<float>(AsNumber(numbers[1])), static_cast<float>(AsNumber(numbers[2]))};
}
uint32_t Whole(const Object& object, std::string_view key, uint32_t otherwise) {
    const Value* found = Find(object, key);
    return found ? static_cast<uint32_t>(std::get<int64_t>(found->data)) : otherwise;
}

Settings SettingsOf(const Object& from) {
    Settings s;
    const uint32_t cells = Whole(from, "cells", 128);
    const auto deep = std::max(16u, static_cast<uint32_t>(std::lround(static_cast<float>(cells) * Number(from, "depth", 1) / 8)) * 8);
    s.top = Find(from, "view") && AsText(from.at("view")) == "top";
    s.size[0] = cells;
    s.size[1] = s.top ? cells : deep;
    s.size[2] = s.top ? deep : cells;
    s.cell = 1.0f / static_cast<float>(cells);
    s.floor = Number(from, "floor", -1);
    s.lift = Number(from, "lift", 1.5f);
    s.weight = Number(from, "weight", 0);
    s.swirl = Number(from, "swirl", 0.4f);
    s.drag = Number(from, "drag", 0.1f);
    s.wind = Number(from, "wind", 0);
    const Object& turbulence = Section(from, "turbulence");
    s.turbulence = Number(turbulence, "strength", 0);
    s.turbulenceSize = Number(turbulence, "size", 0.2f);
    s.turbulenceSpeed = Number(turbulence, "speed", 1);
    s.cooling = Number(from, "cooling", 1);
    s.fade = Number(from, "fade", 0);
    const Object& fire = Section(from, "fire");
    s.burn = Number(fire, "rate", 0);
    s.burnHeat = Number(fire, "heat", 1);
    s.burnSmoke = Number(fire, "smoke", 0.5f);
    s.expansion = Number(fire, "expansion", 0);
    s.ignition = Number(fire, "ignition", 0.1f);
    const Object& look = Section(from, "look");
    s.thickness = Number(look, "thickness", 20);
    s.glow = Number(look, "glow", 20);
    s.softness = Number(look, "scatter", 0.5f);
    s.gather = Number(look, "shade", 0.6f);
    s.seed = Whole(from, "seed", 0);
    return s;
}

std::vector<Source> SourcesOf(const Object& from) {
    std::vector<Source> sources;
    for (const Value& value : AsArray(from.at("sources"))) {
        const Object& given = AsObject(value);
        Source& source = sources.emplace_back();
        source.at = Three(given, "at");
        source.radius = Number(given, "radius", 0.1f);
        source.ring = Number(given, "ring", 0);
        source.flat = Number(given, "flat", 1);
        source.push = Three(given, "push");
        source.outward = Number(given, "outward", 0);
        source.spin = Number(given, "spin", 0);
        source.smoke = Number(given, "smoke", 0);
        source.heat = Number(given, "heat", 0);
        source.fuel = Number(given, "fuel", 0);
        source.uneven = Number(given, "uneven", 0.4f);
        source.cells = Number(given, "lumps", 8);
        source.from = Number(given, "from", 0);
        source.to = Number(given, "to", 1e9f);
    }
    return sources;
}

/// The grid: everything that changes from one step to the next.
class Fluid {
public:
    Fluid(Device& device, Shaders& shaders, const Object& from) : m_device(device), m_settings(SettingsOf(from)), m_sources(SourcesOf(from)), m_stepsPerSecond(Whole(from, "steps", 90)) {
        m_settings.sources = static_cast<uint32_t>(m_sources.size());
        m_sourceBuffer = &device.CreateBuffer("sources", std::as_bytes(std::span(m_sources)), sizeof(Source), BufferUsage::StructuredBuffer);
        const uint64_t cells = uint64_t{m_settings.size[0]} * m_settings.size[1] * m_settings.size[2];
        const auto make = [&](const char* name, uint32_t stride) { return &device.CreateBuffer(name, cells * stride, stride, BufferUsage::StructuredBuffer | BufferUsage::UnorderedAccess); };
        for (Buffer*& buffer : m_middle) buffer = make("middle", 16);
        for (Buffer*& buffer : m_flow) buffer = make("flow", 16);
        m_curl = make("curl", 16);
        m_light = make("light", 16);
        m_swell = make("swell", 4);
        m_excess = make("excess", 4);
        m_pressure = make("pressure", 4);
        const auto pipeline = [&](const char* entry) { return CreateComputePipeline(device, entry, shaders.Create(device, {"fluid.hlsl", {kFluid, sizeof(kFluid)}, entry, Stage::Compute})); };
        m_move = pipeline("MoveCS");
        m_sharpen = pipeline("SharpenCS");
        m_moveFlow = pipeline("MoveFlowCS");
        m_sharpenFlow = pipeline("SharpenFlowCS");
        m_burn = pipeline("BurnCS");
        m_turn = pipeline("CurlCS");
        m_push = pipeline("PushCS");
        m_measure = pipeline("ExcessCS");
        m_solve = pipeline("PressureCS");
        m_project = pipeline("ProjectCS");
        m_shade = pipeline("ShadeCS");
        m_draw = pipeline("DrawCS");
    }

    void GoTo(double time) {
        const int steps = std::max(0, static_cast<int>(std::ceil((time - m_time) * m_stepsPerSecond - 1e-6)));
        const double step = steps ? (time - m_time) / steps : 0;
        for (int i = 0; i < steps; ++i) Step(step);
    }

    /// `number` is the place of the picture in `pictures`.
    void Draw(Buffer& pictures, uint32_t number, uint32_t size) {
        m_settings.picture = size;
        Group group(m_device);
        group.Fill([&] {
            const uint32_t settings = Upload();
            m_device.Submit([&](Commands& commands) {
                const Constants all{.settings = settings, .sources = commands.Read(*m_sourceBuffer), .a = commands.Read(*m_middle[0])};
                for (uint32_t side = 0; side < 4; ++side) {
                    const uint32_t along = side < 2 ? 0 : m_settings.top ? 1 : 2;
                    for (uint32_t layer = 0; layer < m_settings.size[along]; ++layer) {
                        Constants shade = all;
                        shade.outA = commands.Write(*m_light);
                        shade.first = layer;
                        shade.second = side;
                        commands.Dispatch(m_shade, shade, Groups((along + 1) % 3, 8), Groups((along + 2) % 3, 8));
                    }
                }
                Constants draw = all;
                draw.b = commands.Read(*m_flow[0]);
                draw.c = commands.Read(*m_light);
                draw.outA = commands.Write(pictures);
                draw.first = number;
                commands.Dispatch(m_draw, draw, (size + 7) / 8, (size + 7) / 8);
            });
        });
    }

private:
    uint32_t Groups(uint32_t axis, uint32_t threads) const { return (m_settings.size[axis] + threads - 1) / threads; }
    uint32_t Upload() {
        Buffer& buffer = m_device.CreateBuffer("settings", std::as_bytes(std::span(&m_settings, 1)), sizeof(Settings), BufferUsage::StructuredBuffer);
        return m_device.Rhi().GetBufferSRVIndex(buffer.handle);
    }

    void Step(double step) {
        m_settings.step = static_cast<float>(step);
        m_settings.time = static_cast<float>(m_time);
        Group group(m_device);
        group.Fill([&] {
            const uint32_t settings = Upload();
            m_device.Submit([&](Commands& commands) {
                const uint32_t sources = commands.Read(*m_sourceBuffer);
                const auto run = [&](uz::RHIPipelineHandle pipeline, std::initializer_list<Buffer*> read, Buffer& write, Buffer* also = nullptr, float sign = 1) {
                    std::array<uint32_t, 4> given{};
                    size_t i = 0;
                    for (Buffer* buffer : read) given[i++] = commands.Read(*buffer);
                    const Constants constants{settings, sources, given[0], given[1], given[2], given[3], commands.Write(write), also ? commands.Write(*also) : 0, 0, 0, sign};
                    commands.Dispatch(pipeline, constants, Groups(0, 8), Groups(1, 8), Groups(2, 4));
                };
                // What is there now is in [0].
                run(m_burn, {m_middle[0]}, *m_middle[1], m_swell);
                std::swap(m_middle[0], m_middle[1]);
                run(m_turn, {m_flow[0]}, *m_curl);
                run(m_push, {m_flow[0], m_middle[0], m_curl}, *m_flow[1]);
                run(m_measure, {m_flow[1], m_swell}, *m_excess);
                for (uint32_t round = 0; round < kPressureRounds * 2; ++round) {
                    const Constants constants{.settings = settings, .sources = sources, .a = commands.Read(*m_excess), .outA = commands.Write(*m_pressure), .first = round & 1};
                    commands.Dispatch(m_solve, constants, ((m_settings.size[0] + 1) / 2 + 7) / 8, Groups(1, 8), Groups(2, 4));
                }
                run(m_project, {m_flow[1], m_pressure}, *m_flow[0]);
                // Moved by the flow, there and back, and what the grid lost on the way is given back.
                run(m_move, {m_middle[0], m_flow[0]}, *m_middle[1]);
                run(m_move, {m_middle[1], m_flow[0]}, *m_middle[2], nullptr, -1);
                run(m_sharpen, {m_middle[0], m_flow[0], m_middle[1], m_middle[2]}, *m_middle[3]);
                std::swap(m_middle[0], m_middle[3]);
                run(m_moveFlow, {m_flow[0], m_flow[0]}, *m_flow[1]);
                run(m_moveFlow, {m_flow[1], m_flow[0]}, *m_flow[2], nullptr, -1);
                run(m_sharpenFlow, {m_flow[0], m_flow[0], m_flow[1], m_flow[2]}, *m_flow[3]);
                std::swap(m_flow[0], m_flow[3]);
            });
        });
        m_time += step;
    }

    Device& m_device;
    Settings m_settings;
    std::vector<Source> m_sources;
    double m_stepsPerSecond, m_time = 0;
    Buffer *m_sourceBuffer = nullptr, *m_middle[4] = {}, *m_flow[4] = {};
    Buffer *m_curl = nullptr, *m_light = nullptr, *m_swell = nullptr, *m_excess = nullptr, *m_pressure = nullptr;
    uz::RHIPipelineHandle m_move, m_sharpen, m_moveFlow, m_sharpenFlow, m_burn, m_turn, m_push, m_measure, m_solve, m_project, m_shade, m_draw;
};

/// What is not there takes the movement and the light of what is nearest to it: when a frame moves towards the next, its
/// border must move as well, and a smaller mip must not mix in the nothing beside it.
void Spread(std::span<Pixel> picture, uint32_t side) {
    struct Known {
        std::array<float, 6> sum{};
        float weight = 0;
    };
    std::vector<std::vector<Known>> levels(1);
    for (const Pixel& pixel : picture) {
        const float weight = std::min((pixel.covers + pixel.heat) * 20, 1.0f);
        const std::array<float, 6> values{pixel.motion[0], pixel.motion[1], pixel.sides[0], pixel.sides[1], pixel.sides[2], pixel.sides[3]};
        Known& known = levels[0].emplace_back();
        known.weight = weight;
        for (size_t i = 0; i < 6; ++i) known.sum[i] = values[i] * weight;
    }
    for (uint32_t size = side; size > 1; size = (size + 1) / 2) {
        const uint32_t half = (size + 1) / 2;
        std::vector<Known> next(size_t{half} * half);
        for (uint32_t y = 0; y < size; ++y) {
            for (uint32_t x = 0; x < size; ++x) {
                const Known& from = levels.back()[size_t{y} * size + x];
                Known& to = next[size_t{y / 2} * half + x / 2];
                to.weight += from.weight;
                for (size_t i = 0; i < 6; ++i) to.sum[i] += from.sum[i];
            }
        }
        for (Known& known : next) {
            const float less = known.weight > 1 ? 1 / known.weight : 1;
            known.weight *= less;
            for (float& value : known.sum) value *= less;
        }
        levels.push_back(std::move(next));
    }
    // Back down: each level fills with the one below it what it does not know itself.
    std::vector<uint32_t> sizes{side};
    while (sizes.back() > 1) sizes.push_back((sizes.back() + 1) / 2);
    for (size_t level = levels.size() - 1; level-- > 0;) {
        const auto size = static_cast<int>(sizes[level]), half = static_cast<int>(sizes[level + 1]);
        for (int y = 0; y < size; ++y) {
            for (int x = 0; x < size; ++x) {
                Known& known = levels[level][static_cast<size_t>(y * size + x)];
                const float missing = 1 - known.weight;
                if (missing <= 0) continue;
                Known smooth;
                const float u = (static_cast<float>(x) + 0.5f) / 2 - 0.5f, v = (static_cast<float>(y) + 0.5f) / 2 - 0.5f;
                const int left = static_cast<int>(std::floor(u)), top = static_cast<int>(std::floor(v));
                for (int corner = 0; corner < 4; ++corner) {
                    const int cx = left + (corner & 1), cy = top + (corner >> 1);
                    const float share = (corner & 1 ? u - static_cast<float>(left) : 1 - u + static_cast<float>(left)) * (corner >> 1 ? v - static_cast<float>(top) : 1 - v + static_cast<float>(top));
                    const Known& below = levels[level + 1][static_cast<size_t>(std::clamp(cy, 0, half - 1) * half + std::clamp(cx, 0, half - 1))];
                    smooth.weight += below.weight * share;
                    for (size_t i = 0; i < 6; ++i) smooth.sum[i] += below.sum[i] * share;
                }
                if (smooth.weight <= 0) continue;
                for (size_t i = 0; i < 6; ++i) known.sum[i] += smooth.sum[i] / smooth.weight * missing;
                known.weight = 1;
            }
        }
    }
    if (levels.back()[0].weight <= 0) return;  // an empty picture
    for (size_t i = 0; i < picture.size(); ++i) {
        const std::array<float, 6>& values = levels[0][i].sum;
        std::copy_n(values.begin(), 2, picture[i].motion);
        std::copy_n(values.begin() + 2, 4, picture[i].sides);
    }
}

std::byte Share(float value) { return static_cast<std::byte>(std::lround(std::clamp(value, 0.0f, 1.0f) * 255)); }
std::byte Signed(float value) { return static_cast<std::byte>(128 + std::lround(std::clamp(value, -1.0f, 1.0f) * 127)); }

}  // namespace

bool IsSimulation(const Value& source) { return AsObject(source).contains("simulation"); }

Sheet Simulate(Device& device, Shaders& shaders, const Value& source) {
    const Object& root = AsObject(source);
    const Object& from = AsObject(root.at("simulation"));
    const Array& size = AsArray(root.at("size"));
    Sheet sheet;
    sheet.width = static_cast<uint32_t>(std::get<int64_t>(size[0].data));
    sheet.height = static_cast<uint32_t>(std::get<int64_t>(size[1].data));
    sheet.columns = Whole(from, "columns", 8);
    sheet.rows = Whole(from, "rows", 8);
    const uint32_t side = sheet.width / sheet.columns, frames = sheet.columns * sheet.rows;
    const double seconds = Number(from, "seconds", 1), begin = Number(from, "begin", 0), pace = Number(from, "pace", 1);
    const double overlap = Number(from, "overlap", 0);
    sheet.loop = overlap > 0;
    // A loop goes on after its end, and what comes then slowly becomes its beginning.
    const uint32_t more = sheet.loop ? std::clamp(static_cast<uint32_t>(std::lround(overlap / seconds * frames)), 1u, frames) : 0;
    const auto moment = [&](double frame) { return begin + seconds * (sheet.loop ? frame / frames : std::pow(frame / (frames - 1), pace)); };

    std::vector<Pixel> pixels(size_t{side} * side * (frames + more));
    Group group(device);
    group.Fill([&] {
        Fluid fluid(device, shaders, from);
        Buffer& pictures = device.CreateBuffer("pictures", pixels.size() * sizeof(Pixel), sizeof(Pixel), BufferUsage::StructuredBuffer | BufferUsage::UnorderedAccess | BufferUsage::CopySrc);
        for (uint32_t i = 0; i < frames + more; ++i) {
            fluid.GoTo(moment(i));
            fluid.Draw(pictures, i, side);
        }
        const std::vector<std::byte> bytes = device.Read(pictures);
        std::memcpy(pixels.data(), bytes.data(), bytes.size());
    });

    for (uint32_t i = 0; i < frames + more; ++i) Spread(std::span(pixels).subspan(size_t{i} * side * side, size_t{side} * side), side);

    sheet.body.resize(size_t{sheet.width} * sheet.height * 4);
    sheet.light.resize(size_t{sheet.width} * sheet.height * 3);
    for (uint32_t i = 0; i < frames; ++i) {
        const float later = i < more ? 1 - static_cast<float>(i) / static_cast<float>(more) : 0;
        const auto next = static_cast<float>(moment(i + 1) - moment(i));  // seconds
        for (uint32_t y = 0; y < side; ++y) {
            for (uint32_t x = 0; x < side; ++x) {
                const size_t at = size_t{y} * side + x;
                const Pixel& a = pixels[size_t{i} * side * side + at];
                const Pixel& b = pixels[size_t{later > 0 ? i + frames : i} * side * side + at];
                const auto mixed = [&](float p, float q) { return p + (q - p) * later; };
                const size_t to = (size_t{i / sheet.columns} * side + y) * sheet.width + size_t{i % sheet.columns} * side + x;
                std::byte* body = &sheet.body[to * 4];
                body[0] = Share(mixed(a.heat, b.heat));
                body[1] = Share(mixed(a.covers, b.covers));
                for (int axis = 0; axis < 2; ++axis) body[2 + axis] = Signed(mixed(a.motion[axis], b.motion[axis]) * next / kFarthest);
                float sides[4];
                for (int s = 0; s < 4; ++s) sides[s] = mixed(a.sides[s], b.sides[s]);
                std::byte* light = &sheet.light[to * 3];
                light[0] = Signed(sides[0] - sides[1]);
                light[1] = Signed(sides[3] - sides[2]);
                // What is seen gets all the light that comes from whoever looks.
                light[2] = Share(0.3f + 0.7f * (sides[0] + sides[1] + sides[2] + sides[3]) / 4);
            }
        }
    }
    return sheet;
}

}  // namespace uzvfx::generate
