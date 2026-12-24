#pragma once

// An effect written in the terms of Niagara: systems, emitters, modules, inputs and renderers. The adapter in
// targets/niagara builds exactly what stands here, and reads it back. No engine is needed to make a plan.
//
// Particles follow the formulas of `render::Simulation`, so Unreal does what the preview shows. Epic's modules do
// what they do alike: life cycle, spawn, first values, noise and the last step from velocity to position.

#include "core/json.h"
#include "package/validate.h"

#include <map>
#include <set>
#include <string>

namespace uzvfx::niagara {

enum class Support { Full, Approximate, Missing };

/// What Niagara makes of a feature of the format.
struct Capability {
    Support support = Support::Full;
    std::string note;  ///< What is different or not there; empty with full support.
};

/// By feature, such as "module.drag" or "renderer.light".
const std::map<std::string, Capability>& Capabilities();

struct Plan {
    json::Object document;
    std::set<std::string> features;  ///< That the effect uses; each is in `Capabilities`.
};

/// `checked` must have passed. `standIns`: also what the game has already and only the preview shows, for the photographs:
/// systems of their own, and the body that carries the effect. Throws `package::PackageError` for a material that Unreal
/// has no room for.
Plan MakePlan(const package::Files& files, const package::Validation& checked, bool standIns = false);

}  // namespace uzvfx::niagara
