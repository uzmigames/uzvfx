#pragma once

// The exported effect in Unreal, in a scene equal to our review scene, measured beside our own pictures of it.

#include "niagara/export.h"
#include "render/effect.h"

#include <cstddef>
#include <string>
#include <vector>

namespace uzvfx::niagara {

/// What a frame shows of the effect.
struct Seen {
    double coverage = 0;  ///< Share of the picture that the effect changes.
    double light = 0;     ///< Luminance that it adds, mean over the whole picture; negative when it darkens.
};

/// Our own pictures of the effect. `Take` is for `render::PreviewOptions::light`.
class Ours {
public:
    void Take(uint32_t chance, size_t frame, const std::vector<std::byte>& light);

    std::vector<render::Vec3> scene;         ///< Without the effect and its light.
    std::vector<std::vector<Seen>> frames;   ///< For each chance, the frames of the sheet.
    std::vector<std::vector<render::Vec3>> drawn;  ///< Those of the first chance, which is the one that Unreal plays.
};

/// What is wrong with the frames of Unreal. Each engine throws its own dice, so a frame may show what ours show with any
/// random numbers, and a little more on both sides; an effect without chance has only that little.
std::vector<std::string> Differences(const std::vector<std::vector<Seen>>& ours, const std::vector<Seen>& unreal, const std::vector<double>& times);

/// `report` is that of `render::Preview` with `judge`, and `ours` the light that it gave. Adds `unreal` to the report, and
/// to its errors and warnings what is wrong. Adds unreal_sheet.png, unreal_game.png and unreal_row.png to `pictures`: the
/// frames of sheet.png, the view from the game camera, and five of the effect in a row.
void Review(const render::Effect& effect, const Plan& plan, const package::Files& files, const Destination& destination, const Ours& ours, json::Object& report,
            package::Files& pictures);

}  // namespace uzvfx::niagara
