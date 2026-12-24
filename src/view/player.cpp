#include "view/player.h"

#include <algorithm>
#include <cmath>

namespace uzvfx::view {

using render::Simulation;

namespace {
constexpr double kMostAtOnce = 12;  ///< Steps in one picture; a slow computer shows the effect slower instead of stopping.
constexpr int kRest = 24;
constexpr int64_t kAlways = int64_t{1} << 40;  ///< Periods.
}  // namespace

Player::Player(const render::Effect& effect, const render::Course& course) : m_effect(effect), m_course(course) {
    m_loopEnd = effect.loop ? course.first + std::llround(effect.duration * Simulation::kStepsPerSecond) : course.last;
    Restart();
}

void Player::Begin(bool looping) {
    m_simulation.emplace(m_effect, looping ? kAlways : m_course.cycles);
    m_looping = looping;
    m_before = 0;
}

int64_t Player::At() const {
    const int64_t step = m_simulation->Steps() - m_before;
    return m_looping && step >= First() ? First() + (step - First()) % (m_loopEnd - First()) : step;
}

void Player::Step() {
    if (!m_looping && At() >= Last()) {
        if (!repeat) playing = false;
        else if (++m_rest > kRest) Restart();
        return;
    }
    m_simulation->Step();
}

void Player::Advance(double seconds) {
    if (!playing) return;
    m_owed += seconds * speed * Simulation::kStepsPerSecond;
    // A display of 60 Hz is never exactly in time. Without this one picture would show no step and the next one two.
    double whole = std::round(m_owed);
    if (std::fabs(m_owed - whole) > 0.2) whole = std::floor(m_owed);
    m_owed = std::max(0.0, m_owed - whole);
    for (double i = 0; i < std::min(whole, kMostAtOnce) && playing; ++i) Step();
}

void Player::StepBy(int64_t steps) { Seek(std::clamp(At() + steps, First(), m_looping ? m_loopEnd - 1 : Last())); }

void Player::Seek(int64_t step) {
    step = std::clamp(step, First(), Last());
    const bool looping = m_effect.loop && step < m_loopEnd;
    if (!m_simulation || looping != m_looping || m_before != 0 || step < At() || m_simulation->Steps() < First()) Begin(looping);
    m_owed = m_rest = 0;
    for (int64_t left = step - At(); left > 0; --left) m_simulation->Step();
}

void Player::EndLoop() {
    if (!m_looping || !HasEnd()) return;
    const int64_t round = (m_simulation->Steps() - First()) / (m_loopEnd - First());
    m_simulation->EndLoop();
    m_looping = false;
    m_before = round * (m_loopEnd - First());
}

}  // namespace uzvfx::view
