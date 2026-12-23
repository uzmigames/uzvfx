#pragma once

// Gives a plan to the scripts of targets/niagara, which stand beside the program and build it inside Unreal.

#include "niagara/plan.h"

#include <filesystem>

namespace uzvfx::niagara {

struct Destination {
    std::filesystem::path engine;   ///< The folder that has "Engine" in it.
    std::filesystem::path project;  ///< A .uproject.
    std::string folder;             ///< Of the content, such as "/Game/VFX".
};

/// What the script says; see targets/niagara/export.py. `files` are those of the package. Throws `InputError` when
/// the engine or the project is not there.
json::Object Export(const Plan& plan, const package::Files& files, const Destination& destination);

/// Photographs what was exported; see targets/niagara/review.py. `shots` says what to take, and the pictures go into the
/// folder `pictures`.
json::Object Photograph(const Plan& plan, const package::Files& files, const Destination& destination, const json::Object& shots, const std::filesystem::path& pictures);

}  // namespace uzvfx::niagara
