#include "render/simulation.h"

#include <algorithm>
#include <cmath>
#include <map>

namespace uzvfx::render {

namespace {

/// Centimetres. Beyond this a particle has left any effect, and its position loses its precision.
constexpr float kFarthest = 1e7f;
/// Seconds. Two moments closer than this are the same, whatever the rounding of the numbers says.
constexpr double kSameMoment = 1e-6;

/// Gradient noise that repeats every 4096 units: its three slopes at `at`.
Vec3 NoiseSlope(Vec3 at, uint32_t seed) {
    const float floorX = std::floor(at.x), floorY = std::floor(at.y), floorZ = std::floor(at.z);
    const auto cell = [](float v) { return static_cast<uint32_t>(static_cast<int32_t>(v - std::floor(v / 4096) * 4096)); };
    const uint32_t cx = cell(floorX), cy = cell(floorY), cz = cell(floorZ);
    const float f[3] = {at.x - floorX, at.y - floorY, at.z - floorZ};
    float weight[3][2], slope[3][2];
    for (int axis = 0; axis < 3; ++axis) {
        const float t = f[axis], w = t * t * t * (t * (t * 6 - 15) + 10), d = 30 * t * t * (t * (t - 2) + 1);
        weight[axis][0] = 1 - w;
        weight[axis][1] = w;
        slope[axis][0] = -d;
        slope[axis][1] = d;
    }
    Vec3 out;
    for (uint32_t corner = 0; corner < 8; ++corner) {
        const uint32_t i = corner & 1, j = corner >> 1 & 1, k = corner >> 2;
        const uint32_t hash = Mix(Mix(Mix(seed, (cx + i) & 4095), (cy + j) & 4095), (cz + k) & 4095);
        // One of the 12 directions to the middle of the edges of a cube.
        const float a = hash & 1 ? 1.0f : -1.0f, b = hash & 2 ? 1.0f : -1.0f;
        const uint32_t axis = (hash >> 2) % 3;
        const Vec3 g = axis == 0 ? Vec3{0, a, b} : axis == 1 ? Vec3{a, 0, b} : Vec3{a, b, 0};
        const float value = g.x * (f[0] - static_cast<float>(i)) + g.y * (f[1] - static_cast<float>(j)) + g.z * (f[2] - static_cast<float>(k));
        const float x = weight[0][i], y = weight[1][j], z = weight[2][k];
        out += g * (x * y * z) + Vec3{slope[0][i] * y * z, x * slope[1][j] * z, x * y * slope[2][k]} * value;
    }
    return out;
}

/// A direction inside a cone of `angle` radians, evenly spread over its cap.
Vec3 InCone(Vec3 axis, float angle, uint32_t identity, uint32_t slot) {
    if (angle <= 0) return axis;
    const float height = 1 - Chance(identity, slot) * (1 - std::cos(angle)), side = std::sqrt(std::max(0.0f, 1 - height * height));
    const float turn = Chance(identity, slot + 1) * 2 * kPi;
    Vec3 first, second;
    Sides(axis, first, second);
    return axis * height + first * (side * std::cos(turn)) + second * (side * std::sin(turn));
}

/// Where in the shape, from its centre, a particle is born.
Vec3 InShape(const Shape& shape, float phase, uint32_t identity) {
    const float a = Chance(identity, kShapeSlot), b = Chance(identity, kShapeSlot + 1), c = Chance(identity, kShapeSlot + 2);
    switch (shape.kind) {
        case Shape::Kind::Point: return {};
        case Shape::Kind::Disc: {
            const float inner = shape.innerRadius * shape.innerRadius, outer = shape.radius * shape.radius;
            const float r = std::sqrt(inner + (outer - inner) * a), turn = b * 2 * kPi;
            return {r * std::cos(turn), r * std::sin(turn), 0};
        }
        case Shape::Kind::Sphere: {
            const float share = shape.innerRadius / shape.radius, inner = share * share * share;
            return InCone({0, 0, 1}, kPi, identity, kShapeSlot + 1) * (shape.radius * std::cbrt(inner + (1 - inner) * a));
        }
        case Shape::Kind::Box: return shape.size * Vec3{a - 0.5f, b - 0.5f, c - 0.5f};
        case Shape::Kind::Line: {
            const Vec3 from = shape.from.Vector(phase, identity), to = shape.to.Vector(phase, identity);
            return from + (to - from) * a;
        }
    }
    return {};
}

/// Puts on the floor what the movement of the step took through it.
void Collide(const Module& floor, Particle& particle) {
    const float height = floor.height + floor.radius * particle.scale * std::max(0.0f, particle.sizeFactor);
    Vec3& velocity = particle.velocity;
    if (particle.position.z >= height || velocity.z >= 0) return;
    particle.position.z = height;
    if (floor.die) {
        particle.age = particle.life;
        return;
    }
    // The friction is a share of the push of the floor. So what lies there slows down the same with any length of the step.
    const float along = std::hypot(velocity.x, velocity.y), lost = floor.friction * (1 + floor.bounce) * -velocity.z;
    const float left = along > lost ? 1 - lost / along : 0;
    velocity = {velocity.x * left, velocity.y * left, -velocity.z * floor.bounce};
    particle.turning *= floor.bounce;
}

}  // namespace

Vec3 CurlNoise(Vec3 at) {
    const Vec3 x = NoiseSlope(at, 1), y = NoiseSlope(at + Vec3{31.4f, 17.3f, 5.7f}, 2), z = NoiseSlope(at + Vec3{12.9f, 43.1f, 27.8f}, 3);
    constexpr float kToMeanOne = 0.6207f;  // measured by the native tests
    return Vec3{z.y - y.z, x.z - z.x, y.x - x.y} * kToMeanOne;
}

Simulation::Simulation(const Effect& effect, int64_t cycles) : m_effect(effect), m_cycles(effect.loop ? cycles : 1), m_emitters(effect.emitters.size()) {
    double next = effect.duration * static_cast<double>(m_cycles);
    std::map<std::string, double> starts;
    for (const Phase& phase : effect.phases) {
        if (phase.event.empty() || starts.contains(phase.event)) continue;
        starts[phase.event] = next;
        double longest = 0;
        for (const Phase& other : effect.phases) longest = std::max(longest, other.event == phase.event ? other.duration : 0);
        next += longest;
    }
    for (const Phase& phase : effect.phases) m_eventStarts.push_back(phase.event.empty() ? 0 : starts.at(phase.event));
    m_lastBirth = next;
    m_endless = effect.loop && starts.empty();
}

size_t Simulation::Alive() const {
    size_t alive = 0;
    for (const EmitterState& state : m_emitters) alive += state.particles.size();
    return alive;
}

bool Simulation::Finished() const { return !m_endless && Time() >= m_lastBirth && Alive() == 0; }

void Simulation::Step() {
    const double from = Time();
    ++m_steps;
    const double to = Time();
    for (size_t i = 0; i < m_emitters.size(); ++i) {
        const Emitter& emitter = m_effect.emitters[i];
        EmitterState& state = m_emitters[i];
        for (Particle& particle : state.particles) Advance(emitter, particle, to - from, to);

        const Phase& phase = m_effect.phases[emitter.phase];
        if (!phase.event.empty()) {
            Emit(emitter, state, m_eventStarts[emitter.phase], from, to, 0);
        } else {
            const double period = m_effect.duration;
            const auto first = static_cast<int64_t>(from / period), reached = static_cast<int64_t>((to + kSameMoment) / period);
            const int64_t last = m_endless ? reached : std::min(m_cycles - 1, reached);
            for (int64_t cycle = first; cycle <= last; ++cycle) Emit(emitter, state, phase.start + period * static_cast<double>(cycle), from, to, static_cast<uint32_t>(cycle));
        }

        std::erase_if(state.particles, [&](const Particle& particle) {
            const Vec3 p = particle.position;
            const bool here = std::fabs(p.x) < kFarthest && std::fabs(p.y) < kFarthest && std::fabs(p.z) < kFarthest;
            m_lost += !here;
            return !here || particle.age >= particle.life - kSameMoment;
        });
    }
}

void Simulation::Emit(const Emitter& emitter, EmitterState& state, double phaseStart, double from, double to, uint32_t cycle) {
    const double start = phaseStart + emitter.delay, duration = m_effect.phases[emitter.phase].duration;
    const uint32_t identity = Mix(emitter.seed, cycle);
    if (!emitter.continuous) {
        // Born at the end of the step that reaches the start, so that in a loop it takes over from the one that
        // dies in the same step.
        const bool first = from == 0 && start == 0;
        if (!first && (start <= from + kSameMoment || start > to + kSameMoment)) return;
        const Numbers most = emitter.amount.At(0, Mix(identity, kCountSlot));
        // A range of whole numbers: both ends are as likely as the others.
        const float low = emitter.amount.from[0], span = emitter.amount.to[0] - low + 1;
        const float count = emitter.amount.form == Setting::Form::Random ? low + std::floor(Chance(identity, kCountSlot) * span) : most[0];
        for (int i = 0; i < static_cast<int>(count); ++i) Birth(emitter, state, phaseStart, std::min(start, to), to);
        return;
    }
    const double begin = std::max(from, start), end = std::min(to, start + emitter.window);
    if (begin >= end) return;
    const double rate = emitter.amount.Number(static_cast<float>((begin - phaseStart) / duration), identity);
    state.owed += rate * (end - begin);
    while (state.owed >= 1 - kSameMoment) {  // or rounding would cost the last one of a window
        state.owed = std::max(0.0, state.owed - 1);
        Birth(emitter, state, phaseStart, std::max(begin, end - state.owed / rate), to);
    }
}

void Simulation::Birth(const Emitter& emitter, EmitterState& state, double phaseStart, double when, double now) {
    const uint32_t number = state.born++, id = Mix(emitter.seed, ~number);
    const auto phase = static_cast<float>((when - phaseStart) / m_effect.phases[emitter.phase].duration);
    Particle particle;
    particle.number = number;
    particle.identity = id;
    particle.life = std::max(emitter.life.Number(phase, id), static_cast<float>(kShortestLife));
    const Vec3 offset = InShape(emitter.shape, phase, id);
    particle.position = emitter.position.Vector(phase, id) + offset;
    for (uint32_t i = 0; i < emitter.velocity.size(); ++i) {
        const Velocity& part = emitter.velocity[i];
        const Vec3 anywhere = InCone({0, 0, 1}, kPi, id, kAnywhereSlot);
        const Vec3 direction = part.outward ? Normalize(offset, anywhere) : InCone(part.direction, part.angle, id, kVelocitySlot + 2 * i);
        particle.velocity += direction * part.speed.Number(phase, id);
    }
    particle.width = emitter.width.Number(phase, id);
    particle.height = emitter.square ? particle.width : emitter.height.Number(phase, id);
    particle.scale = emitter.scale.Number(phase, id);
    particle.rotation = emitter.rotation.Number(phase, id);
    particle.orientation = emitter.orientation.Vector(phase, id);
    particle.color = emitter.color.Vector(phase, id);
    particle.opacity = emitter.opacity.Number(phase, id);
    particle.startFrame = emitter.startFrame.Number(phase, id);
    Advance(emitter, particle, now - when, now);
    if (particle.age >= particle.life - kSameMoment) return;
    if (!state.particles.empty()) particle.path = state.particles.back().path + Length(particle.position - state.particles.back().position);
    state.particles.push_back(particle);
}

void Simulation::Advance(const Emitter& emitter, Particle& particle, double seconds, double now) const {
    const auto dt = static_cast<float>(seconds);
    particle.age += seconds;
    const float age = std::min(particle.Age(), 1.0f);
    const uint32_t id = particle.identity;
    particle.sizeFactor = particle.opacityFactor = 1;
    particle.colorFactor = {1, 1, 1};
    for (const Module& module : emitter.modules) {
        const auto value = [&] { return module.value.Number(age, id); };
        switch (module.kind) {
            case Module::Kind::Acceleration: particle.velocity += module.value.Vector(age, id) * dt; break;
            case Module::Kind::Drag: particle.velocity = particle.velocity * std::exp(-value() * dt); break;
            case Module::Kind::CurlNoise: particle.velocity += CurlNoise((particle.position - module.scroll * static_cast<float>(now)) * module.scale) * (value() * dt); break;
            case Module::Kind::Vortex:
                particle.velocity += Normalize(Cross(module.axis, particle.position - module.point.Vector(age, id))) * (value() * dt);
                break;
            case Module::Kind::Attract: particle.velocity += Normalize(module.point.Vector(age, id) - particle.position) * (value() * dt); break;
            case Module::Kind::LimitSpeed: {
                const float speed = Length(particle.velocity), most = value();
                if (speed > most) particle.velocity = particle.velocity * (most / speed);
                break;
            }
            case Module::Kind::Spin: particle.spun += value() * particle.turning * dt; break;
            case Module::Kind::ScaleSize: particle.sizeFactor *= value(); break;
            case Module::Kind::ScaleColor: particle.colorFactor = particle.colorFactor * module.value.Vector(age, id); break;
            case Module::Kind::ScaleOpacity: particle.opacityFactor *= value(); break;
            case Module::Kind::Collide: break;  // after the movement
        }
    }
    particle.position += particle.velocity * dt;
    for (const Module& module : emitter.modules) {
        if (module.kind == Module::Kind::Collide) Collide(module, particle);
    }
}

}  // namespace uzvfx::render
