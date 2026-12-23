#include "render/preview.h"

#include "core/files.h"
#include "core/png.h"
#include "gpu/core_log.h"
#include "render/renderer.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <future>

namespace uzvfx::render {

using namespace gpu;
using json::Array;
using json::Object;

namespace {

constexpr uint32_t kColumns = 4, kFrames = 16, kCell = 384;
constexpr uint32_t kPoster = 1024, kGameWidth = 1280, kGameHeight = 720;
constexpr uint32_t kPartColumns = 6, kPartCell = 256;
constexpr uint32_t kMostPartRows = 16384 / kPartCell;  // the largest texture of DX12
/// Particles times steps, where a birth counts as ten: about ten seconds of work.
constexpr double kMostWork = 20'000'000;
constexpr double kMostParticles = 100'000;
constexpr uint64_t kMostTextureBytes = uint64_t{2} << 30;
constexpr size_t kMostVertices = 4'000'000;

double Round(double value, int digits) {
    const double scale = std::pow(10, digits);
    return std::round(value * scale) / scale;
}

Array Point(Vec3 v) { return {Round(v.x, 1), Round(v.y, 1), Round(v.z, 1)}; }

/// Letters of 3 x 5 dots; each octal digit is a row.
uint32_t Glyph(char c) {
    static constexpr uint32_t kDigits[10] = {075557, 026227, 071747, 071317, 055711, 074717, 074757, 071111, 075757, 075717};
    static constexpr uint32_t kLetters[26] = {025755, 065656, 034443, 065556, 074647, 074644, 034553, 055755, 072227, 011152, 055655, 044447, 057755,
                                              065555, 025552, 065644, 025573, 065655, 034216, 072222, 055557, 055552, 055775, 055255, 055222, 071247};
    if (c >= '0' && c <= '9') return kDigits[c - '0'];
    if (c >= 'a' && c <= 'z') return kLetters[c - 'a'];
    return c == '.' ? 02 : c == '_' ? 07 : c == '-' ? 0700 : 0;
}

/// Writes in white over a dark edge, so that it reads on any floor.
void Write(Drawing& drawing, uint32_t left, uint32_t top, std::string_view text, uint32_t size) {
    const auto dot = [&](uint32_t x, uint32_t y, uint32_t extent, uint8_t value) {
        for (uint32_t j = y; j < std::min(y + extent, drawing.height); ++j) {
            for (uint32_t i = x; i < std::min(x + extent, drawing.width); ++i) {
                for (size_t c = 0; c < 3; ++c) drawing.rgba[(size_t{j} * drawing.width + i) * 4 + c] = std::byte{value};
            }
        }
    };
    for (const bool edge : {true, false}) {
        for (size_t n = 0; n < text.size(); ++n) {
            const uint32_t glyph = Glyph(text[n]);
            for (uint32_t bit = 0; bit < 15; ++bit) {
                if (!(glyph >> (14 - bit) & 1)) continue;
                const uint32_t x = left + (static_cast<uint32_t>(n) * 4 + bit % 3) * size, y = top + bit / 3 * size;
                if (edge) dot(x - 1, y - 1, size + 2, 16);
                else dot(x, y, size, 235);
            }
        }
    }
}

std::string ToPng(const Drawing& drawing) {
    std::vector<std::byte> rgb(size_t{drawing.width} * drawing.height * 3);
    for (size_t i = 0; i < rgb.size() / 3; ++i) std::copy_n(&drawing.rgba[i * 4], 3, &rgb[i * 3]);
    return EncodePng(drawing.width, drawing.height, 3, rgb);
}

/// What happens when, in steps of the simulation, and what one run through it shows.
struct Course {
    int64_t cycles = 1;
    int64_t first = 0, last = 0;  ///< The part to show.
    Box box;
    size_t most = 0, lost = 0;
    std::string problem;  ///< Why it cannot be drawn.
};

Course RunThrough(const Effect& effect, int64_t particles, const std::vector<float>& reach) {
    Course course;
    double life = 0;
    for (const Emitter& emitter : effect.emitters) life = std::max(life, double{emitter.life.Largest()});
    const auto steps = [](double seconds) { return static_cast<int64_t>(std::llround(std::min(seconds, 1e12) * Simulation::kStepsPerSecond)); };
    const double wait = effect.loop ? std::ceil(life / effect.duration) * effect.duration : 0;
    double whole = wait + effect.duration + (effect.loop ? 0 : life);
    for (const Phase& phase : effect.phases) whole += phase.event.empty() ? 0 : phase.duration + life;
    double alive = std::max(1.0, static_cast<double>(particles)), births = 0;
    for (const Emitter& emitter : effect.emitters) {
        const double amount = emitter.amount.Largest(), own = emitter.life.Largest();
        if (emitter.continuous) alive += amount * (std::max(own, Simulation::kShortestLife) - own);
        const bool timed = effect.phases[emitter.phase].event.empty();
        births += amount * (emitter.continuous ? emitter.window : 1) * (timed ? wait / effect.duration + 1 : 1);
    }
    if (!(alive <= kMostParticles && alive * whole * Simulation::kStepsPerSecond + births * 10 <= kMostWork)) {
        char text[160];
        std::snprintf(text, sizeof(text), "is too much to simulate: up to %.0f particles at once and %.3g births, for %.0f s", alive, births, whole);
        course.problem = text;
        return course;
    }
    // A loop is shown once all its particles have been replaced, as the game sees it.
    course.cycles = static_cast<int64_t>(std::llround(wait / effect.duration)) + 1;
    course.first = steps(wait);
    course.last = steps(wait + effect.duration);
    Simulation simulation(effect, course.cycles);
    const bool events = std::any_of(effect.phases.begin(), effect.phases.end(), [](const Phase& phase) { return !phase.event.empty(); });
    const bool endless = effect.loop && !events;
    while (endless ? simulation.Steps() < course.last : !simulation.Finished()) {
        simulation.Step();
        course.box.Add(Extent(effect, simulation, reach));
        course.most = std::max(course.most, simulation.Alive());
    }
    course.last = simulation.Steps();
    course.lost = simulation.Lost();
    return course;
}

Object ToJson(const Measurement& measurement) {
    return {{"coverage", Round(measurement.coverage, 4)}, {"light", Round(measurement.light, 3)}, {"peak", Round(measurement.peak, 2)},
            {"overdraw", Round(measurement.overdraw, 2)}, {"most_overdraw", Round(measurement.mostOverdraw, 0)}};
}

Object Finding(std::string file, std::string path, std::string message) {
    return {{"file", std::move(file)}, {"path", std::move(path)}, {"message", std::move(message)}};
}

/// "flame_body" from "layer.flame_body".
std::string ShortName(const std::string& id) { return id.starts_with("layer.") ? id.substr(6) : id; }

class Previewer {
public:
    Previewer(const package::Package& package, const package::Validation& checked, const PreviewOptions& options)
        : m_files(package.files), m_checked(checked), m_options(options), m_effect(Load(checked)) {}

    /// Fills `report`, and `errors` and `warnings` in it.
    void Run(Object& report, Object& times) {
        const auto start = Clock::now();
        std::vector<Picture> pictures;
        std::vector<Triangles> meshes;
        std::vector<float> reach;
        uint64_t bytes = 0;
        for (const TextureAsset& texture : m_effect.textures) {
            bytes += MemoryOf(texture, m_files);
            if (bytes > kMostTextureBytes) throw package::PackageError(texture.file, "brings the textures above " + std::to_string(kMostTextureBytes >> 30) + " GiB of memory");
        }
        for (const TextureAsset& texture : m_effect.textures) pictures.push_back(LoadPicture(texture, m_files));
        size_t vertices = 0;
        for (const MeshAsset& mesh : m_effect.meshes) {
            const Triangles& added = meshes.emplace_back(LoadMesh(mesh, m_files));
            reach.push_back(added.reach);
            vertices += std::max(added.vertices.size(), added.indices.size() / 3);
            if (vertices > kMostVertices) throw package::PackageError(mesh.file, "brings the meshes above " + std::to_string(kMostVertices / 1'000'000) + " million vertices");
        }
        Time(times, "assets", start);

        auto stage = Clock::now();
        const Course course = RunThrough(m_effect, m_checked.particles, reach);
        if (!course.problem.empty()) throw package::PackageError("effect.json", course.problem);
        const Camera close = CloseCamera(m_effect.boundsMin, m_effect.boundsMax, 1);
        Recorder recorder(m_effect, reach, close.forward);
        Record(course, recorder);
        Time(times, "simulation", stage);

        stage = Clock::now();
        Device device({.validation = m_options.validate});
        report["adapter"] = device.AdapterName();
        Time(times, "device", stage);
        stage = Clock::now();
        Shaders shaders(ExecutableFolder() / "shader-cache");
        SceneRenderer renderer(device, shaders, m_effect, m_files, pictures, meshes, recorder);
        Time(times, "shaders", stage);
        report["shaders"] = Object{{"cached", int64_t{shaders.GetStats().hits}}, {"compiled", int64_t{shaders.GetStats().compiled}}};

        stage = Clock::now();
        const size_t frames = recorder.snapshots.size();
        std::vector<Shot> shots;
        for (uint32_t i = 0; i < frames; ++i) shots.push_back({i, close, {i % kColumns * kCell, i / kColumns * kCell, kCell, kCell}});
        const auto rows = static_cast<uint32_t>((frames + kColumns - 1) / kColumns);
        Drawing sheet = renderer.Draw(kColumns * kCell, rows * kCell, shots);
        size_t peak = 0;
        const auto energy = [&](size_t i) { return sheet.measurements[i].coverage * std::fabs(sheet.measurements[i].light); };
        for (size_t i = 1; i < frames; ++i) peak = energy(i) > energy(peak) ? i : peak;
        const Shot poster{peak, close, {0, 0, kPoster, kPoster}}, game{peak, GameCamera(float{kGameWidth} / kGameHeight), {0, 0, kGameWidth, kGameHeight}};
        std::map<std::string, Drawing> drawings;
        drawings["poster.png"] = renderer.Draw(kPoster, kPoster, {&poster, 1});
        drawings["game.png"] = renderer.Draw(kGameWidth, kGameHeight, {&game, 1});
        if (m_options.breakdown) drawings["breakdown.png"] = TakeApart(renderer, peak, close, report);
        Time(times, "drawing", stage);

        Array moments;
        for (size_t i = 0; i < frames; ++i) {
            const Snapshot& snapshot = recorder.snapshots[i];
            Object moment = ToJson(sheet.measurements[i]);
            const double time = snapshot.time - static_cast<double>(course.first) / Simulation::kStepsPerSecond;
            moment["time"] = Round(time, 3);
            moment["particles"] = static_cast<int64_t>(snapshot.alive);
            if (!snapshot.box.IsEmpty()) moment["bounds"] = Object{{"min", Point(snapshot.box.min)}, {"max", Point(snapshot.box.max)}};
            moments.emplace_back(std::move(moment));
            char label[32];
            std::snprintf(label, sizeof(label), "%.2f s", time);
            Write(sheet, shots[i].area.x + 8, shots[i].area.y + 8, label, 3);
        }
        drawings["sheet.png"] = std::move(sheet);
        report["frames"] = std::move(moments);
        report["peak_frame"] = static_cast<int64_t>(peak);
        report["seconds"] = Round(static_cast<double>(course.last - course.first) / Simulation::kStepsPerSecond, 3);
        report["particles_at_most"] = static_cast<int64_t>(course.most);
        report["camera"] = Object{{"eye", Point(close.eye)}, {"pitch", -45}, {"yaw", -90}, {"vertical_field_of_view", 40}};
        CheckBounds(course, report);

        stage = Clock::now();
        std::map<std::string, std::future<std::string>> files;
        for (const auto& [name, drawing] : drawings) files[name] = std::async(std::launch::async, [&drawing] { return ToPng(drawing); });
        Array written;
        for (auto& [name, file] : files) {
            WriteFile(m_options.out / name, file.get());
            written.emplace_back(name);
        }
        report["files"] = std::move(written);
        Time(times, "files", stage);
        Time(times, "total", start);
    }

private:
    using Clock = std::chrono::steady_clock;
    static void Time(Object& times, const char* name, Clock::time_point since) {
        times[name] = Round(std::chrono::duration<double, std::milli>(Clock::now() - since).count(), 1);
    }

    void Record(const Course& course, Recorder& recorder) const {
        const int64_t length = std::max<int64_t>(course.last - course.first, 1), frames = std::min<int64_t>(kFrames, length);
        // A loop starts at its first moment; the rest shows the middle of each part, so that no frame is empty.
        const double shift = m_effect.loop ? 0 : 0.5;
        Simulation simulation(m_effect, course.cycles);
        for (int64_t i = 0; i < frames; ++i) {
            const auto step = course.first + std::max<int64_t>(m_effect.loop ? 0 : 1, std::llround((static_cast<double>(i) + shift) * static_cast<double>(length) / static_cast<double>(frames)));
            while (simulation.Steps() < step) simulation.Step();
            recorder.Take(simulation);
        }
    }

    /// The moment with everything, with one emitter alone or missing, and with one layer of a material missing.
    Drawing TakeApart(SceneRenderer& renderer, size_t peak, const Camera& camera, Object& report) const {
        std::vector<Shot> shots;
        std::vector<std::string> names;
        const auto add = [&](std::string name) -> Shot& {
            names.push_back(std::move(name));
            return shots.emplace_back(Shot{peak, camera, {}});
        };
        add("everything");
        for (size_t i = 0; i < m_effect.emitters.size(); ++i) add("only " + m_effect.emitters[i].id).emitters = 1u << i;
        for (size_t i = 0; i < m_effect.emitters.size(); ++i) add("no " + m_effect.emitters[i].id).emitters = ~(1u << i);
        for (size_t m = 0; m < m_effect.materials.size(); ++m) {
            uint32_t users = 0;
            for (size_t i = 0; i < m_effect.emitters.size(); ++i) {
                for (const Renderer& used : m_effect.emitters[i].renderers) users |= used.kind != Renderer::Kind::Light && used.material == m ? 1u << i : 0;
            }
            if (users == 0) continue;
            const Material& material = m_effect.materials[m];
            Shot& whole = add("material " + material.id);
            whole.emitters = users;
            whole.material = m;
            for (size_t layer = 0; layer < material.layers.size(); ++layer) {
                Shot& shot = add(material.id + " no " + ShortName(material.layers[layer].id));
                shot.emitters = users;
                shot.material = m;
                shot.layers = ~(1u << layer);
            }
        }
        const auto count = static_cast<uint32_t>(shots.size()), columns = std::max(kPartColumns, (count + kMostPartRows - 1) / kMostPartRows);
        for (uint32_t i = 0; i < count; ++i) shots[i].area = {i % columns * kPartCell, i / columns * kPartCell, kPartCell, kPartCell};
        Drawing drawing = renderer.Draw(columns * kPartCell, (count + columns - 1) / columns * kPartCell, shots);
        Array parts;
        for (size_t i = 0; i < shots.size(); ++i) {
            Object part = ToJson(drawing.measurements[i]);
            part["shows"] = names[i];
            parts.emplace_back(std::move(part));
            Write(drawing, shots[i].area.x + 6, shots[i].area.y + 6, names[i], 2);
        }
        report["breakdown"] = std::move(parts);
        return drawing;
    }

    void CheckBounds(const Course& course, Object& report) const {
        Object bounds{{"declared", Object{{"min", Point(m_effect.boundsMin)}, {"max", Point(m_effect.boundsMax)}}}};
        auto& warnings = std::get<Array>(report.at("warnings").data);
        if (course.box.IsEmpty()) {
            warnings.emplace_back(Finding("effect.json", "/emitters", "nothing with a surface is ever drawn"));
        } else {
            const Vec3 a = course.box.min, b = course.box.max, low = m_effect.boundsMin, high = m_effect.boundsMax;
            bounds["measured"] = Object{{"min", Point(a)}, {"max", Point(b)}};
            if (a.x < low.x || a.y < low.y || a.z < low.z || b.x > high.x || b.y > high.y || b.z > high.z) {
                warnings.emplace_back(Finding("effect.json", "/bounds", "particles leave the box; an engine may stop drawing the effect while it is still seen"));
            }
        }
        if (course.lost > 0) warnings.emplace_back(Finding("effect.json", "/emitters", std::to_string(course.lost) + " particles were thrown out of range by a force"));
        report["bounds"] = std::move(bounds);
    }

    const package::Files& m_files;
    const package::Validation& m_checked;
    const PreviewOptions& m_options;
    Effect m_effect;
};

}  // namespace

Outcome Preview(const package::Package& package, const package::Validation& checked, const PreviewOptions& options) {
    Outcome outcome;
    outcome.report["errors"] = Array{};
    Array warnings;
    for (const package::Finding& warning : checked.warnings) warnings.emplace_back(Finding(warning.file, warning.path, warning.message));
    outcome.report["warnings"] = std::move(warnings);
    MakeFolder(options.out);
    std::error_code ignored;
    // Of an earlier run: if this one fails, they must not look like its result.
    for (const char* name : {"poster.png", "sheet.png", "game.png", "breakdown.png"}) std::filesystem::remove(options.out / name, ignored);
    CoreLog log(options.out / "preview.log");
    Object times;
    const auto fail = [&](Object finding) {
        outcome.passed = false;
        std::get<Array>(outcome.report.at("errors").data).emplace_back(std::move(finding));
    };
    try {
        Previewer(package, checked, options).Run(outcome.report, times);
    } catch (const package::PackageError& error) {
        fail(Finding(error.file(), "", error.what()));
    } catch (const GpuError& error) {
        std::string reason = error.kind() + ": " + error.what();
        for (const std::string& line : log.Warnings()) reason += "\n" + line;
        fail(Finding("", "", reason));
    }
    if (options.validate) {
        const std::vector<std::string> messages = log.ValidationMessages();
        if (!messages.empty()) fail(Finding("", "", std::to_string(messages.size()) + " messages of the debug layer, first: " + messages.front()));
    }
    // The file has only what depends on the effect; the times and the machine are for the caller.
    Object file = outcome.report;
    file.erase("adapter");
    file.erase("shaders");
    WriteFile(options.out / "report.json", json::WriteReadable(std::move(file)));
    outcome.report["times_ms"] = std::move(times);
    return outcome;
}

}  // namespace uzvfx::render
