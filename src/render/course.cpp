#include "render/course.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <functional>

namespace uzvfx::render {

namespace {

/// Particles times steps, where a birth counts as ten: about ten seconds of work.
constexpr double kMostWork = 20'000'000;
constexpr double kMostParticles = 100'000;
constexpr uint64_t kMostTextureBytes = uint64_t{2} << 30;
constexpr size_t kMostVertices = 4'000'000;
constexpr double kMostBalls = 60'000;  ///< Enough to know where an effect is.

/// The least box that leaves out, at each side, a thirtieth of what is painted.
Box Body(const std::vector<Ball>& balls) {
    double all = 0;
    for (const Ball& ball : balls) all += ball.weight;
    if (!(all > 0)) return {};
    Box body;
    std::vector<std::pair<float, float>> ends(balls.size());
    for (float Vec3::*axis : {&Vec3::x, &Vec3::y, &Vec3::z}) {
        for (const float side : {-1.0f, 1.0f}) {
            // The edge of a soft picture shows nothing.
            for (size_t i = 0; i < balls.size(); ++i) ends[i] = {side * (balls[i].center.*axis) + balls[i].reach * 0.6f, balls[i].weight};
            std::sort(ends.begin(), ends.end(), std::greater<>());
            double sum = 0;
            size_t i = 0;
            while (i + 1 < ends.size() && (sum += double{ends[i].second}) < all / 30) ++i;
            (side < 0 ? body.min : body.max).*axis = side * ends[i].first;
        }
    }
    return body;
}

}  // namespace

Assets LoadAssets(const Effect& effect, const package::Files& files) {
    Assets assets;
    uint64_t bytes = 0;
    for (const TextureAsset& texture : effect.textures) {
        bytes += MemoryOf(texture, files);
        if (bytes > kMostTextureBytes) throw package::PackageError(texture.file, "brings the textures above " + std::to_string(kMostTextureBytes >> 30) + " GiB of memory");
    }
    for (const TextureAsset& texture : effect.textures) assets.pictures.push_back(LoadPicture(texture, files));
    size_t vertices = 0;
    for (const MeshAsset& mesh : effect.meshes) {
        const Triangles& added = assets.meshes.emplace_back(LoadMesh(mesh, files));
        assets.sizes.push_back(added.size);
        vertices += std::max(added.vertices.size(), added.indices.size() / 3);
        if (vertices > kMostVertices) throw package::PackageError(mesh.file, "brings the meshes above " + std::to_string(kMostVertices / 1'000'000) + " million vertices");
    }
    return assets;
}

Course RunThrough(const Effect& effect, int64_t particles, const std::vector<Size>& sizes) {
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
    const auto every = static_cast<int64_t>(alive * whole * Simulation::kStepsPerSecond / kMostBalls) + 1;
    std::vector<Ball> balls;
    Box creature;
    while (endless ? simulation.Steps() < course.last : !simulation.Finished()) {
        simulation.Step();
        course.box.Add(Extent(effect, simulation, sizes));
        if (effect.OnCreature()) creature.Add(Extent(effect, simulation, sizes, true));
        if (simulation.Steps() % every == 0) AddBalls(effect, simulation, sizes, balls);
        course.alive.push_back(static_cast<uint32_t>(simulation.Alive()));
        course.most = std::max(course.most, simulation.Alive());
    }
    course.last = simulation.Steps();
    course.body = Body(balls);
    course.body.Add(creature);
    course.lost = simulation.Lost();
    course.tail = endless ? 0 : simulation.Time() - simulation.End();
    for (size_t i = 0; i < effect.phases.size(); ++i) {
        if (const std::string& event = effect.phases[i].event; !event.empty()) course.events[event] = steps(simulation.EventStart(i));
    }
    return course;
}

}  // namespace uzvfx::render
