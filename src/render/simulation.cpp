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

/// Three numbers of 16 bits for three whole numbers (PCG3D of Jarzynski and Olano, 2020).
std::array<uint32_t, 3> Scramble(std::array<int32_t, 3> place) {
    uint32_t x = static_cast<uint32_t>(place[0]) * 1664525u + 1013904223u, y = static_cast<uint32_t>(place[1]) * 1664525u + 1013904223u, z = static_cast<uint32_t>(place[2]) * 1664525u + 1013904223u;
    for (int round = 0; round < 2; ++round) {
        x += y * z;
        y += z * x;
        z += x * y;
    }
    return {x >> 16, y >> 16, z >> 16};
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

/// Anywhere on the surface: a triangle by its area, and a place in it.
Vec3 OnSurface(const Surface& surface, uint32_t identity, Vec3& normal) {
    const float a = Chance(identity, kShapeSlot), b = std::sqrt(Chance(identity, kShapeSlot + 1)), c = Chance(identity, kShapeSlot + 2);
    const auto found = std::upper_bound(surface.triangles.begin(), surface.triangles.end() - 1, a, [](float share, const Surface::Triangle& one) { return share < one.until; });
    const auto mix = [&](const std::array<Vec3, 3>& corners) { return corners[0] * (1 - b) + corners[1] * (b * (1 - c)) + corners[2] * (b * c); };
    normal = Normalize(mix(found->normals), {0, 0, 1});
    return mix(found->places);
}

/// Where in the shape, from its centre, a particle is born.
Vec3 InShape(const Effect& effect, const Shape& shape, float phase, uint32_t identity, uint32_t number, float clock) {
    const float a = Chance(identity, kShapeSlot), b = Chance(identity, kShapeSlot + 1), c = Chance(identity, kShapeSlot + 2);
    const auto around = [&](float chance) { return Vec3{std::cos((chance - 0.5f) * shape.arc), std::sin((chance - 0.5f) * shape.arc), 0}; };
    /// From the axis, with the same number on every piece of the same size.
    const auto out = [&](float chance) { return std::sqrt(shape.innerRadius * shape.innerRadius + (shape.radius * shape.radius - shape.innerRadius * shape.innerRadius) * chance); };
    switch (shape.kind) {
        case Shape::Kind::Point: return {};
        case Shape::Kind::Disc: return around(b) * out(a);
        case Shape::Kind::Sphere: {
            const float share = shape.innerRadius / shape.radius, inner = share * share * share;
            const float height = 1 - 2 * b;
            return (around(c) * std::sqrt(std::max(0.0f, 1 - height * height)) + Vec3{0, 0, height}) * (shape.radius * std::cbrt(inner + (1 - inner) * a));
        }
        case Shape::Kind::Cylinder: return around(b) * out(a) + Vec3{0, 0, (c - 0.5f) * shape.height};
        case Shape::Kind::Cone: {
            const float height = shape.height * std::cbrt(a);
            return around(b) * (height * shape.slope * std::sqrt(c)) + Vec3{0, 0, height};
        }
        case Shape::Kind::Torus: {
            const float tube = shape.tubeRadius * std::sqrt(a), turn = c * 2 * kPi;
            return around(b) * (shape.radius + tube * std::cos(turn)) + Vec3{0, 0, tube * std::sin(turn)};
        }
        case Shape::Kind::Grid: {
            const auto place = [](uint32_t cell, uint32_t count) { return (static_cast<float>(cell % count) + 0.5f) / static_cast<float>(count) - 0.5f; };
            const auto [x, y, z] = shape.count;
            return shape.size * Vec3{place(number, x), place(number / x, y), place(number / (x * y), z)};
        }
        case Shape::Kind::Box: return shape.size * Vec3{a - 0.5f, b - 0.5f, c - 0.5f};
        case Shape::Kind::Line: {
            const Vec3 from = effect.Vector(shape.from, phase, identity, clock), to = effect.Vector(shape.to, phase, identity, clock);
            return from + (to - from) * a;
        }
        case Shape::Kind::Surface: break;  // `OnSurface`
    }
    return {};
}

/// Puts on the floor what the movement of the step took through it.
void Collide(const Module& floor, Particle& particle) {
    const float height = floor.height + floor.radius * particle.scale * std::max(0.0f, particle.sizeFactor);
    Vec3& velocity = particle.velocity;
    if (particle.position.z >= height || velocity.z >= 0) return;
    particle.position.z = height;
    particle.hit |= !particle.landed;
    particle.landed = true;
    particle.gone = floor.die;
    if (floor.die) return;
    // The friction is a share of the push of the floor. So what lies there slows down the same with any length of the step.
    const float along = std::hypot(velocity.x, velocity.y), lost = floor.friction * (1 + floor.bounce) * -velocity.z;
    const float left = along > lost ? 1 - lost / along : 0;
    velocity = {velocity.x * left, velocity.y * left, -velocity.z * floor.bounce};
    particle.turning *= floor.bounce;
}

bool Over(const Particle& particle) { return particle.gone || particle.age >= particle.life - kSameMoment; }

}  // namespace

/// The curl of three fields of simplex noise (Perlin, 2001), where it is longer than 1 cut to 1. Niagara has the same field,
/// so particles take the same way there. targets/niagara/tests/conformance.py checks it.
Vec3 CurlNoise(Vec3 at) {
    // Where the field of Niagara begins when its seed is 0.
    constexpr Vec3 kStart{70, 66.16f, 528.74f};
    const Vec3 v = at * kNoiseSize + kStart;
    // The corners of the tetrahedron that the place is in.
    const float skew = (v.x + v.y + v.z) / 3;
    Vec3 base{std::floor(v.x + skew), std::floor(v.y + skew), std::floor(v.z + skew)};
    base = base - Vec3{1, 1, 1} * ((base.x + base.y + base.z) / 6);
    const Vec3 f = v - base, g{f.x >= f.y ? 1.0f : 0.0f, f.y >= f.z ? 1.0f : 0.0f, f.z >= f.x ? 1.0f : 0.0f}, h{1 - g.z, 1 - g.x, 1 - g.y};
    const Vec3 corners[] = {base, base + Vec3{std::min(g.x, h.x), std::min(g.y, h.y), std::min(g.z, h.z)} - Vec3{1, 1, 1} * (1.0f / 6),
                            base + Vec3{std::max(g.x, h.x), std::max(g.y, h.y), std::max(g.z, h.z)} - Vec3{1, 1, 1} * (1.0f / 3), base + Vec3{0.5f, 0.5f, 0.5f}};
    Vec3 slopes[3];
    for (const Vec3& corner : corners) {
        const Vec3 away = v - corner;
        const auto whole = [](float c) { return static_cast<int32_t>(std::floor(6 * c + 0.5f)); };
        const std::array<uint32_t, 3> chance = Scramble({whole(corner.x), whole(corner.y), whole(corner.z)});
        const float near = 1 - std::min(1.0f, 2 * Dot(away, away)), weight = near * near * near, fall = -12 * near * near;
        for (size_t field = 0; field < 3; ++field) {
            const auto side = [&](uint32_t bit) { return chance[field] & bit ? 1.0f : -1.0f; };
            const Vec3 slope{side(0x8000), side(0x4000), side(0x2000)};
            slopes[field] += slope * weight + away * (fall * Dot(slope, away));
        }
    }
    constexpr float kToOne = 1024.0f / 375;  // the largest value of a field
    const Vec3 curl = Vec3{slopes[1].z - slopes[2].y, slopes[2].x - slopes[0].z, slopes[0].y - slopes[1].x} * kToOne;
    return curl * (1 / std::max(1.0f, Length(curl)));
}

Simulation::Simulation(const Effect& effect, int64_t cycles) : m_effect(effect), m_cycles(effect.loop ? cycles : 1), m_emitters(effect.emitters.size()) {
    const bool events = std::any_of(effect.phases.begin(), effect.phases.end(), [](const Phase& phase) { return !phase.event.empty(); });
    m_endless = effect.loop && !events;
    Plan();
}

void Simulation::EndLoop() {
    const auto now = static_cast<int64_t>((Time() + kSameMoment) / m_effect.duration) + 1;
    if (!m_endless && now >= m_cycles) return;
    m_endless = false;
    m_cycles = now;
    Plan();
}

void Simulation::Plan() {
    double next = m_effect.duration * static_cast<double>(m_cycles);
    std::map<std::string, double> starts;
    for (const Phase& phase : m_effect.phases) {
        if (phase.event.empty() || starts.contains(phase.event)) continue;
        starts[phase.event] = next;
        double longest = 0;
        for (const Phase& other : m_effect.phases) longest = std::max(longest, other.event == phase.event ? other.duration : 0);
        next += longest;
    }
    m_eventStarts.clear();
    for (const Phase& phase : m_effect.phases) m_eventStarts.push_back(phase.event.empty() ? 0 : starts.at(phase.event));
    m_lastBirth = next;
}

float Simulation::ClockAt(double seconds) const {
    const double turns = seconds / m_effect.duration + kSameMoment;
    if (!m_endless && turns >= static_cast<double>(m_cycles)) return 1;
    return static_cast<float>(turns - std::floor(turns));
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

        if (emitter.from) continue;  // below, when its leader has moved
        const Phase& phase = m_effect.phases[emitter.phase];
        if (!phase.event.empty()) {
            Emit(emitter, state, m_eventStarts[emitter.phase], from, to, 0);
        } else {
            const double period = m_effect.duration;
            const auto first = static_cast<int64_t>(from / period), reached = static_cast<int64_t>((to + kSameMoment) / period);
            const int64_t last = m_endless ? reached : std::min(m_cycles - 1, reached);
            for (int64_t cycle = first; cycle <= last; ++cycle) Emit(emitter, state, phase.start + period * static_cast<double>(cycle), from, to, static_cast<uint32_t>(cycle));
        }
    }
    for (size_t i = 0; i < m_emitters.size(); ++i) {
        if (m_effect.emitters[i].from) Follow(m_effect.emitters[i], m_emitters[i], to);
    }
    for (EmitterState& state : m_emitters) {
        std::erase_if(state.particles, [&](const Particle& particle) {
            const Vec3 p = particle.position;
            const bool here = std::fabs(p.x) < kFarthest && std::fabs(p.y) < kFarthest && std::fabs(p.z) < kFarthest;
            m_lost += !here;
            return !here || Over(particle);
        });
    }
}

void Simulation::Follow(const Emitter& emitter, EmitterState& state, double now) {
    const Origin& from = *emitter.from;
    const float share = m_effect.ShareOf(emitter, ClockAt(now));
    if (share <= 0) return;
    for (const Particle& leader : m_emitters[from.leader].particles) {
        const auto add = [&](uint32_t child, double late) {
            // What the game may set is read when the leader was born, as a curve is.
            Particle particle = Born(emitter, leader.number * from.count + child, leader.phase, ClockAt(now - leader.age));
            if (Chance(particle.identity, kShareSlot) >= share) return;
            particle.position += leader.position - leader.velocity * static_cast<float>(late);
            particle.velocity += leader.velocity * from.velocity;
            if (from.color) particle.color = particle.color * leader.color;
            Add(emitter, state, particle, late, now);
        };
        if (from.at == Origin::At::Path) {
            for (uint32_t child = 0; child < from.count; ++child) {
                const double when = (child + 1) / from.rate;
                if (when > leader.before && when <= leader.age && when < leader.life) add(child, leader.age - when);
            }
        } else if (from.at == Origin::At::Hit ? leader.hit : Over(leader)) {
            const double late = from.at == Origin::At::Hit || leader.gone ? 0 : std::max(0.0, leader.age - leader.life);
            for (uint32_t child = 0; child < from.count; ++child) add(child, late);
        }
    }
}

void Simulation::Emit(const Emitter& emitter, EmitterState& state, double phaseStart, double from, double to, uint32_t cycle) {
    const double start = phaseStart + emitter.delay, duration = m_effect.phases[emitter.phase].duration;
    const uint32_t identity = Mix(emitter.seed, cycle);
    const float clock = ClockAt(to), share = m_effect.ShareOf(emitter, clock);
    if (share <= 0) return;
    const auto birth = [&](double when) {
        const Particle particle = Born(emitter, state.born++, static_cast<float>((when - phaseStart) / duration), clock);
        if (Chance(particle.identity, kShareSlot) < share) Add(emitter, state, particle, to - when, to);
    };
    if (!emitter.continuous) {
        // Born at the end of the step that reaches the start, so that in a loop it takes over from the one that
        // dies in the same step.
        const bool first = from == 0 && start == 0;
        if (!first && (start <= from + kSameMoment || start > to + kSameMoment)) return;
        const Numbers most = emitter.amount.At(0, Mix(identity, kCountSlot));
        // A range of whole numbers: both ends are as likely as the others.
        const float low = emitter.amount.from[0], span = emitter.amount.to[0] - low + 1;
        const float count = emitter.amount.form == Setting::Form::Random ? low + std::floor(Chance(identity, kCountSlot) * span) : most[0];
        for (int i = 0; i < static_cast<int>(count); ++i) birth(std::min(start, to));
        return;
    }
    const double begin = std::max(from, start), end = std::min(to, start + emitter.window);
    if (begin >= end) return;
    const double rate = m_effect.Number(emitter.amount, static_cast<float>((begin - phaseStart) / duration), identity, clock);
    state.owed += rate * (end - begin);
    while (state.owed >= 1 - kSameMoment) {  // or rounding would cost the last one of a window
        state.owed = std::max(0.0, state.owed - 1);
        birth(std::max(begin, end - state.owed / rate));
    }
}

Particle Simulation::Born(const Emitter& emitter, uint32_t number, float phase, float clock) const {
    const uint32_t id = Mix(emitter.seed, ~number);
    const auto value = [&](const Setting& setting) { return m_effect.Number(setting, phase, id, clock); };
    const auto vector = [&](const Setting& setting) { return m_effect.Vector(setting, phase, id, clock); };
    Particle particle;
    particle.number = number;
    particle.phase = phase;
    particle.identity = id;
    particle.life = std::max(value(emitter.life), static_cast<float>(kShortestLife));
    Vec3 normal;
    const Vec3 offset = emitter.shape.surface ? OnSurface(*emitter.shape.surface, id, normal) : InShape(m_effect, emitter.shape, phase, id, number, clock);
    particle.position = vector(emitter.position) + offset;
    for (uint32_t i = 0; i < emitter.velocity.size(); ++i) {
        const Velocity& part = emitter.velocity[i];
        // From a point every direction is outward. What is in the middle of a grid has none.
        const Vec3 anywhere = emitter.shape.kind == Shape::Kind::Point ? InCone({0, 0, 1}, kPi, id, kAnywhereSlot) : Vec3{};
        const Vec3 outward = emitter.shape.surface ? normal : Normalize(offset, anywhere);
        const Vec3 direction = part.outward ? outward : InCone(part.direction, part.angle, id, kVelocitySlot + 2 * i);
        particle.velocity += direction * value(part.speed);
    }
    particle.width = value(emitter.width);
    particle.height = emitter.square ? particle.width : value(emitter.height);
    particle.scale = value(emitter.scale);
    particle.rotation = value(emitter.rotation);
    particle.orientation = vector(emitter.orientation);
    particle.color = vector(emitter.color);
    particle.opacity = value(emitter.opacity);
    particle.startFrame = value(emitter.startFrame);
    return particle;
}

void Simulation::Add(const Emitter& emitter, EmitterState& state, Particle particle, double late, double now) const {
    Advance(emitter, particle, late, now);
    if (!state.particles.empty()) particle.path = state.particles.back().path + Length(particle.position - state.particles.back().position);
    state.particles.push_back(particle);
}

void Simulation::Advance(const Emitter& emitter, Particle& particle, double seconds, double now) const {
    const auto dt = static_cast<float>(seconds);
    particle.before = particle.age;
    particle.hit = false;
    particle.age += seconds;
    const float age = std::min(particle.Age(), 1.0f);
    const uint32_t id = particle.identity;
    const float clock = ClockAt(now);
    particle.sizeFactor = particle.opacityFactor = 1;
    particle.colorFactor = {1, 1, 1};
    for (const Module& module : emitter.modules) {
        const auto value = [&] { return m_effect.Number(module.value, age, id, clock); };
        const auto vector = [&](const Setting& setting) { return m_effect.Vector(setting, age, id, clock); };
        switch (module.kind) {
            case Module::Kind::Acceleration: particle.velocity += vector(module.value) * dt; break;
            case Module::Kind::Drag: particle.velocity = particle.velocity * std::exp(-value() * dt); break;
            case Module::Kind::CurlNoise: particle.velocity += CurlNoise((particle.position - module.scroll * static_cast<float>(now - m_eventStarts[emitter.phase])) * module.scale) * (value() * dt); break;
            case Module::Kind::Vortex:
                particle.velocity += Normalize(Cross(module.axis, particle.position - vector(module.point))) * (value() * dt);
                break;
            case Module::Kind::Attract: particle.velocity += Normalize(vector(module.point) - particle.position) * (value() * dt); break;
            case Module::Kind::LimitSpeed: {
                const float speed = Length(particle.velocity), most = value();
                if (speed > most) particle.velocity = particle.velocity * (most / speed);
                break;
            }
            case Module::Kind::Spin: particle.spun += value() * particle.turning * dt; break;
            case Module::Kind::ScaleSize: particle.sizeFactor *= value(); break;
            case Module::Kind::ScaleColor: particle.colorFactor = particle.colorFactor * vector(module.value); break;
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
