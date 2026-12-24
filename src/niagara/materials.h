#pragma once

// The materials of an effect in the terms of Unreal: masters, instances and textures.
//
// A master holds the layers of a material, as the text that our renderer compiles too, in one Custom node. It has
// nothing in it but what has to be compiled, and its name comes from its content: effects with the same layers share it,
// and it never has to be replaced. An instance has the numbers and the textures.

#include "core/json.h"
#include "package/zip.h"
#include "render/effect.h"

#include <map>
#include <string>
#include <utility>
#include <vector>

namespace uzvfx::niagara {

/// A number of a material that belongs to the particle.
struct PerParticle {
    enum class From { Age, StartFrame, Input };
    From from = From::Age;
    const render::Setting* value = nullptr;  ///< Of an input.
    int numbers = 1;
    std::string name;
};

/// A material as one kind of renderer uses it.
struct MaterialUse {
    std::string instance;
    /// What the emitter writes into the dynamic parameters of its particles, number after number. At most 16.
    std::vector<PerParticle> given;
};

class Materials {
public:
    /// `effect` and `files` must live as long as this. `name` is that of the effect in Unreal.
    Materials(const render::Effect& effect, const package::Files& files, std::string name) : m_effect(effect), m_files(files), m_name(std::move(name)) {}

    /// Throws `package::PackageError` when Unreal has no room for all that the material wants from a particle.
    const MaterialUse& Of(size_t material, render::Renderer::Kind kind);

    /// Adds `masters`, `materials` and `textures`: those of all uses so far.
    void Write(json::Object& plan) const;

private:
    enum class Host { Surface, Smoke, Ribbon, Decal, Volume };
    MaterialUse Make(const render::Material& material, Host host);

    const render::Effect& m_effect;
    const package::Files& m_files;
    std::string m_name;
    std::map<std::pair<size_t, Host>, MaterialUse> m_uses;
    json::Array m_instances;
    std::map<std::string, json::Object> m_masters;  ///< By name.
    std::map<size_t, json::Object> m_textures;      ///< By their place in the effect.
};

}  // namespace uzvfx::niagara
