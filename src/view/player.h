#pragma once

// Where an effect is in time while someone looks at it. A step of the picture is a step of the `Course`: a loop is shown
// from the moment when all its particles have been replaced, and goes round until it is told to end. No GPU.

#include "render/course.h"

#include <cstdint>
#include <optional>

namespace uzvfx::view {

class Player {
public:
    /// Both must live as long as this; the effect may change its values meanwhile, but not its parts.
    Player(const render::Effect& effect, const render::Course& course);

    /// `seconds` have gone by for the one who looks.
    void Advance(double seconds);
    void StepBy(int64_t steps);
    /// `step` is one of `First()` to `Last()`.
    void Seek(int64_t step);
    void Restart() { Seek(First()); }
    /// The loop ends with the period that it is in, and its events follow.
    void EndLoop();

    int64_t First() const { return m_course.first; }
    int64_t Last() const { return m_course.last; }
    /// Where a loop starts again; `Last()` of an effect that has none.
    int64_t LoopEnd() const { return m_loopEnd; }
    int64_t At() const;
    bool Looping() const { return m_looping; }
    bool HasEnd() const { return m_effect.loop && !m_course.events.empty(); }
    const render::Simulation& Now() const { return *m_simulation; }

    bool playing = true;
    bool repeat = true;  ///< From the start again, once it has ended.
    double speed = 1;

private:
    void Begin(bool looping);
    void Step();

    const render::Effect& m_effect;
    const render::Course& m_course;
    int64_t m_loopEnd = 0;
    std::optional<render::Simulation> m_simulation;
    bool m_looping = false;
    int64_t m_before = 0;  ///< Steps that the simulation is ahead of the course, because its loop went round more often.
    double m_owed = 0;     ///< Steps that time has asked for and that were not made yet.
    int m_rest = 0;        ///< Steps of nothing before it starts again.
};

}  // namespace uzvfx::view
