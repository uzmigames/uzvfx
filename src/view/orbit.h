#pragma once

// The camera of the window: it turns around a point.

#include "render/snapshot.h"

namespace uzvfx::view {

struct Orbit {
    render::Vec3 target{0, 0, 90};
    float yaw = -90, pitch = 45;  ///< Degrees: where it looks to, and how far down.
    float distance = 600;
    float field = 40;             ///< Degrees, vertical.

    render::Camera Look(float aspect) const;
    /// By a move of the mouse, as a share of the height of the picture.
    void Turn(float across, float down);
    void Move(float across, float down);
    void Closer(float steps);
    /// A part of the way to `goal`, for a move that takes some time.
    void Approach(const Orbit& goal, float share);
    bool Near(const Orbit& other) const;
};

/// Low and near, to see the shape; of a creature, its front.
Orbit HeroView(const render::Box& body, float aspect, bool creature = false);
/// That of the pictures of `uzvfx preview`: from 45 degrees, as near as the bounds allow.
Orbit ReviewView(render::Vec3 boundsMin, render::Vec3 boundsMax, float aspect);
/// The same direction from the distance of the game.
Orbit GameView();

}  // namespace uzvfx::view
