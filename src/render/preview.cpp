#include "render/preview.h"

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

constexpr uint32_t kFrames = 16;
constexpr uint32_t kPoster = 1024;
constexpr uint32_t kPartColumns = 6, kPartCell = 256;
constexpr uint32_t kMostPartRows = 16384 / kPartCell;  // the largest texture of DX12
// What `judge` looks at, and what it allows (docs/analysis/uzvfx-foundation/08-quality-gates.md, gate 3).
constexpr uint32_t kMomentColumns = 32, kMomentCell = 128;
constexpr int64_t kMostMoments = 480;
constexpr size_t kLooksPerEmitter = 8, kPairsPerEmitter = 24;
constexpr double kLeastSeen = 0.0001;  ///< Share of the picture, which is as large as the bounds.
constexpr double kMostTail = 2;        ///< Seconds that something may live after the last phase.
constexpr double kMostJump = 0.25;     ///< Share of an emitter that may change in one step where a loop starts again.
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
    double tail = 0;      ///< Seconds from the end of the last phase to that of the last particle.
    Object events;        ///< The step at which each happens.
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
    course.tail = endless ? 0 : simulation.Time() - simulation.End();
    for (size_t i = 0; i < effect.phases.size(); ++i) {
        if (const std::string& event = effect.phases[i].event; !event.empty()) course.events[event] = steps(simulation.EventStart(i));
    }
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
    void Run(Object& report, Object& times, package::Files& out) {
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
        Record(m_effect, course, recorder);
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
        for (uint32_t i = 0; i < frames; ++i) shots.push_back({i, close, {i % kSheetColumns * kSheetCell, i / kSheetColumns * kSheetCell, kSheetCell, kSheetCell}});
        const auto rows = static_cast<uint32_t>((frames + kSheetColumns - 1) / kSheetColumns);
        Drawing sheet = renderer.Draw(kSheetColumns * kSheetCell, rows * kSheetCell, shots);
        size_t peak = 0;
        const auto energy = [&](size_t i) { return sheet.measurements[i].coverage * std::fabs(sheet.measurements[i].light); };
        for (size_t i = 1; i < frames; ++i) peak = energy(i) > energy(peak) ? i : peak;
        const Shot poster{peak, close, {0, 0, kPoster, kPoster}}, game{peak, GameCamera(float{kGameWidth} / kGameHeight), {0, 0, kGameWidth, kGameHeight}};
        std::map<std::string, Drawing> drawings;
        drawings["poster.png"] = renderer.Draw(kPoster, kPoster, {&poster, 1});
        drawings["game.png"] = renderer.Draw(kGameWidth, kGameHeight, {&game, 1});
        if (m_options.light) {
            // One drawing for all, one shot over the other: each drawing keeps its picture until the device goes.
            const Area cell{0, 0, kSheetCell, kSheetCell};
            std::vector<Shot> taken{{0, close, cell, 0}};
            for (size_t i = 0; i < frames; ++i) taken.push_back({i, close, cell});
            renderer.Draw(kSheetCell, kSheetCell, taken, [&](size_t shot, const std::vector<std::byte>& light) { m_options.light(0, shot, light); });

            Recorder again(m_effect, reach, close.forward);
            for (uint32_t chance = 1; chance <= kChances; ++chance) {
                Effect other = m_effect;
                for (Emitter& emitter : other.emitters) emitter.seed = Mix(emitter.seed, chance);
                Record(other, course, again);
            }
            taken.clear();
            for (size_t i = 0; i < kChances * frames; ++i) taken.push_back({i, close, cell});
            SceneRenderer drawn(device, shaders, m_effect, m_files, pictures, meshes, again);
            drawn.Draw(kSheetCell, kSheetCell, taken, [&](size_t shot, const std::vector<std::byte>& light) { m_options.light(static_cast<uint32_t>(shot / frames) + 1, shot % frames + 1, light); });
        }
        if (m_options.judge) Judge(device, shaders, pictures, meshes, reach, course, close, report);
        if (m_options.breakdown) drawings["breakdown.png"] = TakeApart(renderer, peak, close, report);
        Time(times, "drawing", stage);

        Array moments;
        for (size_t i = 0; i < frames; ++i) {
            const Snapshot& snapshot = recorder.snapshots[i];
            Object moment = ToJson(sheet.measurements[i]);
            const double time = snapshot.time - static_cast<double>(course.first) / Simulation::kStepsPerSecond;
            moment["time"] = Round(time, 3);
            moment["step"] = static_cast<int64_t>(std::llround(snapshot.time * Simulation::kStepsPerSecond));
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
        report["steps"] = Object{{"first", course.first}, {"last", course.last}, {"events", course.events}};
        report["seconds"] = Round(static_cast<double>(course.last - course.first) / Simulation::kStepsPerSecond, 3);
        report["particles_at_most"] = static_cast<int64_t>(course.most);
        report["camera"] = Object{{"eye", Point(close.eye)}, {"pitch", -45}, {"yaw", -90}, {"vertical_field_of_view", 40}};
        CheckBounds(course, report);

        stage = Clock::now();
        std::map<std::string, std::future<std::string>> files;
        for (const auto& [name, drawing] : drawings) files[name] = std::async(std::launch::async, [&drawing] { return ToPng(drawing); });
        Array written;
        for (auto& [name, file] : files) {
            out[name] = file.get();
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

    /// `effect` is this one, or a copy with other random numbers.
    void Record(const Effect& effect, const Course& course, Recorder& recorder) const {
        const int64_t length = std::max<int64_t>(course.last - course.first, 1), frames = std::min<int64_t>(kFrames, length);
        // A loop starts at its first moment; the rest shows the middle of each part, so that no frame is empty.
        const double shift = m_effect.loop ? 0 : 0.5;
        Simulation simulation(effect, course.cycles);
        for (int64_t i = 0; i < frames; ++i) {
            const auto step = course.first + std::max<int64_t>(m_effect.loop ? 0 : 1, std::llround((static_cast<double>(i) + shift) * static_cast<double>(length) / static_cast<double>(frames)));
            while (simulation.Steps() < step) simulation.Step();
            recorder.Take(simulation);
        }
    }

    /// One run, or one period of a loop with the step into the next one. Of a long one only pairs of neighbours, because
    /// nothing else shows a jump.
    void Judge(Device& device, Shaders& shaders, const std::vector<Picture>& pictures, const std::vector<Triangles>& meshes, const std::vector<float>& reach, const Course& course, const Camera& camera,
               Object& report) const {
        const int64_t first = m_effect.loop ? course.first : 0;
        const int64_t last = m_effect.loop ? first + std::llround(m_effect.duration * Simulation::kStepsPerSecond) : course.last;
        const int64_t apart = std::max<int64_t>(1, (last - first + kMostMoments - 1) / kMostMoments);
        Recorder recorder(m_effect, reach, camera.forward);
        Simulation simulation(m_effect, course.cycles + 1);
        std::vector<std::vector<Presence>> present(m_effect.emitters.size());
        std::vector<bool> follows;  // the moment before is the step before
        while (simulation.Steps() < last) {
            simulation.Step();
            const int64_t left = last - simulation.Steps();
            if (simulation.Steps() < first || left % apart > 1) continue;
            follows.push_back(!follows.empty() && (apart == 1 || left % apart == 0));
            recorder.Take(simulation);
            for (size_t e = 0; e < present.size(); ++e) present[e].push_back(PresenceOf(simulation.Emitters()[e].particles));
        }
        const size_t moments = recorder.snapshots.size();

        std::vector<Shot> shots;
        for (size_t i = 0; i < moments; ++i) shots.push_back({i, camera, {}});
        const size_t nothing = shots.size();
        shots.push_back({0, camera, {}, 0});
        std::vector<Looks> looks;
        for (size_t e = 0; e < present.size(); ++e) looks.push_back(LooksAt(e, present[e], follows, camera, shots));
        const auto count = static_cast<uint32_t>(shots.size());
        for (uint32_t i = 0; i < count; ++i) shots[i].area = {i % kMomentColumns * kMomentCell, i / kMomentColumns * kMomentCell, kMomentCell, kMomentCell};
        SceneRenderer renderer(device, shaders, m_effect, m_files, pictures, meshes, recorder);
        const Drawing drawing = renderer.Draw(kMomentColumns * kMomentCell, (count + kMomentColumns - 1) / kMomentColumns * kMomentCell, shots);

        auto &errors = std::get<Array>(report.at("errors").data), &warnings = std::get<Array>(report.at("warnings").data);
        const auto seen = [&](size_t i) { return drawing.measurements[i].coverage; };
        const auto time = [&](size_t i) { return Round(recorder.snapshots[i].time - static_cast<double>(first) / Simulation::kStepsPerSecond, 3); };
        Object movement;
        size_t begin = moments, end = 0, peak = 0;
        for (size_t i = 0; i < moments; ++i) {
            if (seen(i) < kLeastSeen) continue;
            begin = std::min(begin, i);
            end = i;
            if (seen(i) > seen(peak)) peak = i;
        }
        if (begin < moments) {
            movement = {{"first_seen", time(begin)}, {"most_seen", time(peak)}, {"last_seen", time(end)}, {"most_coverage", Round(seen(peak), 4)}};
        } else if (recorder.lights.empty() || !course.box.IsEmpty()) {  // what a light does to the floor is not counted
            errors.emplace_back(Finding("effect.json", "/emitters", "it is never seen: in no step does it change the picture"));
        }
        movement["tail"] = Round(course.tail, 3);
        if (course.tail > kMostTail) {
            char text[160];
            std::snprintf(text, sizeof(text), "particles live for %.1f s after the last phase, and %.0f s are allowed; what is meant to stay needs a phase", course.tail, kMostTail);
            errors.emplace_back(Finding("effect.json", "/phases", text));
        }
        for (size_t e = 0; e < looks.size(); ++e) {
            const Emitter& emitter = m_effect.emitters[e];
            const std::string path = "/emitters/" + std::to_string(e);
            const bool light = std::all_of(emitter.renderers.begin(), emitter.renderers.end(), [](const Renderer& renderer) { return renderer.kind == Renderer::Kind::Light; });
            double coverage = 0, whole = 0;
            for (size_t i = looks[e].first; i < looks[e].pairs; ++i) {
                coverage = std::max(coverage, seen(i));
                whole = std::max(whole, Change(drawing, i, nothing));
            }
            if (coverage == 0 && !light) warnings.emplace_back(Finding("effect.json", path, "'" + emitter.id + "' alone is never seen"));
            if (!m_effect.loop || whole == 0) continue;
            // A jump at the seam is wrong when the rest of the loop has none like it: then it is no rhythm.
            const double seam = Change(drawing, looks[e].end - 2, looks[e].end - 1) / whole;
            int alike = 0;
            for (size_t i = looks[e].pairs; i + 2 < looks[e].end; i += 2) alike += Change(drawing, i, i + 1) / whole > seam / 2;
            if (seam > kMostJump && alike <= 1) {
                char text[160];
                std::snprintf(text, sizeof(text), "' jumps where the loop starts again: %.0f%% of what it shows changes in one step", seam * 100);
                errors.emplace_back(Finding("effect.json", path, "'" + emitter.id + text));
            }
        }
        report["movement"] = std::move(movement);
    }

    /// Who of an emitter is there: the number of them, and a mark that changes with every birth and death.
    struct Presence {
        size_t alive = 0;
        uint64_t mark = 0;
    };
    static Presence PresenceOf(const std::vector<Particle>& particles) {
        Presence presence{particles.size(), 0};
        for (const Particle& particle : particles) presence.mark += particle.identity * uint64_t{0x9E3779B97F4A7C15};
        return presence;
    }

    /// The shots with one emitter alone: from `first` single moments, from `pairs` two and two neighbours, the seam of the loop last.
    struct Looks {
        size_t first = 0, pairs = 0, end = 0;
    };
    Looks LooksAt(size_t emitter, const std::vector<Presence>& present, const std::vector<bool>& follows, const Camera& camera, std::vector<Shot>& shots) const {
        Looks looks{shots.size(), 0, 0};
        const auto add = [&](size_t moment) { shots.push_back({moment, camera, {}, 1u << emitter}); };
        const auto some = [](const std::vector<size_t>& of, size_t most, const auto& take) {
            const size_t count = std::min(most, of.size());
            for (size_t i = 0; i < count; ++i) take(of[(2 * i + 1) * of.size() / (2 * count)]);
        };
        std::vector<size_t> there, changed;
        for (size_t i = 0; i < present.size(); ++i) {
            if (present[i].alive > 0) there.push_back(i);
            if (i + 1 < present.size() && follows[i] && present[i].mark != present[i - 1].mark) changed.push_back(i);
        }
        some(there, kLooksPerEmitter, add);
        looks.pairs = shots.size();
        if (m_effect.loop) {
            const auto pair = [&](size_t i) {
                add(i - 1);
                add(i);
            };
            some(changed, kPairsPerEmitter, pair);
            pair(present.size() - 1);
        }
        looks.end = shots.size();
        return looks;
    }

    /// How much two moments differ on the screen: mean of all pixels, as a share of white.
    static double Change(const Drawing& drawing, size_t one, size_t other) {
        const auto corner = [&](size_t i) { return &drawing.rgba[(i / kMomentColumns * kMomentCell * drawing.width + i % kMomentColumns * kMomentCell) * 4]; };
        const std::byte *a = corner(one), *b = corner(other);
        uint64_t sum = 0;
        for (size_t y = 0; y < kMomentCell; ++y) {
            for (size_t x = 0; x < kMomentCell; ++x) {
                int most = 0;
                for (size_t c = 0; c < 3; ++c) most = std::max(most, std::abs(std::to_integer<int>(a[(y * drawing.width + x) * 4 + c]) - std::to_integer<int>(b[(y * drawing.width + x) * 4 + c])));
                sum += static_cast<uint64_t>(most);
            }
        }
        return static_cast<double>(sum) / (255.0 * kMomentCell * kMomentCell);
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
        auto &warnings = std::get<Array>(report.at("warnings").data), &found = m_options.judge ? std::get<Array>(report.at("errors").data) : warnings;
        if (course.box.IsEmpty()) {
            warnings.emplace_back(Finding("effect.json", "/emitters", "nothing with a surface is ever drawn"));
        } else {
            const Vec3 a = course.box.min, b = course.box.max, low = m_effect.boundsMin, high = m_effect.boundsMax;
            bounds["measured"] = Object{{"min", Point(a)}, {"max", Point(b)}};
            if (a.x < low.x || a.y < low.y || a.z < low.z || b.x > high.x || b.y > high.y || b.z > high.z) {
                found.emplace_back(Finding("effect.json", "/bounds", "particles leave the box; an engine may stop drawing the effect while it is still seen"));
            }
        }
        if (course.lost > 0) found.emplace_back(Finding("effect.json", "/emitters", std::to_string(course.lost) + " particles were thrown out of range by a force"));
        report["bounds"] = std::move(bounds);
    }

    const package::Files& m_files;
    const package::Validation& m_checked;
    const PreviewOptions& m_options;
    Effect m_effect;
};

}  // namespace

Outcome Preview(const package::Package& package, const package::Validation& checked, const PreviewOptions& options, package::Files& files) {
    Outcome outcome;
    outcome.report["errors"] = Array{};
    Array warnings;
    for (const package::Finding& warning : checked.warnings) warnings.emplace_back(Finding(warning.file, warning.path, warning.message));
    outcome.report["warnings"] = std::move(warnings);
    CoreLog log(options.log);
    Object times;
    const auto fail = [&](Object finding) {
        outcome.passed = false;
        std::get<Array>(outcome.report.at("errors").data).emplace_back(std::move(finding));
    };
    try {
        Previewer(package, checked, options).Run(outcome.report, times, files);
        // The core goes on after an error, and what it draws then is wrong or empty.
        const std::vector<std::string> errors = log.Errors();
        if (!errors.empty()) fail(Finding("", "", std::to_string(errors.size()) + " errors of the render core, first: " + errors.front()));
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
    if (!std::get<Array>(outcome.report.at("errors").data).empty()) outcome.passed = false;
    // The file has only what depends on the effect; the times and the machine are for the caller.
    Object file = outcome.report;
    file.erase("adapter");
    file.erase("shaders");
    files["report.json"] = json::WriteReadable(std::move(file));
    outcome.report["times_ms"] = std::move(times);
    return outcome;
}

}  // namespace uzvfx::render
