#pragma once

// Moves the particles of an effect, on the CPU: effects have at most some hundreds of particles, and this way
// the result is the same on any GPU. The step is fixed, and chance comes from the seed, so two runs are equal.

#include "render/effect.h"

#include <vector>

namespace uzvfx::render {

struct Particle {
    uint32_t number = 0;    ///< In its emitter, from 0 in the order of birth.
    uint32_t identity = 0;  ///< Of its random numbers.
    double age = 0;         ///< Seconds.
    float life = 0;
    Vec3 position, velocity;
    // As it was born.
    float width = 0, height = 0, scale = 1;
    Vec3 orientation, color;
    float rotation = 0;  ///< Degrees.
    float opacity = 1, startFrame = 0;
    float path = 0;  ///< Length of the ribbon from its first particle to this one, measured when it was born.
    float phase = 0;  ///< Of its emitter, from 0 to 1.
    // As it is now.
    float spun = 0;  ///< Degrees that `spin` has turned it.
    float turning = 1;  ///< What the hits have left of its spin.
    float sizeFactor = 1, opacityFactor = 1;
    Vec3 colorFactor{1, 1, 1};
    double before = 0;    ///< Its age when this step began.
    bool landed = false;  ///< It has touched the floor.
    bool hit = false;     ///< It did so in this step, for the first time.
    bool gone = false;    ///< The floor has ended it.

    /// 0 when it is born, 1 at the end of its life.
    float Age() const { return static_cast<float>(age / life); }
};

struct EmitterState {
    std::vector<Particle> particles;  ///< Oldest first.
    double owed = 0;                  ///< Part of a particle that a rate has not given yet.
    uint32_t born = 0;
};

class Simulation {
public:
    static constexpr int kStepsPerSecond = 60;
    static constexpr double kShortestLife = 1e-3;  ///< Seconds.

    /// A loop repeats for `cycles` periods; then its events happen one after another, if it has any. Without events it never ends.
    explicit Simulation(const Effect& effect, int64_t cycles = 1);

    void Step();
    /// A loop that has not ended yet starts no other period after this one: then come its events, if it has any.
    void EndLoop();
    int64_t Steps() const { return m_steps; }
    double Time() const { return static_cast<double>(m_steps) / kStepsPerSecond; }
    /// How far the effect is, from 0 to 1; a loop begins again, and its events come at 1.
    float Clock() const { return ClockAt(Time()); }
    const std::vector<EmitterState>& Emitters() const { return m_emitters; }
    size_t Alive() const;
    const Effect& Of() const { return m_effect; }
    /// Seconds. When a phase starts that an event starts, and when the last phase of all ends.
    double EventStart(size_t phase) const { return m_eventStarts[phase]; }
    double End() const { return m_lastBirth; }
    /// Nothing is alive, and nothing will be born.
    bool Finished() const;
    /// Particles removed because a force threw them out of the range of the numbers.
    size_t Lost() const { return m_lost; }

private:
    /// When the events start, for the number of periods that there is now.
    void Plan();
    void Emit(const Emitter& emitter, EmitterState& state, double phaseStart, double from, double to, uint32_t cycle);
    /// The children that the particles of the leader give birth to in this step.
    void Follow(const Emitter& emitter, EmitterState& state, double now);
    Particle Born(const Emitter& emitter, uint32_t number, float phase, float clock) const;
    float ClockAt(double seconds) const;
    /// `late`: seconds since its birth.
    void Add(const Emitter& emitter, EmitterState& state, Particle particle, double late, double now) const;
    void Advance(const Emitter& emitter, Particle& particle, double seconds, double now) const;

    const Effect& m_effect;
    int64_t m_cycles = 1;
    bool m_endless = false;
    std::vector<double> m_eventStarts;  ///< Per phase; not used for the timed ones.
    double m_lastBirth = 0;
    std::vector<EmitterState> m_emitters;
    int64_t m_steps = 0;
    size_t m_lost = 0;
};

/// The noise that `curl_noise` pushes with: it has no sources and no sinks, and its mean strength is 1.
Vec3 CurlNoise(Vec3 at);

}  // namespace uzvfx::render
