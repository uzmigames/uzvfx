#pragma once

// The little vector arithmetic that the simulation needs. Axes of the format: +X forward, +Y right, +Z up,
// left-handed. `Cross(up, forward)` is therefore right.

#include <cmath>

namespace uzvfx::render {

inline constexpr float kPi = 3.14159265f;

struct Vec3 {
    float x = 0, y = 0, z = 0;
};

inline Vec3 operator+(Vec3 a, Vec3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline Vec3 operator-(Vec3 a, Vec3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline Vec3 operator*(Vec3 a, Vec3 b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }
inline Vec3 operator*(Vec3 a, float k) { return {a.x * k, a.y * k, a.z * k}; }
inline Vec3& operator+=(Vec3& a, Vec3 b) { return a = a + b; }

inline float Dot(Vec3 a, Vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline Vec3 Cross(Vec3 a, Vec3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float Length(Vec3 a) { return std::sqrt(Dot(a, a)); }
/// `otherwise` when the vector has no direction.
inline Vec3 Normalize(Vec3 a, Vec3 otherwise = {}) {
    const float length = Length(a);
    return length > 1e-6f ? a * (1 / length) : otherwise;
}

/// The two directions that complete `axis` (of length 1).
inline void Sides(Vec3 axis, Vec3& first, Vec3& second) {
    first = Normalize(Cross(std::fabs(axis.z) < 0.9f ? Vec3{0, 0, 1} : Vec3{1, 0, 0}, axis));
    second = Cross(axis, first);
}

/// A rotation as the images of the three axes.
struct Axes {
    Vec3 x{1, 0, 0}, y{0, 1, 0}, z{0, 0, 1};
};

/// Roll around X, then pitch around Y, then yaw around Z, in degrees, with the signs of Unreal: positive
/// pitch looks up, positive yaw turns to the right.
inline Axes Turn(Vec3 rollPitchYaw) {
    const float k = kPi / 180;
    const float sr = std::sin(rollPitchYaw.x * k), cr = std::cos(rollPitchYaw.x * k), sp = std::sin(rollPitchYaw.y * k);
    const float cp = std::cos(rollPitchYaw.y * k), sy = std::sin(rollPitchYaw.z * k), cy = std::cos(rollPitchYaw.z * k);
    return {{cp * cy, cp * sy, sp}, {sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp}, {-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp}};
}

struct Box {
    Vec3 min{1e30f, 1e30f, 1e30f}, max{-1e30f, -1e30f, -1e30f};

    bool IsEmpty() const { return min.x > max.x; }
    void Add(Vec3 center, Vec3 reach) {
        const Vec3 low = center - reach, high = center + reach;
        min = {std::fmin(min.x, low.x), std::fmin(min.y, low.y), std::fmin(min.z, low.z)};
        max = {std::fmax(max.x, high.x), std::fmax(max.y, high.y), std::fmax(max.z, high.z)};
    }
    void Add(const Box& other) {
        if (other.IsEmpty()) return;
        Add(other.min, {});
        Add(other.max, {});
    }
};

/// How large a mesh is around its origin: a tall one fits its box better, and a ring that turns its ball.
struct Size {
    Box box;
    float reach = 0;  ///< Farthest vertex from the origin.
};

}  // namespace uzvfx::render
