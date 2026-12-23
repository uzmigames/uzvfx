// Native tests: what the command line cannot reach. `zig build test` runs them beside the program,
// where the runtime DLLs are; files go to the folder given as the only argument.

#include "core/files.h"
#include "core/json.h"
#include "core/sha256.h"
#include "core/xxhash64.h"
#include "gpu/commands.h"
#include "gpu/core_log.h"
#include "gpu/shaders.h"
#include "package/schema.h"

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

int main(int count, char** arguments) {
    if (count != 2) {
        std::fprintf(stderr, "usage: uzvfx-tests <folder for its files>\n");
        return 1;
    }
    const fs::path folder = arguments[1];
    fs::create_directories(folder);
    TestXxh64();
    TestSha256();
    TestJson();
    TestSchema();
    TestBlendModes();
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
