#include "niagara/review.h"

#include "core/files.h"
#include "core/json_access.h"
#include "core/png.h"
#include "render/preview.h"
#include "render/renderer.h"
#include "render/simulation.h"
#include "render/snapshot.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstring>

namespace uzvfx::niagara {

namespace fs = std::filesystem;
using json::Array;
using json::Object;
using render::kSheetCell;
using render::kSheetColumns;
using render::Vec3;

namespace {

constexpr float kPi = render::kPi;
constexpr int64_t kGrace = 30;  ///< Steps after the last particle, for Unreal to notice.
// Measured with tests/fixtures/lit.py, which has no chance in it: at most 5% of the fullest frame, and 1% for the scene.
constexpr double kMargin = 0.08, kSceneMargin = 0.02;
// Below these nobody sees a difference: a few pixels, and a trace of grey.
constexpr Seen kLeastMargin{0.0001, 0.0005};
constexpr float kLeastApart = 30, kMostApart = 330;  ///< Centimetres between five effects that the game camera sees whole.

using Light = std::vector<Vec3>;  ///< One cell of the sheet.

float FromHalf(uint16_t half) {
    const uint32_t exponent = half >> 10 & 31, digits = half & 1023;
    const float value = exponent ? std::ldexp(static_cast<float>(digits + 1024), static_cast<int>(exponent) - 25) : std::ldexp(static_cast<float>(digits), -24);
    return half >> 15 ? -value : value;
}

/// Both are drawn with more pixels, in rows of `kRow`: each of the result is the mean of those drawn for it.
constexpr size_t kDetail = render::SceneRenderer::kDetail, kRow = kSheetCell * kDetail;
static_assert(kDetail == 2, "targets/niagara/scene.py draws twice as many on each side");

template <class Texel>
Light Shrink(Texel&& at) {
    Light out(size_t{kSheetCell} * kSheetCell);
    for (size_t i = 0; i < kRow * kRow; ++i) {
        Vec3& to = out[i / kRow / kDetail * kSheetCell + i % kRow / kDetail];
        to = to + at(i) * (1.0f / (kDetail * kDetail));
    }
    return out;
}

Light LightOf(const std::vector<std::byte>& drawn) {
    return Shrink([&](size_t i) {
        uint16_t texel[3];
        std::memcpy(texel, &drawn[i * 8], sizeof(texel));
        return Vec3{FromHalf(texel[0]), FromHalf(texel[1]), FromHalf(texel[2])};
    });
}

Light Theirs(const fs::path& file) {
    const std::string bytes = ReadFile(file, kRow * kRow * sizeof(Vec3));
    if (bytes.size() != kRow * kRow * sizeof(Vec3)) throw std::runtime_error(Utf8(file) + " is not whole");
    return Shrink([&](size_t i) {
        Vec3 texel;
        std::memcpy(&texel, &bytes[i * sizeof(Vec3)], sizeof(Vec3));
        return texel;
    });
}

/// As `MeasureCS` in shaders/review/post.hlsl, but `alone` has no light of the effect on it.
Seen Measure(const Light& alone, const Light& with) {
    Seen seen;
    const auto screen = [](float v) { return v / (1 + v); };
    for (size_t i = 0; i < with.size(); ++i) {
        const Vec3 a = alone[i], b = with[i], d = b - a;
        if (std::max({std::fabs(screen(b.x) - screen(a.x)), std::fabs(screen(b.y) - screen(a.y)), std::fabs(screen(b.z) - screen(a.z))}) <= 0.01f) continue;
        seen.coverage += 1;
        seen.light += double{d.x} * 0.2126 + double{d.y} * 0.7152 + double{d.z} * 0.0722;
    }
    const auto size = static_cast<double>(with.size());
    return {seen.coverage / size, seen.light / size};
}

/// Mean difference, as a share of the brightness.
double Apart(const Light& a, const Light& b) {
    double apart = 0, whole = 0;
    for (size_t i = 0; i < a.size(); ++i) {
        const Vec3 d = a[i] - b[i];
        apart += std::fabs(d.x) + std::fabs(d.y) + std::fabs(d.z);
        whole += a[i].x + a[i].y + a[i].z;
    }
    return apart / whole;
}

/// How much of what the effect changes is not the same in both: 0 is the same picture, and 1 nowhere the same.
double Elsewhere(const Light& ourScene, const Light& ours, const Light& theirScene, const Light& theirs) {
    double apart = 0, whole = 0;
    const auto screen = [](float v) { return v / (1 + v); };
    for (size_t i = 0; i < ours.size(); ++i) {
        for (float Vec3::*c : {&Vec3::x, &Vec3::y, &Vec3::z}) {
            const float a = screen(ours[i].*c) - screen(ourScene[i].*c), b = screen(theirs[i].*c) - screen(theirScene[i].*c);
            apart += std::fabs(a - b);
            whole += std::fabs(a) + std::fabs(b);
        }
    }
    return whole > 0 ? apart / whole : 0;
}

double Round(double value) { return std::round(value * 1e4) / 1e4; }

/// Unreal's picture has four pixels for each one here. Their light is mixed, as in `ToneMapPS` of shaders/review/post.hlsl.
void Place(const fs::path& file, uint32_t width, uint32_t height, std::vector<std::byte>& sheet, uint32_t row, uint32_t left, uint32_t top) {
    const Png png = DecodePng(ReadFile(file, uint64_t{1} << 28));
    if (png.width != width * 2 || png.height != height * 2 || png.bits != 8 || png.channels < 3) throw std::runtime_error(Utf8(file) + " is not the picture that was asked for");
    std::array<float, 256> light;
    for (size_t i = 0; i < light.size(); ++i) light[i] = std::pow(static_cast<float>(i) / 255, 2.2f);
    const auto at = [&](uint32_t x, uint32_t y, uint32_t c) { return light[static_cast<uint8_t>(png.pixels[(size_t{y} * png.width + x) * png.channels + c])]; };
    for (uint32_t y = 0; y < height; ++y) {
        for (uint32_t x = 0; x < width; ++x) {
            for (uint32_t c = 0; c < 3; ++c) {
                const float sum = at(2 * x, 2 * y, c) + at(2 * x + 1, 2 * y, c) + at(2 * x, 2 * y + 1, c) + at(2 * x + 1, 2 * y + 1, c);
                sheet[(size_t{top + y} * row + left + x) * 3 + c] = static_cast<std::byte>(std::lround(std::pow(sum / 4, 1 / 2.2f) * 255));
            }
        }
    }
}

Array Point(Vec3 v) { return {double{v.x}, double{v.y}, double{v.z}}; }

Object CameraOf(const render::Camera& camera) {
    const double pitch = std::asin(double{camera.forward.z}) * 180 / double{kPi}, yaw = std::atan2(double{camera.forward.y}, double{camera.forward.x}) * 180 / double{kPi};
    return {{"eye", Point(camera.eye)}, {"pitch", pitch}, {"yaw", yaw}, {"fov", 2 * std::atan(double{camera.tanX}) * 180 / double{kPi}}};
}

/// What targets/niagara/scene.py takes, and when.
Object Shots(const render::Effect& effect, const Plan& plan, const Object& report) {
    const Object &steps = json::AsObject(report.at("steps")), &events = json::AsObject(steps.at("events"));
    const Array& moments = json::AsArray(report.at("frames"));
    const auto step = [&](size_t frame) { return json::AsObject(moments.at(frame)).at("step"); };
    Array frames, systems;
    for (size_t i = 0; i < moments.size(); ++i) frames.push_back(step(i));
    const int64_t period = std::llround(effect.duration * render::Simulation::kStepsPerSecond), first = std::get<int64_t>(steps.at("first").data), last = std::get<int64_t>(steps.at("last").data);
    for (const json::Value& system : json::AsArray(plan.document.at("systems"))) {
        const std::string& event = json::AsText(json::AsObject(system).at("event"));
        // A loop goes on until the game ends it; the preview does so where its first event comes.
        const bool ends = effect.loop && event.empty() && !events.empty();
        const json::Value* over = json::Find(json::AsObject(system), "over");
        systems.emplace_back(Object{{"name", json::AsObject(system).at("name")}, {"over", over ? *over : json::Value()}, {"starts", event.empty() ? json::Value(int64_t{0}) : events.at(event)}, {"stops", ends ? json::Value(first + period) : json::Value()}});
    }
    // What the preview sets, by step.
    Object given;
    for (size_t p = 0; p < effect.parameters.size(); ++p) {
        if (effect.parameters[p].preview.keys.empty()) continue;
        Array values;
        for (int64_t i = 0; i <= last + kGrace; ++i) {
            const double clock = static_cast<double>(i) / static_cast<double>(period);
            values.emplace_back(double{effect.Given(p, static_cast<float>(effect.loop ? clock - std::floor(clock) : std::min(clock, 1.0)))[0]});
        }
        given[effect.parameters[p].id] = std::move(values);
    }
    const json::Value* body = json::Find(plan.document, "body");
    const bool endless = effect.loop && events.empty();
    return {{"systems", std::move(systems)},
            {"given", std::move(given)},
            {"body", body ? *body : json::Value()},
            {"frames", std::move(frames)},
            {"peak", step(static_cast<size_t>(std::get<int64_t>(report.at("peak_frame").data)))},
            {"ends", endless ? json::Value() : json::Value(last + kGrace)},
            {"figure", Point(render::FigurePlace(effect.boundsMin))},
            {"close", CameraOf(render::CloseCamera(effect.boundsMin, effect.boundsMax, 1))},
            {"cell", Array{int64_t{kSheetCell}, int64_t{kSheetCell}}},
            {"game", CameraOf(render::GameCamera(float{render::kGameWidth} / render::kGameHeight))},
            {"screen", Array{int64_t{render::kGameWidth}, int64_t{render::kGameHeight}}},
            {"apart", double{std::min(effect.boundsMax.x - effect.boundsMin.x + kLeastApart, kMostApart)}}};
}

}  // namespace

void Ours::Take(uint32_t chance, size_t frame, const std::vector<std::byte>& light) {
    if (frame == 0) {
        scene = LightOf(light);
        return;
    }
    frames.resize(chance + 1);
    Light shrunk = LightOf(light);
    frames[chance].push_back(Measure(scene, shrunk));
    if (chance == 0) drawn.push_back(std::move(shrunk));
}

std::vector<std::string> Differences(const std::vector<std::vector<Seen>>& ours, const std::vector<Seen>& unreal, const std::vector<double>& times) {
    std::vector<std::string> found;
    const auto compare = [&](double Seen::*what, const char* name) {
        double most = 0, worst = 0;
        for (const Seen& seen : ours[0]) most = std::max(most, std::fabs(seen.*what));
        size_t wrong = 0, at = 0;
        double low = 0, high = 0;
        for (size_t i = 0; i < unreal.size(); ++i) {
            double least = ours[0][i].*what, largest = least;
            for (const std::vector<Seen>& chance : ours) {
                least = std::min(least, chance[i].*what);
                largest = std::max(largest, chance[i].*what);
            }
            const double more = largest - least + std::max(kMargin * most, kLeastMargin.*what), value = unreal[i].*what, beyond = std::max(least - more - value, value - largest - more);
            if (beyond <= 0) continue;
            ++wrong;
            if (beyond > worst) worst = beyond, at = i, low = least, high = largest;
        }
        if (wrong == 0) return;
        char text[256];
        std::snprintf(text, sizeof(text), "%s: %zu of %zu frames are not ours; at %.2f s it is %.4f in Unreal, and %.4f to %.4f in our pictures", name, wrong, unreal.size(), times[at],
                      unreal[at].*what, low, high);
        found.emplace_back(text);
    };
    compare(&Seen::coverage, "share of the picture that the effect changes");
    compare(&Seen::light, "light that the effect adds");
    return found;
}

void Review(const render::Effect& effect, const Plan& plan, const package::Files& files, const Destination& destination, const Ours& ours, Object& report, package::Files& pictures) {
    const fs::path folder = fs::absolute(destination.project).parent_path() / "Saved/uzvfx/review";
    MakeFolder(folder);
    const Object answer = Photograph(plan, files, destination, Shots(effect, plan, report), folder);
    auto &errors = std::get<Array>(report.at("errors").data), &warnings = std::get<Array>(report.at("warnings").data);
    const auto add = [](Array& to, const std::string& message) { to.emplace_back(Object{{"file", "Unreal"}, {"path", ""}, {"message", message}}); };
    for (const json::Value& problem : json::AsArray(answer.at("problems"))) add(errors, json::AsText(problem));
    if (!std::get<bool>(answer.at("passed").data)) return;
    for (const json::Value& warning : json::AsArray(answer.at("warnings"))) add(warnings, json::AsText(warning));
    for (const json::Value& system : json::AsArray(answer.at("active"))) add(errors, json::AsText(system) + " is still active half a second after its last particle should be gone");

    const Light scene = Theirs(folder / "alone.bin");
    const double apart = Apart(ours.scene, scene);
    if (apart > kSceneMargin) add(errors, "the scene without the effect is not ours: " + std::to_string(std::lround(apart * 100)) + "% apart. Has the project settings of its own for light or colour?");
    const Array& moments = json::AsArray(report.at("frames"));
    const size_t frames = moments.size();
    std::vector<std::byte> sheet(size_t{kSheetColumns} * kSheetCell * ((frames + kSheetColumns - 1) / kSheetColumns) * kSheetCell * 3);
    std::vector<Seen> unreal;
    std::vector<double> times;
    Array measured;
    for (size_t i = 0; i < frames; ++i) {
        const std::string name = "frame_" + std::to_string(i);
        const Seen& mine = ours.frames[0][i];
        const Light theirs = Theirs(folder / (name + ".bin"));
        const Seen& seen = unreal.emplace_back(Measure(scene, theirs));
        times.push_back(json::AsNumber(json::AsObject(moments[i]).at("time")));
        measured.emplace_back(Object{{"coverage", Array{Round(mine.coverage), Round(seen.coverage)}}, {"light", Array{Round(mine.light), Round(seen.light)}}, {"elsewhere", Round(Elsewhere(ours.scene, ours.drawn[i], scene, theirs))}});
        Place(folder / (name + ".png"), kSheetCell, kSheetCell, sheet, kSheetColumns * kSheetCell, static_cast<uint32_t>(i % kSheetColumns) * kSheetCell, static_cast<uint32_t>(i / kSheetColumns) * kSheetCell);
    }
    for (const std::string& difference : Differences(ours.frames, unreal, times)) add(errors, difference);
    pictures["unreal_sheet.png"] = EncodePng(kSheetColumns * kSheetCell, static_cast<uint32_t>((frames + kSheetColumns - 1) / kSheetColumns) * kSheetCell, 3, sheet);
    for (const char* name : {"game", "row"}) {
        std::vector<std::byte> whole(size_t{render::kGameWidth} * render::kGameHeight * 3);
        Place(folder / (std::string(name) + ".png"), render::kGameWidth, render::kGameHeight, whole, render::kGameWidth, 0, 0);
        pictures["unreal_" + std::string(name) + ".png"] = EncodePng(render::kGameWidth, render::kGameHeight, 3, whole);
    }
    report["unreal"] = Object{{"scene_apart", Round(apart)}, {"ours_and_unreal", std::move(measured)}};
}

}  // namespace uzvfx::niagara
