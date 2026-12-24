#include "niagara/plan.h"

#include "core/json_access.h"
#include "niagara/materials.h"
#include "niagara/text.h"
#include "render/assets.h"
#include "render/effect.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>

namespace uzvfx::niagara {

using namespace json;
using render::Emitter;
using render::Module;
using render::Renderer;
using render::Setting;
using render::Shape;
using render::Vec3;

namespace {

constexpr int kFormat = 1;
constexpr double kMostOnCpu = 100;  ///< Particles alive; more are simulated by the GPU.
constexpr int kQualityLevels = 31;  ///< One bit for each: low, medium, high, epic, cinematic.
constexpr float kCandela = 10000;   ///< Niagara wants light over cm², the format gives candela, which is light over m².

constexpr char kEmitterBirth[] = "EmitterSpawnScript", kEmitterUpdate[] = "EmitterUpdateScript", kBirth[] = "ParticleSpawnScript", kLife[] = "ParticleUpdateScript";
constexpr char kClock[] = "Emitter.LoopedAge", kFirstStep[] = "Emitter.UZV.FirstStep", kStepStart[] = "Emitter.UZV.StepStart";
constexpr char kPhase[] = "Emitter.UZV.Phase", kPhaseAtBirth[] = "Particles.UZV.Phase", kOffset[] = "Particles.UZV.Offset", kOwner[] = "Particles.UZV.Owner";
constexpr char kOrientation[] = "Particles.UZV.Orientation", kSpun[] = "Particles.UZV.Spun", kTurning[] = "Particles.UZV.Turning";
// Who asks for chance, times the first number of `kMix`: this turn of the emitter, a particle, and the emitter itself.
constexpr char kTurn[] = "Emitter.UZV.Turn", kIdentity[] = "Particles.UZV.Identity", kSeed[] = "Emitter.UZV.Seed";
constexpr char kStep[] = "Engine.DeltaTime", kVelocity[] = "Particles.Velocity";

// Values of the plan ----------------------------------------------------------------------------
// Each has its type, and one of: value, expression (HLSL), link (a parameter of Niagara), dynamic (one of
// Epic's dynamic inputs, with inputs of its own).

Object Of(const char* type, Value value) { return {{"type", type}, {"value", std::move(value)}}; }
Object Float(float value) { return Of("float", Plain(value)); }
Object Int(int64_t value) { return Of("int", value); }
Object Bool(bool value) { return Of("bool", value); }
Object Vector(Vec3 v) { return Of("vector", Array{Plain(v.x), Plain(v.y), Plain(v.z)}); }
/// One of the choices of an input, by the name that a person reads in Unreal.
Object Option(const char* label) { return Of("option", label); }
Object Expression(const char* type, std::string text) { return {{"type", type}, {"expression", std::move(text)}}; }
Object Link(const char* type, std::string name) { return {{"type", type}, {"link", std::move(name)}}; }
Object Dynamic(const char* type, const char* name, Array inputs) { return {{"type", type}, {"dynamic", name}, {"inputs", std::move(inputs)}}; }

/// An input or a parameter, with its value.
Array Give(std::string name, Object value) { return {std::move(name), std::move(value)}; }

/// One curve for each component.
Object CurveData(const render::Curve& curve, int components) {
    static constexpr const char* kNames[] = {"smooth", "linear", "step"};
    Array channels;
    for (int c = 0; c < components; ++c) {
        Array keys;
        for (const render::Curve::Key& key : curve.keys) keys.emplace_back(Array{Plain(key.time), Plain(key.value[static_cast<size_t>(c)])});
        channels.emplace_back(std::move(keys));
    }
    return Of("curve", Object{{"interpolation", kNames[static_cast<int>(curve.interpolation)]}, {"channels", std::move(channels)}});
}

Object EpicModule(const char* stack, const char* name, Array inputs) { return {{"stack", stack}, {"module", name}, {"inputs", std::move(inputs)}}; }
/// Epic's "Set Parameters". What one of them sets, only the ones after it can read.
Object Set(const char* stack, Array parameters) { return {{"stack", stack}, {"set", std::move(parameters)}}; }

// Formulas --------------------------------------------------------------------------------------

struct Quaternion {
    std::string x, y, z, w;
    std::string Text() const { return "float4(" + x + ", " + y + ", " + z + ", " + w + ")"; }
};
/// The components of a parameter.
Quaternion PartsOf(const std::string& name) { return {name + ".x", name + ".y", name + ".z", name + ".w"}; }

/// First `b`, then `a`.
Quaternion Times(const Quaternion& a, const Quaternion& b) {
    const auto sum = [](std::initializer_list<std::array<std::string, 3>> parts) {
        std::string text;
        for (const auto& [sign, left, right] : parts) text += (text.empty() ? "" : " ") + sign + left + " * " + right;
        return "(" + text + ")";
    };
    return {sum({{"", a.w, b.x}, {"+ ", a.x, b.w}, {"+ ", a.y, b.z}, {"- ", a.z, b.y}}),
            sum({{"", a.w, b.y}, {"- ", a.x, b.z}, {"+ ", a.y, b.w}, {"+ ", a.z, b.x}}),
            sum({{"", a.w, b.z}, {"+ ", a.x, b.y}, {"- ", a.y, b.x}, {"+ ", a.z, b.w}}),
            sum({{"", a.w, b.w}, {"- ", a.x, b.x}, {"- ", a.y, b.y}, {"- ", a.z, b.z}})};
}

/// Roll, pitch and yaw, each given as half the angle in radians.
Quaternion FromAngles(const std::string& roll, const std::string& pitch, const std::string& yaw) {
    const std::string sr = "sin(" + roll + ")", cr = "cos(" + roll + ")", sp = "sin(" + pitch + ")", cp = "cos(" + pitch + ")";
    const std::string sy = "sin(" + yaw + ")", cy = "cos(" + yaw + ")";
    const auto product = [](const std::string& a, const std::string& b, const std::string& c) { return a + " * " + b + " * " + c; };
    return {"(" + product(cr, sp, sy) + " - " + product(sr, cp, cy) + ")", "(0.0 - " + product(cr, sp, cy) + " - " + product(sr, cp, sy) + ")",
            "(" + product(cr, cp, sy) + " - " + product(sr, sp, cy) + ")", "(" + product(cr, cp, cy) + " + " + product(sr, sp, sy) + ")"};
}

/// Degrees to half the angle in radians.
std::string Half(const std::string& degrees) { return degrees + " * " + Hlsl(render::kPi / 360); }

/// Length 1 in the direction of `v`; nothing when it has no direction.
std::string Direction(const std::string& v) { return v + " / max(length(" + v + "), 0.000001)"; }

std::string Whole(uint32_t number) {
    const std::string text = std::to_string(static_cast<int32_t>(number));
    return text[0] == '-' ? "(" + text + ")" : text;
}

/// `Mix` of our simulation in whole numbers of HLSL. `first` is multiplied already. A shift there may fill up with the
/// sign, so what comes in is cut off.
std::string Mixed(const std::string& first, const std::string& second) {
    const auto fold = [](const std::string& x, int bits) { return "(" + x + " ^ ((" + x + " >> " + std::to_string(bits) + ") & " + std::to_string((1u << (32 - bits)) - 1) + "))"; };
    std::string x = fold("(" + first + " ^ " + second + ")", 16);
    x = fold("(" + x + " * " + Whole(render::kMix[1]) + ")", 15);
    return fold("(" + x + " * " + Whole(render::kMix[2]) + ")", 16);
}

/// `Chance` of our simulation: of one slot or of three in a row.
std::string ChanceOf(const std::string& identity, uint32_t slot, int components) {
    const std::string slots = components == 1 ? Whole(slot) : "int3(" + Whole(slot) + ", " + Whole(slot + 1) + ", " + Whole(slot + 2) + ")";
    return std::string(components == 1 ? "(float" : "(float3") + "((" + Mixed(identity, slots) + " >> 8) & 16777215) / 16777216.0)";
}

/// A direction inside a cone, evenly spread over its cap; `up` and `around` are random numbers from 0 to 1.
std::string InCone(Vec3 axis, float angle, const std::string& up, const std::string& around) {
    Vec3 first, second;
    render::Sides(axis, first, second);
    const std::string height = "(1.0 - " + Hlsl(1 - std::cos(angle)) + " * " + up + ")", turn = "(" + around + " * " + Hlsl(2 * render::kPi) + ")";
    return "(" + Hlsl(axis) + " * " + height + " + (" + Hlsl(first) + " * cos(" + turn + ") + " + Hlsl(second) + " * sin(" + turn + ")) * sqrt(max(0.0, 1.0 - " + height +
           " * " + height + ")))";
}

// Emitters --------------------------------------------------------------------------------------

/// A renderer of the effect with one of its materials: a quality level may have a cheaper one.
struct Draw {
    size_t renderer = 0, material = 0;
    int levels = kQualityLevels;
};

/// Renderers that can read the same particle: they need the same size, turn, colour and place of it.
struct Group {
    bool alone = false;  ///< A light and a decal give the size, the colour and the place of a particle another meaning.
    std::optional<float> stretch{};  ///< Of its sprites, if it has any.
    std::optional<bool> along{};     ///< Its meshes, if it has any, point along the movement.
    std::optional<size_t> material{};  ///< The one that takes numbers from the particle, if there is one.
    const MaterialUse* given = nullptr;  ///< Those numbers.
    std::vector<Draw> draws{};
};

/// `instead`: by quality level the materials that take the place of others.
std::vector<Group> GroupsOf(const Emitter& emitter, Materials& materials, const std::array<std::map<size_t, size_t>, 3>& instead) {
    std::vector<Draw> draws;
    for (size_t i = 0; i < emitter.renderers.size(); ++i) {
        const size_t first = draws.size(), own = emitter.renderers[i].material;
        draws.push_back({i, own});
        for (size_t level = 0; level < instead.size() && emitter.renderers[i].kind != Renderer::Kind::Light; ++level) {
            const auto found = instead[level].find(own);
            if (found == instead[level].end() || found->second == own) continue;
            const int bit = 1 << level;
            draws[first].levels &= ~bit;
            const auto same = std::find_if(draws.begin() + static_cast<std::ptrdiff_t>(first), draws.end(), [&](const Draw& draw) { return draw.material == found->second; });
            if (same == draws.end()) {
                draws.push_back({i, found->second, bit});
            } else {
                same->levels |= bit;
            }
        }
    }
    std::vector<Group> groups;
    for (const Draw& draw : draws) {
        const Renderer& renderer = emitter.renderers[draw.renderer];
        const bool alone = renderer.kind == Renderer::Kind::Light || renderer.kind == Renderer::Kind::Decal, moving = renderer.facing == Renderer::Facing::Velocity;
        std::optional<float> stretch;
        std::optional<bool> along;
        std::optional<size_t> material;
        const MaterialUse* given = renderer.kind == Renderer::Kind::Light ? nullptr : &materials.Of(draw.material, renderer.kind);
        if (given && !given->given.empty()) material = draw.material;
        if (renderer.kind == Renderer::Kind::Sprite) stretch = moving ? renderer.stretch : 0;
        if (renderer.kind == Renderer::Kind::Mesh) along = moving;
        const auto agree = [](const auto& a, const auto& b) { return !a || !b || *a == *b; };
        const auto fits = [&](const Group& group) { return !alone && !group.alone && agree(group.stretch, stretch) && agree(group.along, along) && agree(group.material, material); };
        auto group = std::find_if(groups.begin(), groups.end(), fits);
        if (group == groups.end()) group = groups.insert(groups.end(), Group{.alone = alone});
        if (stretch) group->stretch = stretch;
        if (along) group->along = along;
        if (material) {
            group->material = material;
            group->given = given;
        }
        group->draws.push_back(draw);
    }
    return groups;
}

/// When a phase runs, in seconds of the system that it belongs to.
struct Clock {
    bool loop = false;
    double period = 0;  ///< Of the system.
    double start = 0;   ///< Of the phase.
};

class EmitterWriter {
public:
    EmitterWriter(const render::Effect& effect, const Emitter& emitter, const Group& group, const Clock& clock, const std::set<std::string>& colors, std::set<std::string>& features)
        : m_effect(effect), m_emitter(emitter), m_group(group), m_clock(clock), m_colors(colors), m_features(features) {}

    /// The modules of the emitter, in order.
    Array Modules() {
        for (const Draw& draw : m_group.draws) m_has[static_cast<size_t>(m_emitter.renderers[draw.renderer].kind)] = true;
        // The order counts for the random numbers: emitters made from one keep the same particles.
        BirthOfParticle();
        LifeOfParticle();
        Outputs();

        Array all = Spawn();
        Array before;
        if (m_birthPhase) {
            // Age is that of the moment of the birth, between two steps. The clock would mix the two ends of a loop there.
            const std::string now = "Emitter.Age";
            before.emplace_back(Give(kPhaseAtBirth, Expression("float", PhaseAt(m_clock.loop ? "fmod(" + now + ", " + Hlsl(static_cast<float>(m_clock.period)) + ")" : now))));
        }
        if (m_birthChance) before.emplace_back(Give(kIdentity, Expression("int", Multiplied(Mixed(Multiplied("Emitter.RandomSeed"), "(-1 - Particles.UniqueID)")))));
        if (!before.empty()) all.emplace_back(Set(kBirth, std::move(before)));
        if (!m_atBirth.empty()) all.emplace_back(Set(kBirth, std::move(m_atBirth)));
        for (Value& module : m_birthModules) all.push_back(std::move(module));
        if (!m_first.empty()) all.emplace_back(Set(kBirth, std::move(m_first)));
        all.emplace_back(EpicModule(kLife, "ParticleState", {}));
        if (!m_inLife.empty()) all.emplace_back(Set(kLife, std::move(m_inLife)));
        for (Value& module : m_lifeModules) all.push_back(std::move(module));
        return all;
    }

    /// About how many are alive at once.
    double Alive() const {
        const double life = m_emitter.life.Largest(), amount = m_emitter.amount.Largest();
        if (m_emitter.continuous) return amount * (m_clock.loop ? life : std::min(life, m_emitter.window));
        return amount * (m_clock.loop ? std::ceil(life / m_clock.period) : 1);
    }

private:
    /// `Ribbon` is as `Life`, but what is random is the same from one end of the ribbon to the other: it is one thing.
    enum class When { Emitter, Birth, Life, Ribbon };

    bool Does(Module::Kind kind) const {
        return std::any_of(m_emitter.modules.begin(), m_emitter.modules.end(), [&](const Module& module) { return module.kind == kind; });
    }
    bool Spins() const { return Does(Module::Kind::Spin); }
    bool Has(Renderer::Kind kind) const { return m_has[static_cast<size_t>(kind)]; }
    /// Of a group that is alone.
    const Renderer& OnlyOne() const { return m_emitter.renderers[m_group.draws[0].renderer]; }
    void Use(const char* feature) { m_features.insert(feature); }

    std::string Unique(const std::string& name) {
        const int count = ++m_names[name];
        return count == 1 ? name : name + std::to_string(count);
    }
    static std::string Multiplied(const std::string& seed) { return "(" + seed + " * " + Whole(render::kMix[0]) + ")"; }
    /// The scripts of an emitter read 0 from its own seed. That of the system differs from it by a fixed number, because the
    /// game may only move both.
    std::string OwnSeed() const { return Multiplied("(Engine.System.RandomSeed + " + Whole(m_emitter.seed - m_effect.seed) + ")"); }
    std::string Chance(uint32_t slot, int components, When when) {
        const bool emitter = when == When::Emitter, whole = when == When::Ribbon;
        (emitter ? m_turnChance : whole ? m_wholeChance : m_birthChance) = true;
        return ChanceOf(emitter ? kTurn : whole ? kSeed : kIdentity, slot, components);
    }
    /// Three random numbers of a birth, in a parameter.
    std::string Chances(const char* name, uint32_t slot) {
        std::string parameter = "Particles.UZV." + Unique(name);
        m_atBirth.emplace_back(Give(parameter, Expression("vector", Chance(slot, 3, When::Birth))));
        return parameter;
    }

    /// A value as part of an expression. What an expression cannot compute goes to a parameter of its own.
    std::string Term(const Setting& setting, int components, const char* name, When when) {
        const Vec3 from{setting.from[0], setting.from[1], setting.from[2]}, to{setting.to[0], setting.to[1], setting.to[2]};
        if (!setting.variable.empty()) return "User." + setting.variable + (m_colors.contains(setting.variable) ? ".rgb" : "");
        if (setting.form == Setting::Form::Constant) return components == 1 ? Hlsl(from.x) : Hlsl(from);
        const char* type = components == 1 ? "float" : "vector";
        const bool random = setting.form == Setting::Form::Random, whole = random && when == When::Ribbon;
        const std::string parameter = (when == When::Emitter || whole ? "Emitter.UZV." : "Particles.UZV.") + Unique(name);
        // A random value belongs to the particle, so it is drawn when the particle is born.
        Array& place = whole ? m_atEmitterBirth : when == When::Emitter ? m_inEmitter : when == When::Birth || random ? m_atBirth : m_inLife;
        if (random) {
            const auto number = [&](Vec3 v) { return components == 1 ? Hlsl(v.x) : Hlsl(v); };
            place.emplace_back(Give(parameter, Expression(type, number(from) + " + " + number(to - from) + " * " + Chance(setting.slot, components, when))));
        } else {
            m_ratePhase |= when == When::Emitter;
            m_birthPhase |= when == When::Birth;
            Array inputs{Give(components == 1 ? "FloatCurve" : "VectorCurve", CurveData(setting.curve, components))};
            inputs.emplace_back(Give("CurveIndex", Link("float", when == When::Emitter ? kPhase : when == When::Birth ? kPhaseAtBirth : "Particles.NormalizedAge")));
            place.emplace_back(Give(parameter, Dynamic(type, components == 1 ? "FloatFromCurve" : "VectorFromCurve", std::move(inputs))));
        }
        return parameter;
    }

    static bool IsFixed(const Setting& setting) { return setting.form == Setting::Form::Constant && setting.variable.empty(); }

    // Emitter -------------------------------------------------------------------------------------

    /// The phase of the emitter, from 0 to 1, at a time of the system.
    std::string PhaseAt(const std::string& time) const {
        return "(" + time + " - " + Hlsl(static_cast<float>(m_clock.start)) + ") / " + Hlsl(static_cast<float>(m_effect.phases[m_emitter.phase].duration));
    }

    /// The first step of a system is a special one: its emitters are updated with a step of 0.0001 s, but its particles
    /// with the real one. Left alone, the clock of an emitter is late by that step for ever. So it starts with that step,
    /// and a burst that belongs into it is put into those 0.0001 s. The clock ends up 0.00005 s late, just as the age of
    /// such a burst, so in a loop the next particle comes in the step in which the last one goes: none missing, none twice.
    Array Spawn() {
        // An emitter that runs once is over in the step that reaches its end, and would not emit any more in that step.
        const auto period = static_cast<float>(m_clock.period), lasts = m_clock.loop ? period : period + 0.25f;
        Array birth{Give(kFirstStep, Link("float", kStep)), Give(kClock, Expression("float", std::string(kStep) + " - 0.00015"))};
        if (m_wholeChance) birth.emplace_back(Give(kSeed, Expression("int", OwnSeed())));
        Array modules{Set(kEmitterBirth, std::move(birth))};
        if (!m_atEmitterBirth.empty()) modules.emplace_back(Set(kEmitterBirth, std::move(m_atEmitterBirth)));
        modules.emplace_back(EpicModule(kEmitterUpdate, "EmitterState",
                                 {Give("Life Cycle Mode", Option("Self")), Give("Loop Behavior", Option(m_clock.loop ? "Infinite" : "Once")), Give("Loop Duration", Float(lasts))}));
        const Setting& amount = m_emitter.amount;
        const auto start = static_cast<float>(m_clock.start + m_emitter.delay), stop = static_cast<float>(m_clock.start + m_emitter.delay + m_emitter.window);
        const std::string rate = m_emitter.continuous ? Term(amount, 1, "Rate", When::Emitter) : "";
        const bool many = !m_emitter.continuous && amount.form == Setting::Form::Random;
        const std::string most = many ? Whole(static_cast<uint32_t>(amount.from[0])) + " + int(" + Chance(render::kCountSlot, 1, When::Emitter) + " * " + Hlsl(amount.to[0] - amount.from[0] + 1) + ")" : "";
        const std::string clock = kClock, step = kStep, stepStart = kStepStart, inFirstStep = std::string(kFirstStep) + " - 0.0001", before = clock + " - " + step;
        constexpr float kAhead = 0.00007f;  // From the clock to the true time, and a little more.
        if (m_emitter.continuous) modules.emplace_back(Set(kEmitterUpdate, {Give(kStepStart, Expression("float", "Emitter.LoopCount == 0 && " + before + " < " + inFirstStep + " ? 0.0 : " + before + " + " + Hlsl(kAhead)))}));
        if (m_ratePhase) modules.emplace_back(Set(kEmitterUpdate, {Give(kPhase, Expression("float", PhaseAt("max(" + stepStart + ", " + Hlsl(start) + ")")))}));
        // The step that closes a loop begins before 0. What belongs there would be passed over.
        const std::string late = before + " <= " + Hlsl(start - period);
        const bool closes = !m_emitter.continuous && m_clock.loop && start > 0;
        if (m_turnChance) modules.emplace_back(Set(kEmitterUpdate, {Give(kTurn, Expression("int", Multiplied(Mixed(OwnSeed(), closes ? "(" + late + " ? Emitter.LoopCount - 1 : Emitter.LoopCount)" : "Emitter.LoopCount"))))}));
        if (!m_inEmitter.empty()) modules.emplace_back(Set(kEmitterUpdate, std::move(m_inEmitter)));
        if (m_emitter.continuous) {
            Use("spawn.rate");
            // How long it emits in this step. The end is a little late too, but less than the step, or rounding would cost the
            // last particle of the window or put it into the next step.
            const auto emits = [&](float later) { return "max(min(" + clock + " + " + Hlsl(later + kAhead) + ", " + Hlsl(stop + 0.00001f) + ") - max(" + stepStart + " + " + Hlsl(later) + ", " + Hlsl(start) + "), 0.0)"; };
            std::string time = emits(0);
            if (m_clock.loop) time = start <= 0 && stop >= period ? clock + " + " + Hlsl(kAhead) + " - " + stepStart : time + " + " + emits(period);
            modules.emplace_back(EpicModule(kEmitterUpdate, "SpawnRate", {Give("SpawnRate", Expression("float", rate + " * (" + time + ") / max(" + step + ", 0.000001)"))}));
            return modules;
        }
        Use("spawn.count");
        Object count = many ? Expression("int", most) : Int(static_cast<int64_t>(amount.from[0]));
        std::string when = "Emitter.LoopCount == 0 ? max(" + Hlsl(start) + ", " + inFirstStep + ") : " + Hlsl(start);
        if (closes) when = late + " ? " + Hlsl(start - period) + " : (" + when + ")";
        modules.emplace_back(EpicModule(kEmitterUpdate, "SpawnBurst_Instantaneous", {Give("Spawn Count", std::move(count)), Give("Spawn Time", Expression("float", std::move(when)))}));
        return modules;
    }

    // Birth ---------------------------------------------------------------------------------------

    /// Where in the shape, from its centre.
    std::string InShape() {
        const Shape& shape = m_emitter.shape;
        static constexpr const char* kFeatures[] = {"shape.point", "shape.disc", "shape.sphere", "shape.box", "shape.line"};
        Use(kFeatures[static_cast<size_t>(shape.kind)]);
        if (shape.kind == Shape::Kind::Point) return "";
        const std::string chance = Chances("Shape", render::kShapeSlot);
        const float inner = shape.innerRadius, outer = shape.radius;
        if (shape.kind == Shape::Kind::Disc) {
            const std::string turn = "(" + chance + ".y * " + Hlsl(2 * render::kPi) + ")";
            return "float3(cos(" + turn + "), sin(" + turn + "), 0.0) * sqrt(" + Hlsl(inner * inner) + " + " + Hlsl(outer * outer - inner * inner) + " * " + chance + ".x)";
        }
        if (shape.kind == Shape::Kind::Sphere) {
            const float share = inner / outer, hole = share * share * share;
            return InCone({0, 0, 1}, render::kPi, chance + ".y", chance + ".z") + " * (" + Hlsl(outer) + " * pow(" + Hlsl(hole) + " + " + Hlsl(1 - hole) + " * " + chance + ".x, " + Hlsl(1.0f / 3) + "))";
        }
        if (shape.kind == Shape::Kind::Box) return "(" + chance + " - " + Hlsl(Vec3{0.5f, 0.5f, 0.5f}) + ") * " + Hlsl(shape.size);
        const std::string from = Term(shape.from, 3, "LineFrom", When::Birth), to = Term(shape.to, 3, "LineTo", When::Birth);
        return from + " + (" + to + " - " + from + ") * " + chance + ".x";
    }

    void AddVelocities() {
        const auto within = [&](Vec3 axis, float angle, const char* name, uint32_t slot) {
            const std::string chance = Chances(name, slot);
            return InCone(axis, angle, chance + ".x", chance + ".y");
        };
        for (uint32_t i = 0; i < m_emitter.velocity.size(); ++i) {
            const render::Velocity& part = m_emitter.velocity[i];
            const std::string speed = Term(part.speed, 1, "Speed", When::Birth);
            std::string direction;
            if (part.outward) {
                Use("velocity.outward");
                // From the middle of a point every direction is outward.
                direction = m_emitter.shape.kind == Shape::Kind::Point ? within({0, 0, 1}, render::kPi, "Anywhere", render::kAnywhereSlot) : Direction(kOffset);
            } else {
                Use("velocity.cone");
                if (part.angle <= 0 && IsFixed(part.speed)) {
                    m_birthModules.emplace_back(EpicModule(kBirth, "AddVelocity", {Give("Velocity", Vector(part.direction * part.speed.from[0]))}));
                    continue;
                }
                direction = part.angle <= 0 ? Hlsl(part.direction) : within(part.direction, part.angle, "Cone", render::kVelocitySlot + 2 * i);
            }
            m_birthModules.emplace_back(EpicModule(kBirth, "AddVelocity", {Give("Velocity", Expression("vector", direction + " * " + speed))}));
        }
    }

    /// As it is, or as an expression.
    static Object Number(const Setting& setting, const std::string& term) { return IsFixed(setting) ? Float(setting.from[0]) : Expression("float", term); }

    /// The box of a decal has its place in its middle, and goes from 1 cm above that of the format to `depth` below.
    float Down() const { return Has(Renderer::Kind::Decal) ? (1 - OnlyOne().depth) / 2 : 0; }

    void BirthOfParticle() {
        const std::string offset = InShape();
        if (!offset.empty()) m_birthModules.emplace_back(Set(kBirth, {Give(kOffset, Expression("vector", offset))}));

        Array first{Give("Lifetime Mode", Option("Direct Set"))};
        const std::string life = Term(m_emitter.life, 1, "Life", When::Birth);
        first.emplace_back(Give("Lifetime", IsFixed(m_emitter.life) ? Float(m_emitter.life.from[0]) : Expression("float", "max(" + life + ", 0.001)")));

        const std::string color = Term(m_emitter.color, 3, "Color", When::Birth), opacity = Term(m_emitter.opacity, 1, "Opacity", When::Birth);
        first.emplace_back(Give("Color Mode", Option("Direct Set")));
        if (IsFixed(m_emitter.color) && IsFixed(m_emitter.opacity)) {
            const auto& c = m_emitter.color.from;
            first.emplace_back(Give("Color", Of("color", Array{Plain(c[0]), Plain(c[1]), Plain(c[2]), Plain(std::max(0.0f, m_emitter.opacity.from[0]))})));
        } else {
            first.emplace_back(Give("Color", Expression("color", "float4(" + color + ", max(0.0, " + opacity + "))")));
        }

        const float down = Down();
        std::string place = Term(m_emitter.position, 3, "Position", When::Birth);
        Vec3 fixed{m_emitter.position.from[0], m_emitter.position.from[1], m_emitter.position.from[2] + down};
        if (offset.empty() && IsFixed(m_emitter.position)) {
            if (fixed.x != 0 || fixed.y != 0 || fixed.z != 0) AddOffset(first, Vector(fixed));
        } else {
            if (!offset.empty()) place += std::string(" + ") + kOffset;
            if (down != 0) place += " + " + Hlsl(Vec3{0, 0, down});
            AddOffset(first, Expression("vector", place));
        }

        const std::string width = Term(m_emitter.width, 1, "Width", When::Birth), height = m_emitter.square ? width : Term(m_emitter.height, 1, "Height", When::Birth);
        const std::string rotation = Term(m_emitter.rotation, 1, "Rotation", When::Birth), scale = Term(m_emitter.scale, 1, "Scale", When::Birth);
        m_scale = scale;
        if (Has(Renderer::Kind::Sprite) || Has(Renderer::Kind::Decal)) {
            first.emplace_back(Give("Sprite Size Mode", Option("Non-Uniform")));
            first.emplace_back(Give("Sprite Size", Expression("vector2", "float2(" + width + ", " + height + ")")));
            first.emplace_back(Give("Sprite Rotation Mode", Option("Direct Angle (Degrees)")));
            // Unreal turns a sprite clockwise.
            first.emplace_back(Give("Sprite Rotation Angle", IsFixed(m_emitter.rotation) ? Float(-m_emitter.rotation.from[0]) : Expression("float", "0.0 - " + rotation)));
        }
        if (Has(Renderer::Kind::Mesh)) {
            first.emplace_back(Give("Mesh Scale Mode", Option("Uniform")));
            first.emplace_back(Give("Mesh Uniform Scale", Number(m_emitter.scale, scale)));
        }
        if (Has(Renderer::Kind::Ribbon)) {
            first.emplace_back(Give("Ribbon Width Mode", Option("Direct Set")));
            first.emplace_back(Give("Ribbon Width", Number(m_emitter.width, width)));
        }
        if (!Has(Renderer::Kind::Light)) first.emplace_back(Give("Material Random", Expression("float", Chance(render::kRandomSlot, 1, Has(Renderer::Kind::Ribbon) ? When::Ribbon : When::Birth))));
        m_birthModules.emplace_back(EpicModule(kBirth, "InitializeParticle", std::move(first)));
        AddVelocities();

        Array more;
        const bool turned = !m_emitter.local && (Has(Renderer::Kind::Decal) || Has(Renderer::Kind::Mesh));
        if (turned) more.emplace_back(Give(kOwner, Link("quaternion", "Engine.Owner.Rotation")));
        if (Has(Renderer::Kind::Mesh)) {
            const std::string angles = Term(m_emitter.orientation, 3, "Angles", When::Birth);
            const auto part = [&](const char* axis, float value) { return IsFixed(m_emitter.orientation) ? Hlsl(value * render::kPi / 360) : Half(angles + axis); };
            const auto& a = m_emitter.orientation.from;
            more.emplace_back(Give(kOrientation, Expression("quaternion", FromAngles(part(".x", a[0]), part(".y", a[1]), part(".z", a[2])).Text())));
            if (Spins()) more.emplace_back(Give(kSpun, Float(0)));
        }
        const auto lies = [&](const Draw& draw) { return m_emitter.renderers[draw.renderer].facing == Renderer::Facing::Ground; };
        if (std::any_of(m_group.draws.begin(), m_group.draws.end(), lies)) {
            const auto axis = [](Vec3 v) {
                return Dynamic("vector", "TransformVector", {Give("Vector", Vector(v)), Give("Source Space", Option("Local")), Give("Destination Space", Option("Simulation"))});
            };
            more.emplace_back(Give("Particles.SpriteFacing", axis({0, 0, 1})));
            more.emplace_back(Give("Particles.SpriteAlignment", axis({1, 0, 0})));
        }
        if (!more.empty()) m_birthModules.emplace_back(Set(kBirth, std::move(more)));
    }

    static void AddOffset(Array& inputs, Object value) {
        inputs.emplace_back(Give("UsePositionOffset", Bool(true)));
        inputs.emplace_back(Give("Position Offset Coordinate Space", Option("Local")));
        inputs.emplace_back(Give("Position Offset", std::move(value)));
    }

    // Life ----------------------------------------------------------------------------------------

    void SetInLife(const char* parameter, const char* type, std::string text) { m_lifeModules.emplace_back(Set(kLife, {Give(parameter, Expression(type, std::move(text)))})); }

    /// A place of the effect, where the particles are simulated.
    std::string Place(const Setting& setting, const char* name) {
        Object given = IsFixed(setting) ? Vector({setting.from[0], setting.from[1], setting.from[2]}) : Expression("vector", Term(setting, 3, name, When::Life));
        const std::string parameter = std::string("Particles.UZV.") + Unique(std::string(name) + "Place");
        Object position = Dynamic("position", "ConvertVectorToPosition", {Give("Input Position", std::move(given))});
        m_lifeModules.emplace_back(Set(kLife, {Give(parameter, Dynamic("position", "TransformPosition", {Give("Position", std::move(position)), Give("Source Space", Option("Local")), Give("Destination Space", Option("Simulation"))}))}));
        return parameter;
    }

    void Factor(std::string& product, const Setting& setting, int components, const char* name) {
        product += (product.empty() ? "" : " * ") + Term(setting, components, name, When::Life);
    }

    void LifeOfParticle() {
        const std::string push = std::string(kVelocity) + " + ";
        const bool slows = Spins() && Does(Module::Kind::Collide);
        if (slows) m_atBirth.emplace_back(Give(kTurning, Float(1)));
        for (const Module& module : m_emitter.modules) {
            const auto value = [&](const char* name, int components = 1) { return Term(module.value, components, name, When::Life); };
            switch (module.kind) {
                case Module::Kind::Acceleration:
                    Use("module.acceleration");
                    SetInLife(kVelocity, "vector", push + value("Acceleration", 3) + " * " + kStep);
                    break;
                case Module::Kind::Drag:
                    Use("module.drag");
                    SetInLife(kVelocity, "vector", std::string(kVelocity) + " * exp(0.0 - " + value("Drag") + " * " + kStep + ")");
                    break;
                case Module::Kind::CurlNoise: AddNoise(module, value("NoiseStrength")); break;
                case Module::Kind::Vortex: {
                    Use("module.vortex");
                    const std::string center = Place(module.point, "VortexCenter"), axis = std::string("Particles.UZV.") + Unique("VortexAxis");
                    m_atBirth.emplace_back(Give(axis, Dynamic("vector", "TransformVector", {Give("Vector", Vector(module.axis)), Give("Source Space", Option("Local")), Give("Destination Space", Option("Simulation"))})));
                    const std::string around = "cross(" + axis + ", Particles.Position - " + center + ")";
                    SetInLife(kVelocity, "vector", push + Direction(around) + " * " + value("VortexStrength") + " * " + kStep);
                    break;
                }
                case Module::Kind::Attract: {
                    Use("module.attract");
                    const std::string target = Place(module.point, "Target");
                    SetInLife(kVelocity, "vector", push + Direction("(" + target + " - Particles.Position)") + " * " + value("Attraction") + " * " + kStep);
                    break;
                }
                case Module::Kind::LimitSpeed:
                    Use("module.limit_speed");
                    SetInLife(kVelocity, "vector", std::string(kVelocity) + " * min(1.0, " + value("SpeedLimit") + " / max(length(" + kVelocity + "), 0.000001))");
                    break;
                case Module::Kind::Spin: {
                    Use("module.spin");
                    const std::string turn = value("Spin") + " * " + (slows ? std::string(kTurning) + " * " : "") + kStep;
                    if (Has(Renderer::Kind::Sprite) || Has(Renderer::Kind::Decal)) SetInLife("Particles.SpriteRotation", "float", "Particles.SpriteRotation - " + turn);
                    if (Has(Renderer::Kind::Mesh)) SetInLife(kSpun, "float", std::string(kSpun) + " + " + turn);
                    break;
                }
                case Module::Kind::ScaleSize: Use("module.scale_size"); Factor(m_size, module.value, 1, "SizeFactor"); break;
                case Module::Kind::ScaleColor: Use("module.scale_color"); Factor(m_color, module.value, 3, "ColorFactor"); break;
                case Module::Kind::ScaleOpacity: Use("module.scale_opacity"); Factor(m_opacity, module.value, 1, "OpacityFactor"); break;
                case Module::Kind::Collide: break;  // after the movement
            }
        }
        m_lifeModules.emplace_back(EpicModule(kLife, "SolveForcesAndVelocity", {}));
        for (const Module& module : m_emitter.modules) {
            if (module.kind == Module::Kind::Collide) Collide(module);
        }
    }

    /// As `Collide` of our simulation, with the floor of the effect where and how the effect stands in the world.
    void Collide(const Module& floor) {
        Use("module.collide");
        Setting ground;
        ground.from = {0, 0, floor.height + Down()};
        const std::string place = Place(ground, "Floor"), own = "Particles.UZV.", up = own + Unique("FloorUp"), above = own + Unique("AboveFloor"), rising = own + Unique("Rising");
        m_atBirth.emplace_back(Give(up, Dynamic("vector", "TransformVector", {Give("Vector", Vector({0, 0, 1})), Give("Source Space", Option("Local")), Give("Destination Space", Option("Simulation"))})));
        const std::string radius = floor.radius == 0 ? "" : " - " + Hlsl(floor.radius) + " * " + m_scale + (m_size.empty() ? "" : " * max(0.0, " + m_size + ")");
        m_lifeModules.emplace_back(Set(kLife, {Give(above, Expression("float", "dot(Particles.Position - " + place + ", " + up + ")" + radius)),
                                               Give(rising, Expression("float", "dot(" + std::string(kVelocity) + ", " + up + ")"))}));
        const std::string hit = "(" + above + " < 0.0 && " + rising + " < 0.0)";
        if (floor.die) {
            m_lifeModules.emplace_back(EpicModule(kLife, "KillParticles", {Give("Kill Particles", Expression("bool", hit))}));
            return;
        }
        const std::string along = "(" + std::string(kVelocity) + " - " + up + " * " + rising + ")", lost = Hlsl(floor.friction * (1 + floor.bounce)) + " * " + rising;
        const std::string left = "max(0.0, 1.0 + " + lost + " / max(length" + along + ", 0.000001))";
        const std::string back = up + " * (" + rising + " * " + Hlsl(floor.bounce) + ")";
        Array after{Give("Particles.Position", Dynamic("position", "ConvertVectorToPosition", {Give("Input Position", Expression("vector", "Particles.Position - " + up + " * (" + hit + " ? " + above + " : 0.0)"))})),
                    Give(kVelocity, Expression("vector", hit + " ? " + along + " * " + left + " - " + back + " : " + kVelocity))};
        if (Spins()) after.emplace_back(Give(kTurning, Expression("float", std::string(kTurning) + " * (" + hit + " ? " + Hlsl(floor.bounce) + " : 1.0)")));
        m_lifeModules.emplace_back(Set(kLife, std::move(after)));
    }

    void AddNoise(const Module& module, const std::string& strength) {
        Use("module.curl_noise");
        // Measured with both noises on particles at rest: for the same mean push, and for the same distance at which two
        // particles are pushed only half alike. targets/niagara/tests/conformance.py checks it.
        constexpr float kStrength = 1.26f, kFrequency = 830;
        Array inputs{Give("Noise Strength", IsFixed(module.value) ? Float(module.value.from[0] * kStrength) : Expression("float", strength + " * " + Hlsl(kStrength))),
                     Give("Noise Frequency", Float(module.scale * kFrequency)),
                     Give("Coordinate Space", Option("Simulation"))};
        if (module.scroll.x != 0 || module.scroll.y != 0 || module.scroll.z != 0) {
            inputs.emplace_back(Give("Pan Noise", Bool(true)));
            // Counted in sizes of the noise and not in centimetres: a place is multiplied by a thousandth of the frequency.
            inputs.emplace_back(Give("Pan Noise Field", Vector(module.scroll * (module.scale * kFrequency * 0.001f))));
        }
        m_lifeModules.emplace_back(EpicModule(kLife, "CurlNoiseForce", std::move(inputs)));
    }

    // What the renderers read ---------------------------------------------------------------------

    /// The value that `parameter` had at birth. An expression cannot read Niagara's own Particles.Initial.
    std::string First(const std::string& parameter, const char* type) {
        std::string first = "Particles.UZV.First" + parameter;
        m_first.emplace_back(Give(first, Link(type, "Particles." + parameter)));
        return first;
    }

    void Outputs() {
        Array out;
        const auto give = [&](const char* parameter, const char* type, std::string text) { out.emplace_back(Give(parameter, Expression(type, std::move(text)))); };
        const std::string factor = m_size.empty() ? "" : " * max(0.0, " + m_size + ")";
        if (Has(Renderer::Kind::Sprite) && (!factor.empty() || *m_group.stretch > 0)) {
            give("Particles.SpriteSize", "vector2", First("SpriteSize", "vector2") + factor + (*m_group.stretch > 0 ? " + float2(0.0, length(" + std::string(kVelocity) + ") * " + Hlsl(*m_group.stretch) + ")" : ""));
        }
        if (Has(Renderer::Kind::Mesh)) {
            if (!factor.empty()) give("Particles.Scale", "vector", First("Scale", "vector") + factor);
            Quaternion turn = PartsOf(kOrientation);
            if (!m_emitter.local && !*m_group.along) turn = Times(PartsOf(kOwner), turn);
            if (Spins()) turn = Times(turn, {"0.0", "0.0", "sin(" + Half(kSpun) + ")", "cos(" + Half(kSpun) + ")"});
            if (*m_group.along) {
                // Not with asin: on the CPU of Niagara it gives other angles.
                const std::string v = kVelocity;
                turn = Times(FromAngles("0.0", "(atan2(" + v + ".z, length(" + v + ".xy)) * 0.5)", "(atan2(" + v + ".y, " + v + ".x) * 0.5)"), turn);
            }
            give("Particles.MeshOrientation", "quaternion", turn.Text());
        }
        if (Has(Renderer::Kind::Ribbon)) {
            if (!factor.empty()) give("Particles.RibbonWidth", "float", First("RibbonWidth", "float") + factor);
            give("Particles.RibbonLinkOrder", "float", "Particles.Age");
        }
        if (Has(Renderer::Kind::Decal)) DecalOutputs(give, factor);
        if (Has(Renderer::Kind::Light)) {
            const Renderer& light = OnlyOne();
            const std::string color = First("Color", "color") + ".rgb" + (m_color.empty() ? "" : " * " + m_color) + " * " + Term(light.color, 3, "LightColor", When::Life) + " * (max(0.0, " + Term(light.intensity, 1, "Intensity", When::Life) + ") * " + Hlsl(kCandela) + ")";
            give("Particles.Color", "color", "float4(" + color + ", 1.0)");
            give("Particles.LightRadius", "float", "max(0.01, " + Term(light.radius, 1, "Radius", When::Life) + ")");
        } else if (!m_color.empty() || !m_opacity.empty()) {
            const std::string first = First("Color", "color"), opacity = m_opacity.empty() ? first + ".a" : "max(0.0, " + first + ".a * " + m_opacity + ")";
            give("Particles.Color", "color", "float4(" + first + ".rgb" + (m_color.empty() ? "" : " * " + m_color) + ", " + opacity + ")");
        }
        if (m_group.given) MaterialOutputs(give);
        if (!out.empty()) m_lifeModules.emplace_back(Set(kLife, std::move(out)));
    }

    /// The numbers that the material takes from the particle, four in each dynamic parameter.
    template <class Function>
    void MaterialOutputs(const Function& give) {
        std::vector<std::string> numbers;
        const When when = Has(Renderer::Kind::Ribbon) ? When::Ribbon : When::Life;
        for (const PerParticle& given : m_group.given->given) {
            if (given.from == PerParticle::From::Age) {
                numbers.push_back("Particles.Age");
            } else if (given.from == PerParticle::From::StartFrame) {
                Use("init.start_frame");
                numbers.push_back(Term(m_emitter.startFrame, 1, "StartFrame", When::Birth));
            } else {
                const std::string first = Term(*given.value, given.numbers == 1 ? 1 : 3, given.name.c_str(), when);
                if (given.numbers == 1) numbers.push_back(first);
                for (int i = 0; given.numbers > 1 && i < std::min(given.numbers, 3); ++i) numbers.push_back(first + "." + "xyz"[i]);
                if (given.numbers == 4) numbers.push_back(Term(FourthOf(*given.value), 1, (given.name + "_w").c_str(), when));
            }
        }
        numbers.resize((numbers.size() + 3) / 4 * 4, "0.0");
        for (size_t i = 0; i < numbers.size(); i += 4) {
            const std::string name = "Particles.DynamicMaterialParameter" + (i ? std::to_string(i / 4) : "");
            give(name.c_str(), "vector4", "float4(" + numbers[i] + ", " + numbers[i + 1] + ", " + numbers[i + 2] + ", " + numbers[i + 3] + ")");
        }
    }

    static Setting FourthOf(Setting setting) {
        setting.slot += 3;
        setting.from[0] = setting.from[3];
        setting.to[0] = setting.to[3];
        for (render::Curve::Key& key : setting.curve.keys) key.value[0] = key.value[3];
        return setting;
    }

    template <class Function>
    void DecalOutputs(const Function& give, const std::string& factor) {
        // A box of 100 units, up of the picture along its X axis. A negative scale turns it inside out: its far walls are
        // drawn, so the camera may be in the box, and every pixel is painted once.
        const std::string size = "(" + First("SpriteSize", "vector2") + factor + ")", half = Half("Particles.SpriteRotation");
        give("Particles.Scale", "vector", "float3(" + size + ".y, " + size + ".x, " + Hlsl(-(OnlyOne().depth + 1)) + ") * 0.01");
        Quaternion turn{"0.0", "0.0", "sin(" + half + ")", "cos(" + half + ")"};
        if (!m_emitter.local) turn = Times(PartsOf(kOwner), turn);
        give("Particles.MeshOrientation", "quaternion", turn.Text());
    }

    const render::Effect& m_effect;
    const Emitter& m_emitter;
    const Group& m_group;
    const Clock& m_clock;
    const std::set<std::string>& m_colors;
    std::set<std::string>& m_features;
    std::array<bool, 5> m_has{};
    std::map<std::string, int> m_names;
    bool m_ratePhase = false, m_birthPhase = false;  ///< Which of the two a curve reads.
    bool m_turnChance = false, m_birthChance = false, m_wholeChance = false;  ///< Who asks for chance.
    Array m_atEmitterBirth, m_inEmitter, m_atBirth, m_inLife;  ///< Parameters set before everything else of their stack.
    Array m_birthModules, m_lifeModules;
    Array m_first;  ///< What the life of a particle starts from.
    std::string m_size, m_color, m_opacity;  ///< Products of the scales; empty for none.
    std::string m_scale;
};

}  // namespace

// Systems -----------------------------------------------------------------------------------------

namespace {

class Writer {
public:
    Writer(const package::Files& files, const package::Validation& checked)
        : m_files(files), m_source(AsObject(checked.effect)), m_manifest(AsObject(checked.manifest)), m_id(AsText(m_manifest.at("id"))), m_name(UnrealName(std::string_view(m_id).substr(m_id.find('/') + 1))),
          m_effect(render::Load(checked)), m_materials(m_effect, files, m_name) {
        for (const auto& [name, value] : Section(m_source, "parameters")) {
            if (AsText(AsObject(value).at("type")) == "color") m_colors.insert(name);
        }
        const auto material = [&](std::string_view name) {
            return static_cast<size_t>(std::find_if(m_effect.materials.begin(), m_effect.materials.end(), [&](const render::Material& one) { return one.id == name; }) - m_effect.materials.begin());
        };
        for (size_t level = 0; level < m_instead.size(); ++level) {
            for (const auto& [name, other] : Section(Section(Section(m_source, "tiers"), kTiers[level]), "materials")) {
                m_instead[level][material(name)] = material(AsText(other));
                m_out.features.insert("tier.materials");
            }
        }
    }

    Plan Write() {
        Array systems;
        const auto timed = [](const render::Phase& phase) { return phase.event.empty(); };
        if (std::any_of(m_effect.phases.begin(), m_effect.phases.end(), timed)) systems.emplace_back(System("NS_" + m_name, "", m_effect.duration));
        std::set<std::string> done;
        for (const render::Phase& phase : m_effect.phases) {
            if (phase.event.empty() || !done.insert(phase.event).second) continue;
            m_out.features.insert("phase.event");
            double longest = 0;
            for (const render::Phase& other : m_effect.phases) longest = std::max(longest, other.event == phase.event ? other.duration : 0);
            systems.emplace_back(System("NS_" + m_name + "_" + UnrealName(phase.event), phase.event, longest));
        }
        m_out.document = {{"format", kFormat}, {"engine", "5.9"}, {"id", m_id}, {"folder", AsText(m_manifest.at("category")) + "/" + m_name}, {"systems", std::move(systems)}};
        m_materials.Write(m_out.document);
        Array meshes;
        for (const auto& [place, mesh] : m_meshes) meshes.emplace_back(mesh);
        m_out.document["meshes"] = std::move(meshes);
        m_out.features.insert("importance");
        return std::move(m_out);
    }

private:
    Object BoundsOfEffect() const {
        const auto corner = [](Vec3 v) { return Object{{"x", Plain(v.x)}, {"y", Plain(v.y)}, {"z", Plain(v.z)}}; };
        return {{"min", corner(m_effect.boundsMin)}, {"max", corner(m_effect.boundsMax)}, {"isValid", true}};
    }

    /// The timed phases together, or those of one event.
    Object System(const std::string& name, const std::string& event, double period) {
        Array users, emitters;
        for (const auto& [id, value] : Section(m_source, "parameters")) {
            const Object& parameter = AsObject(value);
            const std::string& type = AsText(parameter.at("type"));
            Value standard = parameter.at("default");
            if (type == "color") std::get<Array>(standard.data).emplace_back(1);
            users.emplace_back(Give("User." + id, Of(type.c_str(), std::move(standard))));
        }
        for (const auto& [id, value] : Section(m_source, "attachments")) users.emplace_back(Give(std::string("User.") + render::kAttachmentPrefix + id, Of("vector", AsObject(value).at("position"))));

        std::set<std::string> names;
        for (size_t i = 0; i < m_effect.emitters.size(); ++i) {
            const Emitter& emitter = m_effect.emitters[i];
            const render::Phase& phase = m_effect.phases[emitter.phase];
            m_order += static_cast<int64_t>(emitter.renderers.size());
            if (phase.event != event) continue;
            const Clock clock{event.empty() && m_effect.loop, period, phase.start};
            for (const Group& group : GroupsOf(emitter, m_materials, m_instead)) {
                std::string own = emitter.id;
                for (int copy = 2; !names.insert(own).second; ++copy) own = emitter.id + "_" + std::to_string(copy);
                emitters.emplace_back(WriteEmitter(own, emitter, group, clock));
            }
        }
        return {{"name", name},
                {"event", event},
                {"users", std::move(users)},
                {"properties", Object{{"bDeterminism", true}, {"randomSeed", m_source.at("seed")}, {"bFixedBounds", true}, {"fixedBounds", BoundsOfEffect()}}},
                {"emitters", std::move(emitters)}};
    }

    Object WriteEmitter(const std::string& name, const Emitter& emitter, const Group& group, const Clock& clock) {
        EmitterWriter writer(m_effect, emitter, group, clock, m_colors, m_out.features);
        const bool ribbon = std::any_of(group.draws.begin(), group.draws.end(), [&](const Draw& draw) { return emitter.renderers[draw.renderer].kind == Renderer::Kind::Ribbon; });
        // Only the CPU can feed lights, and decals are few.
        const bool gpu = !group.alone && !ribbon && writer.Alive() > kMostOnCpu;
        Object properties{{"bLocalSpace", emitter.local}, {"bDeterminism", true}, {"randomSeed", static_cast<int64_t>(emitter.seed)}, {"simTarget", gpu ? "GPUComputeSim" : "CPUSim"}};
        if (gpu) {
            properties["calculateBoundsMode"] = "Fixed";
            properties["fixedBounds"] = BoundsOfEffect();
        }
        int levels = 0;
        Array renderers;
        for (const Draw& draw : group.draws) {
            levels |= draw.levels;
            renderers.emplace_back(WriteRenderer(emitter.renderers[draw.renderer], draw, m_order - static_cast<int64_t>(emitter.renderers.size() - draw.renderer)));
        }
        AddTiers(properties, emitter.id, levels);
        return {{"name", name}, {"properties", std::move(properties)}, {"modules", writer.Modules()}, {"renderers", std::move(renderers)}};
    }

    /// `levels`: those at which something of the emitter is drawn.
    void AddTiers(Object& properties, const std::string& id, int levels) {
        int64_t shown = levels;
        Array scales;
        for (int level = 0; level < 3; ++level) {
            const Object& tier = Section(Section(m_source, "tiers"), kTiers[level]);
            const int bit = 1 << level;
            for (const Value& name : Find(tier, "disable") ? AsArray(tier.at("disable")) : Array{}) {
                if (AsText(name) != id) continue;
                m_out.features.insert("tier.disable");
                shown &= ~bit;
            }
            if (const Value* scale = Find(tier, "spawn_scale"); scale && AsNumber(*scale) != 1) {
                m_out.features.insert("tier.spawn_scale");
                scales.emplace_back(Object{{"platforms", Object{{"qualityLevelMask", bit}}}, {"bScaleSpawnCount", true}, {"bOverrideSpawnCountScale", true}, {"spawnCountScale", *scale}});
            }
        }
        if (shown != kQualityLevels) properties["platforms"] = Object{{"qualityLevelMask", shown}};
        if (!scales.empty()) properties["scalabilityOverrides"] = Object{{"overrides", std::move(scales)}};
    }

    /// The name of the mesh in Unreal, and how many materials it has.
    std::pair<std::string, size_t> MeshOf(size_t mesh) {
        const auto [found, added] = m_meshes.try_emplace(mesh);
        if (added) {
            const render::MeshAsset& asset = m_effect.meshes[mesh];
            const render::Triangles triangles = render::LoadMesh(asset, m_files);
            Vec3 low = triangles.vertices[0].position, high = low;
            for (const render::Vertex& vertex : triangles.vertices) {
                const Vec3 at = vertex.position;
                low = {std::min(low.x, at.x), std::min(low.y, at.y), std::min(low.z, at.z)};
                high = {std::max(high.x, at.x), std::max(high.y, at.y), std::max(high.z, at.z)};
            }
            found->second = {{"name", "SM_" + m_name + "_" + UnrealName(asset.id)}, {"file", asset.file}, {"materials", static_cast<int64_t>(triangles.materials)},
                             {"triangles", static_cast<int64_t>(triangles.indices.size() / 3)}, {"min", Array{Plain(low.x), Plain(low.y), Plain(low.z)}}, {"max", Array{Plain(high.x), Plain(high.y), Plain(high.z)}}};
        }
        return {AsText(found->second.at("name")), static_cast<size_t>(std::get<int64_t>(found->second.at("materials").data))};
    }

    /// `order`: emitters and renderers are drawn as the effect lists them.
    Object WriteRenderer(const Renderer& renderer, const Draw& draw, int64_t order) {
        // Niagara's own decal takes no numbers from its particle but a colour. A box that reads the depth of the scene does.
        static constexpr const char* kKinds[] = {"Sprite", "Mesh", "Ribbon", "Mesh", "Light"};
        static constexpr const char* kFeatures[] = {"renderer.sprite", "renderer.mesh", "renderer.ribbon", "renderer.decal", "renderer.light"};
        // The age sorts by Particles.Age, which is what Niagara takes when nothing else is chosen.
        static constexpr const char* kSorts[] = {"None", "ViewDepth", "CustomDecending"};
        m_out.features.insert(kFeatures[static_cast<size_t>(renderer.kind)]);
        Object properties{{"sortOrderHint", order}}, out{{"kind", kKinds[static_cast<size_t>(renderer.kind)]}};
        const char* sort = kSorts[static_cast<size_t>(renderer.sort)];
        if (draw.levels != kQualityLevels) properties["platforms"] = Object{{"qualityLevelMask", int64_t{draw.levels}}};
        const auto wears = [&](std::string mesh, size_t materials) {
            out["mesh"] = std::move(mesh);
            out["materials"] = static_cast<int64_t>(materials);
            properties["facingMode"] = "Default";
        };
        switch (renderer.kind) {
            case Renderer::Kind::Sprite: {
                const bool ground = renderer.facing == Renderer::Facing::Ground, along = renderer.facing == Renderer::Facing::Velocity;
                // The plane and not the place of the camera: a sprite does not turn while it crosses the picture.
                properties["facingMode"] = ground ? "CustomFacingVector" : along ? "FaceCamera" : "FaceCameraPlane";
                properties["alignment"] = ground ? "CustomAlignment" : along ? "VelocityAligned" : "Unaligned";
                properties["pivotInUVSpace"] = Object{{"x", Plain(renderer.pivotX)}, {"y", Plain(1 - renderer.pivotY)}};
                properties["sortMode"] = sort;
                break;
            }
            case Renderer::Kind::Mesh: {
                m_out.features.insert("mesh");
                const auto [mesh, materials] = MeshOf(renderer.mesh);
                wears(mesh, materials);
                properties["sortMode"] = sort;
                break;
            }
            case Renderer::Kind::Ribbon:
                properties["facingMode"] = "Screen";
                if (renderer.tileLength > 0) {
                    m_out.features.insert("renderer.ribbon.tile_length");
                    properties["uV0Settings"] = Object{{"distributionMode", "TiledOverRibbonLength"}, {"tilingLength", Plain(renderer.tileLength)}};
                }
                break;
            case Renderer::Kind::Decal: wears("/Engine/BasicShapes/Cube", 1); break;
            case Renderer::Kind::Light: {
                // Unreal asks for care with it, because each such light costs more: only where a material of this effect needs it.
                const auto shows = [](const render::Material& one) { return one.lit && !gpu::WritesDepth(one.blend); };
                properties["bUseInverseSquaredFalloff"] = true;
                properties["bAffectsTranslucency"] = std::any_of(m_effect.materials.begin(), m_effect.materials.end(), shows);
                break;
            }
        }
        if (renderer.kind != Renderer::Kind::Light) {
            m_out.features.insert("material");
            out["material"] = m_materials.Of(draw.material, renderer.kind).instance;
        }
        out["properties"] = std::move(properties);
        return out;
    }

    static constexpr const char* kTiers[] = {"low", "medium", "high"};

    const package::Files& m_files;
    const Object& m_source;
    const Object& m_manifest;
    std::string m_id, m_name;
    render::Effect m_effect;
    Materials m_materials;
    std::map<size_t, Object> m_meshes;  ///< By their place in the effect.
    std::array<std::map<size_t, size_t>, 3> m_instead;
    std::set<std::string> m_colors;  ///< Parameters that Unreal keeps as a colour with alpha.
    int64_t m_order = 0;             ///< Renderers up to the end of the current emitter.
    Plan m_out;
};

}  // namespace

const std::map<std::string, Capability>& Capabilities() {
    static const std::map<std::string, Capability> kAll = {
        {"spawn.count", {Support::Full, ""}},
        {"spawn.rate", {Support::Full, ""}},
        {"phase.event", {Support::Full, ""}},
        {"shape.point", {Support::Full, ""}},
        {"shape.disc", {Support::Full, ""}},
        {"shape.sphere", {Support::Full, ""}},
        {"shape.box", {Support::Full, ""}},
        {"shape.line", {Support::Full, ""}},
        {"velocity.cone", {Support::Full, ""}},
        {"velocity.outward", {Support::Full, ""}},
        {"init.start_frame", {Support::Full, ""}},
        {"module.acceleration", {Support::Full, ""}},
        {"module.drag", {Support::Full, ""}},
        {"module.curl_noise", {Support::Approximate, "another noise, with the same mean strength and size of its swirls"}},
        {"module.vortex", {Support::Full, ""}},
        {"module.attract", {Support::Full, ""}},
        {"module.limit_speed", {Support::Full, ""}},
        {"module.spin", {Support::Full, ""}},
        {"module.scale_size", {Support::Full, ""}},
        {"module.scale_color", {Support::Full, ""}},
        {"module.scale_opacity", {Support::Full, ""}},
        {"module.collide", {Support::Full, ""}},
        {"renderer.sprite", {Support::Full, ""}},
        {"renderer.mesh", {Support::Full, ""}},
        {"renderer.ribbon", {Support::Full, ""}},
        {"renderer.ribbon.tile_length", {Support::Approximate, "the texture is measured from the youngest particle, so it moves with that end of the ribbon"}},
        {"renderer.decal", {Support::Full, ""}},
        {"renderer.light", {Support::Full, ""}},
        {"material", {Support::Full, ""}},
        {"mesh", {Support::Full, ""}},
        {"importance", {Support::Missing, "needs effect types, which belong to the project"}},
        {"tier.spawn_scale", {Support::Full, ""}},
        {"tier.disable", {Support::Full, ""}},
        {"tier.materials", {Support::Full, ""}},
    };
    return kAll;
}

Plan MakePlan(const package::Files& files, const package::Validation& checked) { return Writer(files, checked).Write(); }

}  // namespace uzvfx::niagara
