#include "selftest/selftest.h"

#include "core/xxhash64.h"
#include "gpu/commands.h"
#include "gpu/core_log.h"
#include "gpu/png.h"
#include "gpu/shaders.h"
#include "selftest/scene.h"

#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <optional>

namespace uzvfx::selftest {

using namespace gpu;

namespace {

constexpr char kBlendSource[] = {
#embed "../../shaders/selftest/blend.hlsl"
};

using Color = std::array<float, 4>;

float HalfToFloat(uint16_t half) {
    const int exponent = (half >> 10) & 31;
    const float mantissa = static_cast<float>(half & 1023) / 1024.0f;
    const float value = exponent == 0 ? std::ldexp(mantissa, -14) : std::ldexp(1.0f + mantissa, exponent - 15);
    return (half & 0x8000) ? -value : value;
}

/// The blend modes written as arithmetic, apart from the pipelines that they check.
Color Expected(BlendMode mode, const Color& s, const Color& d) {
    Color out{};
    for (size_t i = 0; i < 3; ++i) {
        switch (mode) {
            case BlendMode::Solid:
            case BlendMode::Masked: out[i] = s[i]; break;
            case BlendMode::Alpha: out[i] = s[i] * s[3] + d[i] * (1 - s[3]); break;
            case BlendMode::Additive: out[i] = s[i] * s[3] + d[i]; break;
            case BlendMode::Cover: out[i] = s[i] + d[i] * (1 - s[3]); break;
            case BlendMode::Distort: out[i] = s[i] + d[i]; break;
        }
    }
    return out;
}

/// Empty when the mode draws what it should, otherwise the difference.
std::string CheckBlend(Device& device, Shaders& shaders, BlendMode mode) {
    const std::string_view hlsl(kBlendSource, sizeof(kBlendSource));
    const auto vertex = shaders.Create(device, {"blend.hlsl", hlsl, "FullVS", Stage::Vertex});
    const auto pixel = shaders.Create(device, {"blend.hlsl", hlsl, "FlatPS", Stage::Pixel});
    DrawPipelineDesc desc;
    desc.name = "blend check";
    desc.vertex = vertex;
    desc.pixel = pixel;
    desc.blend = BlendMode::Solid;
    const auto background = CreateDrawPipeline(device, desc);
    desc.blend = mode;
    const auto layer = CreateDrawPipeline(device, desc);
    Texture& target = device.CreateTexture("blend target", 4, 4, Format::RGBA16Float, TextureUsage::RenderTarget | TextureUsage::CopySrc);
    constexpr Color kSource = {2.0f, 0.5f, 0.125f, 0.25f}, kBehind = {0.25f, 0.5f, 1.0f, 1.0f};
    device.Submit([&](Commands& commands) {
        commands.BeginPass({&target, true});
        commands.Draw(background, kBehind, 3);
        commands.Draw(layer, kSource, 3);
        commands.EndPass();
    });
    const std::vector<std::byte> texels = device.Read(target);
    std::array<uint16_t, 4> half{};
    std::memcpy(half.data(), texels.data(), sizeof(half));
    const Color expected = Expected(mode, kSource, kBehind);
    for (size_t i = 0; i < 3; ++i) {
        const float got = HalfToFloat(half[i]);
        if (std::fabs(got - expected[i]) > 0.001f) {
            return "channel " + std::to_string(i) + " is " + std::to_string(got) + ", expected " + std::to_string(expected[i]);
        }
    }
    return {};
}

class Report {
public:
    void Check(std::string name, const std::string& problem) {
        m_passed = m_passed && problem.empty();
        json::Object check{{"name", std::move(name)}, {"passed", problem.empty()}};
        if (!problem.empty()) check["problem"] = problem;
        m_checks.emplace_back(std::move(check));
    }
    void Time(const char* name, std::chrono::steady_clock::time_point since) {
        const std::chrono::duration<double, std::milli> elapsed = std::chrono::steady_clock::now() - since;
        m_times[name] = std::round(elapsed.count() * 100) / 100;
    }
    json::Object root{{"operation", "selftest"}};

    json::Value Finish() {
        root["passed"] = m_passed;
        root["checks"] = std::move(m_checks);
        root["times_ms"] = std::move(m_times);
        return std::move(root);
    }

private:
    bool m_passed = true;
    json::Array m_checks;
    json::Object m_times;
};

std::string Hex(uint64_t value) {
    char text[20];
    std::snprintf(text, sizeof(text), "%016llx", static_cast<unsigned long long>(value));
    return text;
}

/// Something is on screen, and it moves: the frames are neither flat nor equal.
std::string CheckFrames(const std::vector<std::vector<std::byte>>& frames) {
    for (size_t i = 0; i < frames.size(); ++i) {
        size_t bright = 0;
        for (size_t p = 0; p < frames[i].size(); p += 4) bright += std::to_integer<int>(frames[i][p]) > 200;
        if (bright < 500) return "frame " + std::to_string(i) + " shows no fire (" + std::to_string(bright) + " bright pixels)";
        if (i > 0 && frames[i] == frames[i - 1]) return "frames " + std::to_string(i - 1) + " and " + std::to_string(i) + " are equal";
    }
    return {};
}

}  // namespace

json::Value Run(const Options& options) {
    using Clock = std::chrono::steady_clock;
    Report report;
    if (!options.out.empty()) std::filesystem::create_directories(options.out);
    CoreLog log((options.out.empty() ? ExecutableFolder() : options.out) / "selftest.log");
    try {
        const auto start = Clock::now();
        std::optional<Device> device;
        device.emplace(DeviceOptions{.validation = options.validate});
        report.Time("device", start);
        report.root["adapter"] = device->AdapterName();
        report.Check("device", {});

        Shaders shaders(options.cache ? ExecutableFolder() / "shader-cache" : std::filesystem::path());
        auto stage = Clock::now();
        for (const BlendMode mode : kBlendModes) {
            report.Check("blend " + std::string(BlendModeName(mode)), CheckBlend(*device, shaders, mode));
        }
        report.Time("blend_modes", stage);

        stage = Clock::now();
        const std::vector<std::vector<std::byte>> frames = DrawScene(*device, shaders);
        report.Time("scene", stage);
        report.Check("scene", CheckFrames(frames));
        json::Array hashes;
        for (size_t i = 0; i < frames.size(); ++i) {
            hashes.emplace_back(Hex(Xxh64(frames[i])));
            if (!options.out.empty()) WritePng(options.out / ("frame_" + std::to_string(i) + ".png"), kSceneSize, kSceneSize, frames[i]);
        }
        report.root["frames_xxh64"] = std::move(hashes);
        report.root["shaders"] = json::Object{{"cached", static_cast<int64_t>(shaders.GetStats().hits)},
                                              {"compiled", static_cast<int64_t>(shaders.GetStats().compiled)}};
        device.reset();
        report.Time("total", start);
    } catch (const GpuError& error) {
        std::string reason = error.kind() + ": " + error.what();
        for (const std::string& line : log.Warnings()) reason += "\n" + line;
        report.Check("gpu", reason);
    }
    if (options.validate) {
        const std::vector<std::string> messages = log.ValidationMessages();
        report.Check("debug layer", messages.empty() ? std::string() : std::to_string(messages.size()) + " messages, first: " + messages.front());
    }
    return report.Finish();
}

}  // namespace uzvfx::selftest
