#include "view/orbit.h"

#include <algorithm>
#include <cmath>

namespace uzvfx::view {

using render::Camera;
using render::Vec3;

namespace {

constexpr float kDegree = render::kPi / 180;
constexpr float kLowestEye = 12;  ///< Centimetres; the camera stays above the floor.

/// From as near as the eight corners of the box allow.
Orbit Fit(Orbit orbit, Vec3 low, Vec3 high, float aspect, float fill) {
    orbit.target = (low + high) * 0.5f;
    const Vec3 half = (high - low) * 0.5f;
    const Camera camera = orbit.Look(aspect);
    orbit.distance = 0;
    for (int corner = 0; corner < 8; ++corner) {
        const Vec3 at = half * Vec3{corner & 1 ? 1.0f : -1.0f, corner & 2 ? 1.0f : -1.0f, corner & 4 ? 1.0f : -1.0f};
        const float needed = std::max(std::fabs(Dot(at, camera.right)) / camera.tanX, std::fabs(Dot(at, camera.up)) / camera.tanY) / fill;
        orbit.distance = std::max(orbit.distance, needed - Dot(at, camera.forward));
    }
    return orbit;
}

}  // namespace

Camera Orbit::Look(float aspect) const {
    Camera camera;
    const float y = yaw * kDegree, p = pitch * kDegree;
    camera.forward = {std::cos(p) * std::cos(y), std::cos(p) * std::sin(y), -std::sin(p)};
    camera.right = Normalize(Cross({0, 0, 1}, camera.forward), {0, 1, 0});
    camera.up = Cross(camera.forward, camera.right);
    camera.tanY = std::tan(field * kDegree / 2);
    camera.tanX = camera.tanY * aspect;
    camera.eye = target - camera.forward * distance;
    camera.eye.z = std::max(camera.eye.z, kLowestEye);
    return camera;
}

void Orbit::Turn(float across, float down) {
    yaw += across * 220;
    pitch = std::clamp(pitch + down * 160, -20.0f, 89.0f);
}

void Orbit::Move(float across, float down) {
    const Camera camera = Look(1);
    const float size = 2 * distance * camera.tanY;
    target += camera.right * (-across * size) + camera.up * (down * size);
    target.z = std::max(target.z, 0.0f);
}

void Orbit::Closer(float steps) { distance = std::clamp(distance * std::pow(0.88f, steps), 20.0f, 12000.0f); }

void Orbit::Approach(const Orbit& goal, float share) {
    target += (goal.target - target) * share;
    yaw += (goal.yaw - yaw) * share;
    pitch += (goal.pitch - pitch) * share;
    distance *= std::pow(goal.distance / distance, share);
    field += (goal.field - field) * share;
}

bool Orbit::Near(const Orbit& other) const {
    return Length(target - other.target) < 0.05f && std::fabs(yaw - other.yaw) + std::fabs(pitch - other.pitch) + std::fabs(field - other.field) < 0.02f &&
           std::fabs(distance / other.distance - 1) < 1e-4f;
}

Orbit HeroView(const render::Box& body, float aspect, bool creature) {
    constexpr float kLeast = 60;  ///< Half the size of the smallest thing to look at, so that a spark does not fill the picture.
    Vec3 low = body.min, high = body.max;
    if (body.IsEmpty()) low = high = {};
    const Vec3 middle = (low + high) * 0.5f, half{std::max((high.x - low.x) / 2, kLeast), std::max((high.y - low.y) / 2, kLeast), std::max((high.z - low.z) / 2, kLeast)};
    low = middle - half;
    high = middle + half;
    Orbit orbit = Fit({.yaw = creature ? -140.0f : -78.0f, .pitch = 12, .field = 34}, low, high, aspect, creature ? 1.12f : 1.05f);
    // The floor before it shows it again, so it stands above the middle.
    if (!creature) orbit.target.z = middle.z - half.z * 0.16f;
    return orbit;
}

Orbit ReviewView(Vec3 boundsMin, Vec3 boundsMax, float aspect) { return Fit({}, boundsMin, boundsMax, aspect, 0.92f); }

Orbit GameView() { return {.distance = 1500}; }

}  // namespace uzvfx::view
