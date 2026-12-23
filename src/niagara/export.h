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

}  // namespace uzvfx::niagara
