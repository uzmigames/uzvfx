// Native tests: what the command line cannot reach. `zig build test` runs them beside the program,
// where the runtime DLLs are; files go to the folder given as the only argument. With `simulate` it writes instead what
// the simulator makes of an effect, and with `picture` what the renderer does, for the tests that compare an engine with
// them.

#include "core/files.h"
#include "core/json.h"
#include "core/json_access.h"
#include "core/png.h"
#include "core/sha256.h"
#include "core/xxhash64.h"
#include "gpu/commands.h"
#include "gpu/core_log.h"
#include "gpu/shaders.h"
#include "niagara/review.h"
#include "package/package.h"
#include "package/schema.h"
#include "package/validate.h"
#include "render/assets.h"
#include "render/preview.h"
#include "render/renderer.h"
#include "render/snapshot.h"

#include "log.h"
#include "mat4.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <set>
#include <string>

using namespace uzvfx;
using namespace uzvfx::gpu;
namespace fs = std::filesystem;

namespace {

int g_checks = 0, g_failures = 0;

#define CHECK(condition) Check((condition), #condition, __LINE__)
void Check(bool passed, const char* text, int line) {
    ++g_checks;
    if (passed) return;
    ++g_failures;
    std::fprintf(stderr, "native_tests.cpp:%d: failed: %s\n", line, text);
}

/// The kind of the GpuError that `action` throws; empty when it throws none.
template <class Action>
std::string ErrorKind(Action&& action) {
    try {
        action();
    } catch (const GpuError& error) {
        return error.kind();
    }
    return {};
}

uint64_t Hash(std::string_view text, uint64_t seed = 0) { return Xxh64(std::as_bytes(std::span(text)), seed); }

void TestXxh64() {
    // Digests of the reference implementation (python-xxhash).
    CHECK(Hash("") == 0xef46db3751d8e999);
    CHECK(Hash("Nobody inspects the spammish repetition") == 0xfbcea83c8a378bf1);
    CHECK(Hash("abc", 7) == 0x9e755206156676d7);
}

void TestSha256() {
    // FIPS 180-4 examples.
    CHECK(Sha256Hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    CHECK(Sha256Hex("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
          "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
}

bool Refuses(std::string_view text) {
    try {
        json::Parse(text);
    } catch (const json::ParseError&) {
        return true;
    }
    return false;
}

void TestJson() {
    CHECK(json::WriteCanonical(json::Parse(R"( { "b" : [1, 0.10, 1e30, -0.0], "a" : "\u00e9\n" } )")) ==
          "{\"a\":\"\xc3\xa9\\n\",\"b\":[1,0.1,1e+30,-0.0]}");
    CHECK(json::Parse("[true,null]") == json::Value(json::Array{true, nullptr}));
    CHECK(Refuses(R"({"a":1,"a":2})"));
    CHECK(Refuses("[1] x"));
    CHECK(Refuses("9223372036854775808"));
    CHECK(Refuses("\"\xff\""));

    const std::string longText(60, 'x');
    const json::Value value(json::Object{{"list", json::Array{1, 2.5}}, {"text", json::Array{longText, longText}}, {"empty", json::Object{}}});
    const std::string readable = json::WriteReadable(value);
    CHECK(readable == "{\n  \"empty\": {},\n  \"list\": [1, 2.5],\n  \"text\": [\n    \"" + longText + "\",\n    \"" + longText + "\"\n  ]\n}\n");
    CHECK(json::Parse(readable) == value);
}

void TestSchema() {
    const auto refuses = [](std::string_view schema) {
        try {
            package::Schema loaded(schema);
        } catch (const std::logic_error&) {
            return true;
        }
        return false;
    };
    CHECK(refuses(R"({"type": "object", "properties": {"a": {"multipleOf": 2}}})"));
    CHECK(refuses(R"({"type": "text"})"));
    CHECK(refuses(R"({"$ref": "#/$defs/none"})"));
    CHECK(!refuses(R"({"$ref": "#/$defs/a", "$defs": {"a": {"type": "number"}}})"));
    const package::Schema both(R"({"oneOf": [{"title": "a", "type": "number"}, {"title": "b", "type": "integer"}]})");
    CHECK(both.Check(1).problems.front().message == "fits more than one of: a, b");
    CHECK(both.Check(1.5).problems.empty());
}

/// The layers of the brazier compile with exactly the inputs that its manifest declares, and nothing else.
void TestLayers() {
    const std::string manifestText = ReadFile("tests/fixtures/brazier/manifest.json", 1 << 20);
    const std::string contract = ReadFile("shaders/layers/layer.hlsl", 1 << 20);
    const json::Value manifest = json::Parse(manifestText);
    Shaders shaders({});
    int layers = 0;
    for (const json::Value& item : std::get<json::Array>(std::get<json::Object>(manifest.data).at("assets").data)) {
        const auto& asset = std::get<json::Object>(item.data);
        const auto text = [&](const char* field) { return std::get<std::string>(asset.at(field).data); };
        if (text("kind") != "layer") continue;
        std::string arguments;
        for (const json::Value& input : std::get<json::Array>(asset.at("inputs").data)) {
            const std::string type = std::get<std::string>(std::get<json::Object>(input.data).at("type").data);
            arguments += type == "texture" ? ", map, wrap" : type == "channel" ? ", map, wrap, float4(1, 0, 0, 0)" : ", (" + type + ")0.5";
        }
        const std::string source = ReadFile("tests/fixtures/brazier/" + text("file"), 1 << 20);
        CHECK(source == ReadFile("shaders/layers/" + fs::path(text("file")).filename().string(), 1 << 20));
        const std::string hlsl = contract + source + "Texture2D map : register(t0);\nSamplerState wrap : register(s3);\n" +
                                 "float4 Main(float2 uv : TEXCOORD0) : SV_Target {\n    Layer l = (Layer)0;\n    l.uv = l.uv0 = uv;\n    " +
                                 text("function") + "(l" + arguments + ");\n    return l.source + l.shape + l.fade + l.cover + float4(l.color, l.offset.x + l.uv.y);\n}\n";
        std::string problem;
        try {
            shaders.Compile({text("file"), hlsl, "Main", Stage::Pixel});
        } catch (const GpuError& error) {
            problem = error.what();
            std::fprintf(stderr, "%s\n", problem.c_str());
        }
        CHECK(problem.empty());
        ++layers;
    }
    CHECK(layers == 10);
}

/// The changes of UzVFX to the vendored core (thirdparty/MODIFICATIONS.md).
void TestCore(const fs::path& folder) {
    const uz::Mat4 projection = uz::Mat4::Perspective(1, 1, 10, 1000);
    // Row vectors: z and w of a point on the axis, at both ends of the view.
    for (const auto& [z, depth] : {std::pair{10.0f, 1.0f}, std::pair{1000.0f, 0.0f}}) {
        const float w = z * projection.m._34 + projection.m._44;
        CHECK(w == z && std::fabs((z * projection.m._33 + projection.m._43) / w - depth) < 1e-5f);
    }

    const fs::path file = folder / "flush.log";
    fs::remove(file);
    CoreLog log(file);
    UZ_LOG(RHI, Info, "written before the program ends");
    uz::LogFlushAll();
    CHECK(ReadFile(file, 1 << 20).find("written before the program ends") != std::string::npos);
    UZ_LOG(RHI, Warning, "only a warning");
    CHECK(log.Errors().empty());
    UZ_LOG(RHI, Error, "the heap is full");
    CHECK(log.Errors() == std::vector<std::string>{"the heap is full"} && log.Warnings().size() == 2);
}

/// The frames that `uzvfx review` compares with an engine, on the brazier, and the verdict that comes after them.
void TestLightOfThePreview(const fs::path& folder) {
    const package::Package package = package::Read("tests/fixtures/brazier");
    std::vector<std::pair<uint32_t, size_t>> order;
    std::vector<uint64_t> looks;
    render::PreviewOptions options{.log = folder / "light.log", .judge = true, .validate = true};
    options.light = [&](uint32_t chance, size_t frame, const std::vector<std::byte>& light) {
        order.emplace_back(chance, frame);
        looks.push_back(Xxh64(light));
        CHECK(light.size() == size_t{render::kSheetCell * 2} * (render::kSheetCell * 2) * 8);
    };
    package::Files files;
    const Outcome outcome = render::Preview(package, package::Validate(package.files), options, files);
    if (!outcome.passed) std::fprintf(stderr, "%s\n", json::WriteCanonical(outcome.report.at("errors")).c_str());
    CHECK(outcome.passed);
    CHECK(order.size() == 1 + 16 * (1 + render::kChances));
    CHECK(order[0] == std::pair(0u, size_t{0}) && order[1] == std::pair(0u, size_t{1}) && order[17] == std::pair(1u, size_t{1}) && order.back() == std::pair(render::kChances, size_t{16}));
    // Everywhere another picture: in time, and with other random numbers.
    CHECK(std::set<uint64_t>(looks.begin(), looks.end()).size() == looks.size());
}

void TestBlendModes() {
    std::set<std::string_view> names;
    for (const BlendMode mode : kBlendModes) {
        names.insert(BlendModeName(mode));
        CHECK(ParseBlendMode(BlendModeName(mode)) == mode);
    }
    CHECK((names == std::set<std::string_view>{"solid", "masked", "alpha", "additive", "cover", "distort"}));
    CHECK(!ParseBlendMode("Cover"));
    CHECK(WritesDepth(BlendMode::Masked) && !WritesDepth(BlendMode::Cover));
}

void TestPng() {
    std::vector<std::byte> pixels;
    for (int i = 0; i < 7 * 5 * 4; ++i) pixels.push_back(static_cast<std::byte>(i * 37));
    const auto damaged = [](const std::string& file) {
        try {
            DecodePng(file);
        } catch (const PngError&) {
            return true;
        }
        return false;
    };
    for (uint32_t channels = 1; channels <= 4; ++channels) {
        const std::span<const std::byte> part = std::span(pixels).first(7 * 5 * channels);
        const std::string file = EncodePng(7, 5, channels, part);
        const Png png = DecodePng(file);
        CHECK(png.width == 7 && png.height == 5 && png.channels == channels && png.bits == 8);
        CHECK(png.pixels == std::string_view(reinterpret_cast<const char*>(part.data()), part.size()));
        int refused = 0;
        for (size_t size = 0; size < file.size(); ++size) refused += damaged(file.substr(0, size));
        CHECK(refused == static_cast<int>(file.size()));
    }
    std::string palette = EncodePng(7, 5, 1, std::span(pixels).first(35));
    palette[25] = 3;
    CHECK(damaged(palette));
}

void TestHalf() {
    using render::ToHalf;
    CHECK(ToHalf(0) == 0 && ToHalf(-0.0f) == 0x8000 && ToHalf(1) == 0x3c00 && ToHalf(-2) == 0xc000 && ToHalf(0.333333f) == 0x3555);
    CHECK(ToHalf(65504) == 0x7bff && ToHalf(65519) == 0x7bff && ToHalf(65520) == 0x7c00 && ToHalf(NAN) == 0x7e00);
    // The smallest one, the largest without a leading one, and the two sides of a tie.
    CHECK(ToHalf(5.9604645e-8f) == 1 && ToHalf(6.0975552e-5f) == 0x3ff && ToHalf(6.1035156e-5f) == 0x400);
    CHECK(ToHalf(1 + 1 / 2048.0f) == 0x3c00 && ToHalf(1 + 3 / 2048.0f) == 0x3c02 && ToHalf(1.99999f) == 0x4000);
}

using render::Length, render::Module, render::Setting, render::Vec3;

Setting Fixed(float x, float y = 0, float z = 0) { return {.from = {x, y, z}, .to = {x, y, z}, .curve = {}}; }

/// One particle of one second, still, and 100 cm along +X.
render::Effect OneParticle(std::vector<Module> modules = {}) {
    render::Emitter emitter;
    emitter.id = "one";
    emitter.seed = 7;
    emitter.amount = emitter.life = emitter.width = emitter.scale = emitter.opacity = Fixed(1);
    emitter.position = Fixed(100);
    emitter.color = Fixed(1, 1, 1);
    emitter.modules = std::move(modules);
    render::Effect effect;
    effect.duration = 1;
    effect.phases = {{"all", 0, 1, ""}};
    effect.emitters = {emitter};
    return effect;
}

/// The particle after half a second.
render::Particle Moved(Module module, float speed = 0) {
    render::Effect effect = OneParticle({std::move(module)});
    if (speed != 0) effect.emitters[0].velocity = {{false, {1, 0, 0}, 0, Fixed(speed)}};
    render::Simulation simulation(effect);
    for (int i = 0; i < 30; ++i) simulation.Step();
    return simulation.Emitters()[0].particles.at(0);
}

bool Near(Vec3 a, Vec3 b, float most) { return Length(a - b) <= most; }

Module Pushing(Module::Kind kind, Setting value, Setting point = {}) {
    Module module;
    module.kind = kind;
    module.value = value;
    module.point = point;
    module.axis = {0, 0, 1};
    module.scale = 0.01f;
    return module;
}

void TestModules() {
    using Kind = Module::Kind;
    CHECK(Near(Moved(Pushing(Kind::Acceleration, Fixed(0, 0, -980))).velocity, {0, 0, -490}, 0.1f));
    CHECK(Near(Moved(Pushing(Kind::Acceleration, Fixed(0, 0, -980))).position, {100, 0, -122.5f}, 5));
    CHECK(Near(Moved(Pushing(Kind::Drag, Fixed(2)), 300).velocity, {300 * std::exp(-1.0f), 0, 0}, 0.1f));
    CHECK(Near(Moved(Pushing(Kind::LimitSpeed, Fixed(50)), 300).velocity, {50, 0, 0}, 0.01f));
    CHECK(Near(Moved(Pushing(Kind::Attract, Fixed(20), Fixed(100, 0, 500))).velocity, {0, 0, 10}, 0.1f));
    // Around +Z, what is at +X goes to +Y.
    const Vec3 around = Moved(Pushing(Kind::Vortex, Fixed(20), Fixed(0))).velocity;
    CHECK(around.y > 9.9f && std::fabs(around.x) < 0.5f && around.z == 0);
    CHECK(std::fabs(Moved(Pushing(Kind::Spin, Fixed(90))).spun - 45) < 0.01f);
    CHECK(Moved(Pushing(Kind::ScaleSize, Fixed(3))).sizeFactor == 3);
    CHECK(Length(Moved(Pushing(Kind::CurlNoise, Fixed(100))).velocity) > 5);
}

/// Thrown from 100 cm along +X, it falls on the floor and turns: after `steps`.
render::Particle Thrown(Module floor, int steps) {
    floor.kind = Module::Kind::Collide;
    render::Effect effect = OneParticle({floor, Pushing(Module::Kind::Acceleration, Fixed(0, 0, -980)), Pushing(Module::Kind::Spin, Fixed(60))});
    effect.emitters[0].life = Fixed(4);
    effect.emitters[0].scale = Fixed(2);
    effect.emitters[0].position = Fixed(0, 0, 100);
    effect.emitters[0].velocity = {{false, {1, 0, 0}, 0, Fixed(300)}};
    render::Simulation simulation(effect);
    for (int i = 0; i < steps; ++i) simulation.Step();
    const auto& alive = simulation.Emitters()[0].particles;
    return alive.empty() ? render::Particle{} : alive[0];
}

void TestFloor() {
    // It falls for 0.41 s with a radius of 2 * 5 cm, and reaches 420 cm/s.
    Module floor;
    floor.radius = 5;
    floor.bounce = 0.5f;
    const render::Particle up = Thrown(floor, 30);
    CHECK(up.velocity.x == 300 && up.velocity.z > 100 && up.velocity.z < 220 && up.position.z > 10);
    CHECK(up.turning == 0.5f && up.spun > 25 && up.spun < 29);
    // Without a bounce it lies at once. Then 0.6 of gravity stops it: 300 - 0.6 * 420 are left, and gone after 5 more steps.
    floor.bounce = 0;
    floor.friction = 0.6f;
    const render::Particle slides = Thrown(floor, 27), rests = Thrown(floor, 60), later = Thrown(floor, 120);
    CHECK(slides.velocity.x > 10 && slides.velocity.x < 60 && slides.velocity.z == 0);
    CHECK(rests.position.z == 10 && Length(rests.velocity) == 0 && later.position.x == rests.position.x && later.spun == rests.spun);
    // What moves up is not held, whatever side of the floor it is on.
    floor.height = 1000;
    render::Effect below = OneParticle({floor});
    below.emitters[0].modules[0].kind = Module::Kind::Collide;
    below.emitters[0].velocity = {{false, {0, 0, 1}, 0, Fixed(60)}};
    render::Simulation rising(below);
    for (int i = 0; i < 30; ++i) rising.Step();
    CHECK(Near(rising.Emitters()[0].particles.at(0).position, {100, 0, 30}, 1.1f));
    floor.height = 0;
    floor.die = true;
    CHECK(Thrown(floor, 24).age > 0 && Thrown(floor, 30).age == 0);
}

void TestCurlNoise() {
    double strength = 0, sources = 0;
    constexpr int kPlaces = 20000;
    constexpr float kNear = 0.01f;
    for (uint32_t i = 0; i < kPlaces; ++i) {
        const Vec3 at{render::Chance(i, 1) * 200 - 100, render::Chance(i, 2) * 200 - 100, render::Chance(i, 3) * 200 - 100};
        strength += Length(render::CurlNoise(at));
        const auto slope = [&](Vec3 step) { return (render::CurlNoise(at + step) - render::CurlNoise(at - step)) * (0.5f / kNear); };
        sources += std::fabs(slope({kNear, 0, 0}).x + slope({0, kNear, 0}).y + slope({0, 0, kNear}).z);
    }
    if (std::fabs(strength / kPlaces - 1) >= 0.03) std::fprintf(stderr, "mean strength of the curl noise: %f\n", strength / kPlaces);
    CHECK(std::fabs(strength / kPlaces - 1) < 0.03);
    CHECK(sources / kPlaces < 0.02);
}

void TestBirths() {
    // A loop of one second, with a particle of one second: one is always alive, and each is another one.
    render::Effect effect = OneParticle();
    effect.loop = true;
    std::set<uint32_t> identities;
    bool always = true;
    render::Simulation loop(effect, 3);
    for (int i = 0; i < 179; ++i) {
        loop.Step();
        always = always && loop.Alive() == 1;
        for (const render::Particle& particle : loop.Emitters()[0].particles) identities.insert(particle.identity);
    }
    CHECK(always && identities.size() == 3 && !loop.Finished());

    // 50 a second for half a second, 0.2 s after the start.
    effect = OneParticle();
    render::Emitter& emitter = effect.emitters[0];
    emitter.continuous = true;
    emitter.amount = Fixed(50);
    emitter.delay = 0.2;
    emitter.window = 0.5;
    render::Simulation rate(effect);
    while (rate.Steps() < 12) rate.Step();
    CHECK(rate.Alive() == 0);
    while (rate.Steps() < 48) rate.Step();
    const std::vector<render::Particle>& alive = rate.Emitters()[0].particles;
    CHECK(alive.size() == 25);
    bool even = true;
    for (size_t i = 1; i < alive.size(); ++i) even = even && std::fabs(alive[i - 1].age - alive[i].age - 0.02) < 1e-4;
    CHECK(even);

    // A count from 2 to 4 gives each of the three.
    std::set<size_t> counts;
    for (uint32_t seed = 0; seed < 40; ++seed) {
        effect = OneParticle();
        effect.emitters[0].seed = seed;
        effect.emitters[0].amount = {.form = Setting::Form::Random, .from = {2}, .to = {4}, .curve = {}};
        render::Simulation simulation(effect);
        simulation.Step();
        counts.insert(simulation.Alive());
    }
    CHECK((counts == std::set<size_t>{2, 3, 4}));

    // An event comes after the timed part, and the effect ends when its last particle does.
    effect = OneParticle();
    effect.phases.push_back({"hit", 0, 0.5, "landed"});
    effect.emitters[0].phase = 1;
    render::Simulation event(effect);
    while (event.Steps() < 59) event.Step();
    CHECK(event.Alive() == 0 && !event.Finished());
    while (!event.Finished() && event.Steps() < 1000) event.Step();
    CHECK(std::fabs(event.Time() - 2) < 0.02);

    // Phases of one event start together, and the next event waits for the longest of them.
    effect.phases = {{"all", 0, 1, ""}, {"short", 0, 0.5, "landed"}, {"long", 0, 0.8, "landed"}, {"later", 0, 0.5, "gone"}};
    effect.emitters.assign(3, effect.emitters[0]);
    for (size_t i = 0; i < 3; ++i) effect.emitters[i].phase = i + 1;
    std::vector<double> births(3, 0);
    render::Simulation events(effect);
    while (!events.Finished() && events.Steps() < 1000) {
        events.Step();
        for (size_t i = 0; i < 3; ++i) births[i] = births[i] == 0 && !events.Emitters()[i].particles.empty() ? events.Time() : births[i];
    }
    CHECK(std::fabs(births[0] - 1) < 0.02 && births[0] == births[1] && std::fabs(births[2] - 1.8) < 0.02);

    // What is thrown out of the range of the numbers is removed and counted.
    effect = OneParticle({Pushing(Module::Kind::Acceleration, Fixed(1e30f))});
    render::Simulation far(effect);
    far.Step();
    far.Step();
    CHECK(far.Alive() == 0 && far.Lost() == 1);
}

/// What the renderer gets of the particle after a quarter of a second.
render::Recorder Recorded(const render::Effect& effect, int steps = 15) {
    render::Recorder recorder(effect, {10}, {0, -1, 0});
    render::Simulation simulation(effect);
    for (int i = 0; i < steps; ++i) simulation.Step();
    recorder.Take(simulation);
    return recorder;
}

void TestSnapshot() {
    using render::Renderer;
    const auto close = [](const render::Box& box, Vec3 min, Vec3 max) { return Near(box.min, min, 0.01f) && Near(box.max, max, 0.01f); };
    render::Effect effect = OneParticle({Pushing(Module::Kind::Spin, Fixed(360))});
    effect.materials.emplace_back();
    render::Emitter& emitter = effect.emitters[0];
    emitter.renderers.emplace_back().kind = Renderer::Kind::Mesh;

    // A mesh that lies on its side turns around its own up axis: a quarter brings its front to its right.
    emitter.orientation = Fixed(90);
    emitter.rotation = Fixed(45);  // of sprites and decals only
    const render::Axes lying = render::Turn({90, 0, 0});
    const render::GpuParticle mesh = Recorded(effect).particles.at(0);
    CHECK(Near(mesh.axisZ, lying.z, 1e-4f) && Near(mesh.axisX, lying.y, 1e-4f) && Near(mesh.axisY, lying.x * -1, 1e-4f));

    // The box follows the pivot, the stretch and the turn of what is drawn.
    emitter.modules.clear();
    emitter.rotation = Fixed(0);
    emitter.width = Fixed(40);
    Renderer& sprite = emitter.renderers[0] = {};
    sprite.facing = Renderer::Facing::Ground;
    sprite.pivotX = sprite.pivotY = 0;
    CHECK(close(Recorded(effect).snapshots[0].box, {100, 0, 0}, {140, 40, 0}));
    emitter.rotation = Fixed(90);
    CHECK(close(Recorded(effect).snapshots[0].box, {100, -40, 0}, {140, 0, 0}));
    sprite = {.kind = Renderer::Kind::Decal, .depth = 20, .color = {}, .intensity = {}, .radius = {}};
    CHECK(close(Recorded(effect).snapshots[0].box, {80, -20, -20}, {120, 20, 0}));
    emitter.rotation = Fixed(0);
    emitter.velocity = {{false, {1, 0, 0}, 0, Fixed(400)}};
    sprite = {.facing = Renderer::Facing::Velocity, .stretch = 0.5f, .color = {}, .intensity = {}, .radius = {}};
    CHECK(close(Recorded(effect).snapshots[0].box, {60, -20, -20}, {340, 20, 20}));
    sprite = {.color = {}, .intensity = {}, .radius = {}};
    const float corner = std::hypot(20.0f, 20.0f);
    CHECK(close(Recorded(effect, 0 + 1).snapshots[0].box, Vec3{100 + 400 / 60.0f, 0, 0} - Vec3{corner, corner, corner}, Vec3{100 + 400 / 60.0f, 0, 0} + Vec3{corner, corner, corner}));

    // A ribbon with tiles still knows how far along it a place is.
    emitter.continuous = true;
    emitter.amount = Fixed(20);
    emitter.window = 1;
    sprite = {.kind = Renderer::Kind::Ribbon, .tileLength = 30, .color = {}, .intensity = {}, .radius = {}};
    emitter.position = {.form = Setting::Form::Curve, .curve = {render::Curve::Interpolation::Linear, {{0, {0}}, {1, {600}}}}};
    emitter.velocity.clear();
    const std::vector<render::GpuSegment> ribbon = Recorded(effect, 45).segments;
    CHECK(ribbon.size() > 20 && ribbon.front().alongFrom == 0 && ribbon.back().alongTo == 1);
    CHECK(ribbon.front().uFrom < ribbon.back().uTo - 5);
}

constexpr std::string_view kFill = R"(
struct Constants { uint target; uint rounds; };
ConstantBuffer<Constants> c : register(b0);
[numthreads(64, 1, 1)] void Main(uint3 id : SV_DispatchThreadID) {
    RWStructuredBuffer<uint> target = ResourceDescriptorHeap[c.target];
    uint value = id.x;
    for (uint i = 0; i < c.rounds; ++i) value = value * 1664525u + 1013904223u;
    target[id.x & 63] = value;
}
)";

struct FillConstants {
    uint32_t target = 0, rounds = 0;
};

Buffer& FillTarget(Device& device) {
    return device.CreateBuffer("target", 256, 4, BufferUsage::StructuredBuffer | BufferUsage::UnorderedAccess);
}

void TestDifferences() {
    using niagara::Seen;
    const std::vector<double> times{0, 0.5, 1, 1.5};
    const std::vector<Seen> sure{{0, 0}, {0.1, 0.02}, {0.2, 0.04}, {0.05, -0.002}};
    const auto found = [&](const std::vector<std::vector<Seen>>& ours, std::vector<Seen> unreal) { return niagara::Differences(ours, unreal, times); };
    CHECK(found({sure}, sure).empty());
    CHECK(found({sure}, {{0.01, 0.001}, {0.11, 0.018}, {0.19, 0.042}, {0.04, -0.004}}).empty());
    // One frame, and the worst is named.
    auto wrong = found({sure}, {{0, 0}, {0.1, 0.02}, {0.15, 0.04}, {0.02, -0.002}});
    CHECK(wrong.size() == 1 && wrong[0] == "share of the picture that the effect changes: 2 of 4 frames are not ours; at 1.00 s it is 0.1500 in Unreal, and 0.2000 to 0.2000 in our pictures");
    CHECK(found({sure}, {{0, 0}, {0, 0}, {0, 0}, {0, 0}}).size() == 2);
    wrong = found({sure}, {{0, 0}, {0.1, 0.01}, {0.2, 0.02}, {0.05, -0.001}});
    CHECK(wrong.size() == 1 && wrong[0].starts_with("light that the effect adds: 2 of 4"));
    // Where chance alone makes ours differ, Unreal may too; elsewhere it may not.
    const std::vector<std::vector<Seen>> chances{sure, {{0, 0}, {0.1, 0.02}, {0.14, 0.03}, {0.05, -0.002}}};
    CHECK(found(chances, {{0, 0}, {0.1, 0.02}, {0.1, 0.05}, {0.05, -0.002}}).empty());
    CHECK(found(chances, {{0, 0}, {0.04, 0.02}, {0.2, 0.04}, {0.05, -0.002}}).size() == 1);
    // Smoke as grey as what is behind it adds almost no light: 8% of almost nothing would be too strict.
    const std::vector<Seen> grey{{0.1, 0.0002}, {0.2, -0.0001}, {0.2, 0}, {0.1, 0}};
    CHECK(found({grey}, {{0.1, 0.0005}, {0.2, 0.0002}, {0.2, -0.0003}, {0.1, 0}}).empty());
}

void TestShaders(Device& device, const fs::path& folder) {
    const fs::path cache = folder / "cache";
    fs::remove_all(cache);
    const ShaderSource source{"fill.hlsl", kFill, "Main", Stage::Compute};
    Shaders first(cache);
    const std::vector<uint8_t> bytecode = first.Compile(source);
    CHECK(first.GetStats().compiled == 1 && first.GetStats().hits == 0);
    CHECK(first.Compile(source) == bytecode);
    CHECK(first.GetStats().compiled == 1 && first.GetStats().hits == 1);

    // One damaged byte is found, compiled again and repaired.
    CHECK(std::distance(fs::directory_iterator(cache), {}) == 1);
    const fs::path entry = fs::directory_iterator(cache)->path();
    {
        std::fstream file(entry, std::ios::in | std::ios::out | std::ios::binary);
        file.seekg(100);
        const char damaged = static_cast<char>(file.get() ^ 1);
        file.seekp(100);
        file.put(damaged);
    }
    Shaders second(cache);
    CHECK(second.Compile(source) == bytecode);
    CHECK(second.GetStats().corrupt == 1 && second.GetStats().compiled == 1);
    CHECK(second.Compile(source) == bytecode && second.GetStats().hits == 1);

    std::string reason;
    try {
        second.Create(device, {"broken.hlsl", "void Main() { undeclared = 1; }", "Main", Stage::Compute});
    } catch (const GpuError& error) {
        reason = error.kind() + " " + error.what();
    }
    CHECK(reason.starts_with("shader broken.hlsl (Main)"));
    CHECK(reason.find("undeclared") != std::string::npos);
}

void TestDevice(Device& device) {
    Shaders shaders({});
    const auto fill = CreateComputePipeline(device, "fill", shaders.Create(device, {"fill.hlsl", kFill, "Main", Stage::Compute}));
    Buffer& target = FillTarget(device);
    device.Submit([&](Commands& commands) { commands.Dispatch(fill, FillConstants{commands.Write(target), 1}, 1); });
    CHECK(target.state == State::UnorderedAccess);

    CHECK(ErrorKind([&] { device.CreateTexture("too large", 1u << 20, 1, Format::RGBA8Unorm, TextureUsage::CopySrc); }) == "resource");

    // A state change inside a pass is a mistake of the caller, reported and not recorded.
    Texture& color = device.CreateTexture("color", 4, 4, Format::RGBA8Unorm, TextureUsage::RenderTarget | TextureUsage::CopySrc);
    bool refused = false;
    device.Submit([&](Commands& commands) {
        commands.BeginPass({&color, true});
        try {
            commands.Read(target);
        } catch (const std::logic_error&) {
            refused = true;
        }
        commands.EndPass();
    });
    CHECK(refused);
    const std::vector<std::byte> texels = device.Read(color);
    CHECK(texels.size() == 64 && texels[0] == std::byte{0});
}

/// The device is lost afterwards, so this one comes last and has its own. The work lasts about 0.1 s on an
/// RTX 4090: far more than Windows may oversleep (16 ms), far less than its limit for a GPU (2 s).
void TestTimeout() {
    Device device({.timeout = std::chrono::milliseconds(1)});
    Shaders shaders({});
    const auto fill = CreateComputePipeline(device, "fill", shaders.Create(device, {"fill.hlsl", kFill, "Main", Stage::Compute}));
    Buffer& target = FillTarget(device);
    CHECK(ErrorKind([&] {
              device.Submit([&](Commands& commands) { commands.Dispatch(fill, FillConstants{commands.Write(target), 350000}, 60000); });
          }) == "timeout");
}

}  // namespace

/// Of an effect that another test has made, so it must be valid.
render::Effect LoadChecked(const package::Package& package) {
    const package::Validation checked = package::Validate(package.files);
    if (!checked.passed()) throw std::runtime_error("the effect is not valid: " + checked.errors.front().path + " " + checked.errors.front().message);
    return render::Load(checked);
}

/// The light of an effect after `steps` steps, as `SceneRenderer::Draw` gives it, and beside it the number `random` of the
/// first particle of each emitter. `camera` is a file with eye, right, up, forward, tan and size.
int Picture(const fs::path& input, int steps, const fs::path& camera, const fs::path& out) {
    const package::Package package = package::Read(input);
    const render::Effect effect = LoadChecked(package);
    const json::Value text = json::Parse(ReadFile(camera, 4096));
    const auto number = [&](const char* key, size_t i) { return static_cast<float>(json::AsNumber(json::AsArray(json::AsObject(text).at(key)).at(i))); };
    const auto vector = [&](const char* key) { return render::Vec3{number(key, 0), number(key, 1), number(key, 2)}; };
    const render::Camera view{vector("eye"), vector("right"), vector("up"), vector("forward"), number("tan", 0), number("tan", 1)};
    const auto width = static_cast<uint32_t>(number("size", 0)), height = static_cast<uint32_t>(number("size", 1));

    std::vector<render::Picture> pictures;
    std::vector<render::Triangles> meshes;
    std::vector<float> reach;
    for (const render::TextureAsset& texture : effect.textures) pictures.push_back(render::LoadPicture(texture, package.files));
    for (const render::MeshAsset& mesh : effect.meshes) reach.push_back(meshes.emplace_back(render::LoadMesh(mesh, package.files)).reach);
    render::Simulation simulation(effect);
    while (simulation.Steps() < steps) simulation.Step();
    render::Recorder recorder(effect, reach, view.forward);
    recorder.Take(simulation);

    CoreLog log(fs::path(out).replace_extension("log"));
    Device device({});
    Shaders shaders(ExecutableFolder() / "shader-cache");
    render::SceneRenderer renderer(device, shaders, effect, package.files, pictures, meshes, recorder);
    std::vector<std::byte> light;
    const render::Shot shot{0, view, {0, 0, width, height}};
    renderer.Draw(width, height, {&shot, 1}, [&](size_t, const std::vector<std::byte>& drawn) { light = drawn; });
    WriteFile(out, {reinterpret_cast<const char*>(light.data()), light.size()});
    json::Object random;
    for (const render::Draw& draw : recorder.snapshots[0].draws) random[effect.emitters[draw.emitter].id] = double{recorder.particles[draw.firstParticle].random};
    WriteFile(fs::path(out).replace_extension("json"), json::WriteCanonical(json::Value(std::move(random))));
    return 0;
}

/// The particles of each emitter after each of the first `steps` steps.
int Simulate(const fs::path& input, int steps, const fs::path& out) {
    const render::Effect effect = LoadChecked(package::Read(input));
    const auto list = [](render::Vec3 v) { return json::Array{double{v.x}, double{v.y}, double{v.z}}; };
    render::Simulation simulation(effect);
    json::Array all;
    while (simulation.Steps() < steps) {
        simulation.Step();
        json::Object emitters;
        for (size_t e = 0; e < effect.emitters.size(); ++e) {
            json::Array particles;
            for (const render::Particle& p : simulation.Emitters()[e].particles) {
                particles.emplace_back(json::Object{{"number", int64_t{p.number}},
                                                    {"age", p.age},
                                                    {"life", double{p.life}},
                                                    {"position", list(p.position)},
                                                    {"velocity", list(p.velocity)},
                                                    {"size", json::Array{double{p.width * p.sizeFactor}, double{p.height * p.sizeFactor}}},
                                                    {"scale", double{p.scale * p.sizeFactor}},
                                                    {"rotation", double{p.rotation + p.spun}},
                                                    {"orientation", list(p.orientation)},
                                                    {"spun", double{p.spun}},
                                                    {"color", list(p.color * p.colorFactor)},
                                                    {"opacity", double{p.opacity * p.opacityFactor}}});
            }
            emitters[effect.emitters[e].id] = std::move(particles);
        }
        all.emplace_back(std::move(emitters));
    }
    WriteFile(out, json::WriteCanonical(json::Value(std::move(all))));
    return 0;
}

int main(int count, char** arguments) {
    if (count == 5 && std::string_view(arguments[1]) == "simulate") return Simulate(arguments[2], std::atoi(arguments[3]), arguments[4]);
    if (count == 6 && std::string_view(arguments[1]) == "picture") return Picture(arguments[2], std::atoi(arguments[3]), arguments[4], arguments[5]);
    if (count != 2) {
        std::fprintf(stderr, "usage: uzvfx-tests <folder for its files>\n       uzvfx-tests simulate <effect> <steps> <file>\n"
                             "       uzvfx-tests picture <effect> <steps> <camera> <file>\n");
        return 1;
    }
    const fs::path folder = arguments[1];
    fs::create_directories(folder);
    TestXxh64();
    TestSha256();
    TestJson();
    TestSchema();
    TestBlendModes();
    TestPng();
    TestHalf();
    TestModules();
    TestFloor();
    TestCurlNoise();
    TestBirths();
    TestSnapshot();
    TestDifferences();
    TestCore(folder);
    TestLightOfThePreview(folder);
    {
        CoreLog log(folder / "native_tests.log");
        TestLayers();
        CHECK(ErrorKind([] { Device device({.adapter = 99}); }) == "gpu_unavailable");
        {
            Device device({.validation = true});
            TestShaders(device, folder);
            TestDevice(device);
        }
        TestTimeout();
    }
    std::printf("%d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 2;
}
