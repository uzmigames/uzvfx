#include "niagara/materials.h"

#include "core/sha256.h"
#include "niagara/text.h"
#include "render/renderer.h"

#include <algorithm>
#include <array>
#include <cctype>

namespace uzvfx::niagara {

using json::Array;
using json::Object;
using render::Layer;
using render::LayerInput;
using render::Setting;

namespace {

constexpr char kContract[] = {
#embed "../../shaders/layers/layer.hlsl"
};
constexpr char kRoundNormal[] = {
#embed "../../shaders/review/round_normal.hlsl"
};
constexpr int kMostNumbers = 16;  ///< Four dynamic parameters of four numbers.
/// Of targets/niagara/masters.py: one more when it makes another material of the same recipe. A master that a project
/// has already is not made again, and this gives the new one another name.
constexpr int64_t kMakers = 4;

/// In the order of gpu::BlendMode, as Unreal names them.
constexpr const char* kBlends[] = {"Opaque", "Masked", "Translucent", "Additive", "AlphaComposite", "Translucent"};

/// Where a number of the particle is, among the inputs of the Custom node.
std::string Slot(int number) { return "dynamic_" + std::to_string(number / 4) + "." + "xyzw"[number % 4]; }

/// `word` stands in `text`, and not as a part of a longer one: "view" is not in "view_depth".
bool Mentions(std::string_view text, std::string_view word) {
    const auto part = [&](size_t at) { return at < text.size() && (std::isalnum(static_cast<unsigned char>(text[at])) || text[at] == '_'); };
    for (size_t at = text.find(word); at != std::string_view::npos; at = text.find(word, at + 1)) {
        if (!part(at - 1) && !part(at + word.size())) return true;
    }
    return false;
}

bool IsFixed(const Setting& setting) { return setting.form == Setting::Form::Constant && setting.variable.empty(); }

}  // namespace

const MaterialUse& Materials::Of(size_t material, render::Renderer::Kind kind) {
    using Kind = render::Renderer::Kind;
    const Host host = kind == Kind::Ribbon ? Host::Ribbon : kind == Kind::Decal ? Host::Decal : kind == Kind::Volume ? Host::Volume : render::IsSmoke(m_effect.materials[material], m_files, kind) ? Host::Smoke : Host::Surface;
    const auto found = m_uses.find({material, host});
    return found != m_uses.end() ? found->second : m_uses.emplace(std::pair{material, host}, Make(m_effect.materials[material], host)).first->second;
}

MaterialUse Materials::Make(const render::Material& material, Host host) {
    using gpu::BlendMode;
    const bool solid = material.blend == BlendMode::Solid || material.blend == BlendMode::Masked;
    // On a sprite it is smoke, and has the plain name.
    const bool glass = host == Host::Surface && material.lit && !solid;
    MaterialUse use{"MI_" + m_name + "_" + UnrealName(material.id) + (host == Host::Ribbon ? "_Ribbon" : host == Host::Decal ? "_Decal" : host == Host::Volume ? "_Volume" : glass ? "_Mesh" : ""), {}};
    const bool distorts = material.blend == BlendMode::Distort;

    // Each file in a space of its own, so that two of them may use the same name. A Custom node is the body of a function,
    // where a structure can hold functions and a namespace cannot stand.
    std::string code(kContract, sizeof(kContract));
    std::map<std::string, std::string> spaces;
    for (const Layer& layer : material.layers) {
        const auto [found, added] = spaces.emplace(layer.file, "file_" + std::to_string(spaces.size()));
        if (added) code += "struct Of_" + found->second + " {\n" + m_files.at(layer.file) + "\n} " + found->second + ";\n";
    }
    const auto mentions = [&](const char* field) { return std::any_of(spaces.begin(), spaces.end(), [&](const auto& space) { return Mentions(m_files.at(space.first), field); }); };

    Array inputs;
    const auto input = [&](std::string name, const char* is, Object more = {}) {
        more["name"] = std::move(name);
        more["is"] = is;
        inputs.emplace_back(std::move(more));
    };
    int numbers = 0;
    /// The next numbers of the particle, as a float or a vector.
    const auto particle = [&](PerParticle given) {
        std::string text;
        for (int i = 0; i < given.numbers; ++i) text += (i ? ", " : "") + Slot(numbers++);
        if (given.numbers > 1) text = "float" + std::to_string(given.numbers) + "(" + text + ")";
        use.given.push_back(std::move(given));
        return text;
    };

    code += "Layer l;\n";
    if (host == Host::Decal) {
        // A box of 100 units around its middle, whose X axis is the up of the picture and its Y axis the right. The surface
        // behind this pixel of the box is on the same line from the camera, as far as the depth of the scene says.
        for (const char* own : {"box_camera", "box_pixel", "scene_depth", "view_depth"}) input(own, own);
        code += "float3 at = lerp(box_camera, box_pixel, scene_depth / view_depth) / 100;\nl.uv = l.uv0 = float2(0.5 + at.y, 0.5 - at.x);\n";
    } else if (host == Host::Volume) {
        // A box of 100 units around its middle, turned as that of a decal. Both its near and its far walls are drawn, over
        // everything: the near ones count, where the light is that of the box, and the far ones when the camera is in it.
        for (const char* own : {"box_camera", "box_pixel", "box_across", "box_along", "box_up", "scene_depth", "view_depth"}) input(own, own);
        code += R"(l.extent = 100 * float3(length(box_across), length(box_along), length(box_up));
l.across = normalize(box_across);
l.along = normalize(box_along);
float3 start = float3(0.5 + box_camera.y / 100, 0.5 - box_camera.x / 100, 0.5 + box_camera.z / 100);
float3 stride = float3(box_pixel.y - box_camera.y, box_camera.x - box_pixel.x, box_pixel.z - box_camera.z) / 100;
stride = select(abs(stride) < 1e-9, 1e-9, stride);
float3 a = -start / stride, b = (1 - start) / stride, first = min(a, b), last = max(a, b);
float near = max(max(first.x, first.y), max(first.z, 0)), far = min(min(last.x, last.y), last.z);
bool counts = near > 0 ? 1 - near < far - 1 : true;
far = min(far, scene_depth / view_depth);
counts = counts && far > near;
l.enter = start + stride * near;
l.leave = start + stride * far;
l.uv = l.uv0 = l.enter.xy;
)";
    } else {
        input("uv", "uv");
        if (host == Host::Ribbon) input("along", "uv1");
        code += host == Host::Ribbon ? "l.uv = uv.xy;\nl.uv0 = float2(along.x, uv.y);\n" : "l.uv = l.uv0 = uv.xy;\n";
    }
    code += "l.source = 1;\nl.shape = l.fade = l.cover = 1;\nl.color = 1;\nl.glow = 0;\nl.bump = l.uv0 * 2 - 1;\nl.gloss = 0;\nl.offset = 0;\n";
    // What no layer reads costs nothing: it does not get an input.
    const auto field = [&](const char* name, const char* is, const char* otherwise) {
        const bool used = *is && mentions(name);
        if (used) input(name, is);
        code += std::string("l.") + name + " = " + (used ? std::string(name) : std::string(otherwise)) + ";\n";
    };
    field("age", "age", "0");
    field("random", "random", "0");
    code += "l.seconds = " + (mentions("seconds") ? particle({PerParticle::From::Age, nullptr, 1, "seconds"}) : "0") + ";\n";
    code += "l.start_frame = " + (mentions("start_frame") ? particle({PerParticle::From::StartFrame, nullptr, 1, "start_frame"}) : "0") + ";\n";
    if (host == Host::Decal) {
        code += "l.view_depth = scene_depth;\nl.scene_depth = 1e9;\n";
    } else if (host == Host::Volume) {
        code += "l.view_depth = view_depth * near;\nl.scene_depth = scene_depth;\n";
    } else {
        field("scene_depth", solid ? "" : "scene_depth", "1e9");  // what writes depth cannot read it
        if (distorts || mentions("view_depth")) input("view_depth", "view_depth");
        code += std::string("l.view_depth = ") + (distorts || mentions("view_depth") ? "view_depth" : "0") + ";\n";
    }
    const bool ribbon = host == Host::Ribbon, smoke = host == Host::Smoke || (ribbon && render::IsSmoke(material, m_files, render::Renderer::Kind::Ribbon));
    const bool bends = !smoke && material.lit && render::Bends(material, m_files);
    if (bends && host == Host::Decal) throw package::PackageError("effect.json", "material '" + material.id + "' bends the surface under a decal, which the materials for Unreal cannot do yet");
    // That of the mesh, and not of the pixel, which cannot be asked for by what gives it.
    const bool box = host == Host::Decal || host == Host::Volume;
    field("normal", box ? "" : "vertex_normal", "float3(0, 0, 1)");
    field("position", host == Host::Decal ? "" : "from_camera", "0");
    if (host == Host::Volume) code += "l.position *= near;\n";
    else code += "l.enter = l.leave = l.extent = l.across = l.along = 0;\n";
    field("view", "view", "float3(0, 0, 1)");
    field("own_position", host == Host::Surface ? "own_position" : "", "0");
    field("own_normal", host == Host::Surface ? "own_normal" : "", "float3(0, 0, 1)");
    code += "l.normal = normalize(l.normal);\n";
    if (material.twoSided) code += "if (dot(l.normal, l.view) < 0) l.normal = -l.normal;\n";

    Object vectors, textures;
    int texture = 0;
    for (size_t i = 0; i < material.layers.size(); ++i) {
        const Layer& layer = material.layers[i];
        const std::string own = layer.function + "_" + std::to_string(i) + "_";
        code += spaces.at(layer.file) + "." + layer.function + "(l";
        const auto constant = [&](const std::string& name, const std::array<float, 4>& value, int count) {
            input(name, "number");
            vectors[name] = Array{Plain(value[0]), Plain(value[1]), Plain(value[2]), Plain(value[3])};
            code += ", " + name + "." + std::string("xyzw").substr(0, static_cast<size_t>(count));
        };
        for (const LayerInput& given : layer.inputs) {
            const std::string name = own + given.name;
            if (given.numbers > 0) {
                if (IsFixed(given.value)) {
                    constant(name, {given.value.from[0], given.value.from[1], given.value.from[2], given.value.from[3]}, given.numbers);
                } else {
                    code += ", " + particle({PerParticle::From::Input, &given.value, given.numbers, name});
                }
                continue;
            }
            const render::TextureAsset& asset = m_effect.textures[given.texture];
            const std::string slot = "texture_" + std::to_string(texture++);
            const std::string file = "T_" + m_name + "_" + UnrealName(asset.id);
            input(slot, "texture", {{"srgb", asset.srgb}});
            code += ", " + slot + ", " + slot + "Sampler";
            textures[slot] = file;
            m_textures[given.texture] = {{"name", file}, {"file", asset.file}, {"srgb", asset.srgb}, {"tiling", asset.tiling}};
            if (given.channel >= 0) {
                std::array<float, 4> mask{};
                mask[static_cast<size_t>(given.channel)] = 1;
                constant(name + "_channel", mask, 4);
            }
            if (given.sheet) constant(name + "_sheet", {asset.sheet[0], asset.sheet[1], asset.sheet[2], asset.sheet[3]}, 4);
        }
        code += ");\n";
    }
    if (numbers > kMostNumbers) {
        throw package::PackageError("effect.json", "material '" + material.id + "' takes " + std::to_string(numbers) + " numbers that differ between particles, and Unreal has room for " + std::to_string(kMostNumbers));
    }
    for (int i = 0; i * 4 < numbers; ++i) {
        Array names;
        for (const PerParticle& given : use.given) {
            for (int n = 0; n < given.numbers; ++n) names.emplace_back(given.numbers > 1 ? given.name + "_" + "xyzw"[n] : given.name);
        }
        names.resize(16, std::string("unused"));
        input("dynamic_" + std::to_string(i), "dynamic", {{"index", int64_t{i}}, {"names", Array(names.begin() + i * 4, names.begin() + i * 4 + 4)}});
    }

    // What a Custom node gives beside its result.
    Array outputs;
    const auto output = [&](const char* name, int64_t count, const std::string& value) {
        outputs.emplace_back(Object{{"name", name}, {"numbers", count}});
        code += std::string(name) + " = " + value + ";\n";
    };
    const bool bumps = smoke && mentions("bump"), glows = !distorts && mentions("glow");

    // The end of `MaterialPS` in shaders/review/draw.hlsl, for each blend mode of Unreal.
    if (!distorts) input("tint", "color");
    input("strength", "opacity");
    if (host == Host::Decal) code += "if (any(abs(at) > 0.5)) strength = 0;\n";
    if (host == Host::Volume) code += "if (!counts) strength = 0;\n";
    if (distorts) {
        // Unreal adds the offset where we take it away, and multiplies it by the size of the picture and by 0.00023
        // (DistortionCommon.ush), of which we want a share.
        code += "return float4(-l.offset / (2 * l.view_depth * ResolvedView.ViewSizeAndInvSize.xy * 0.00023) * saturate(strength), 0, 1);\n";
    } else {
        code += "float opacity = saturate(l.shape * l.fade * strength);\nfloat3 color = max(l.color * tint, 0);\n";
        const bool cover = material.blend == BlendMode::Cover;
        if (cover) code += "color *= opacity;\n";
        if (bumps) output("faces", 2, "l.bump");
        if (bends) output("faces", 3, "l.normal");
        if (!smoke && material.lit && mentions("gloss")) {
            output("dull", 1, "1 - saturate(l.gloss)");
            // Under `cover` Unreal does not multiply it by the opacity.
            output("shine", 1, cover ? "l.gloss > 0 ? 0.5 * opacity : 0" : "l.gloss > 0 ? 0.5 : 0");
        }
        const std::string own = std::string("max(l.glow, 0)") + (cover ? " * saturate(l.fade * strength)" : "");
        if (glows && material.lit) output("own_light", 3, own);
        else if (glows) code += "color += " + own + ";\n";
        code += cover ? "return float4(color, opacity * saturate(l.cover));\n" : "return float4(color, opacity);\n";
    }

    // Where the light meets it, when that is not the surface itself.
    json::Value normal;
    if (smoke) {
        Array places{Object{{"name", "at"}, {"is", "from_camera"}}, Object{{"name", "uv"}, {"is", "uv"}}};
        if (ribbon) places.emplace_back(Object{{"name", "along"}, {"is", "uv1"}});
        if (bumps) places.emplace_back(Object{{"name", "faces"}, {"is", "faces"}});
        const std::string place = ribbon ? "float2(along.x, uv.y)" : "uv.xy", faces = bumps ? "faces.xy" : "(" + place + " * 2 - 1)";
        normal = Object{{"code", "struct Of_normal {\n" + std::string(kRoundNormal, sizeof(kRoundNormal)) + "} own;\nreturn own.RoundNormal(at, " + place + ", " + faces + (ribbon ? " * float2(0, 1));\n" : ");\n")}, {"inputs", std::move(places)}};
    } else if (bends) {
        normal = Object{{"code", "return faces;\n"}, {"inputs", Array{Object{{"name", "faces"}, {"is", "faces"}}}}};
    } else if (box && material.lit) {
        normal = Object{{"code", "return float3(0, 0, 1);\n"}, {"inputs", Array{}}};
    }

    Object master{{"makers", kMakers}, {"blend", kBlends[static_cast<size_t>(material.blend)]}, {"decal", host == Host::Decal}, {"volume", host == Host::Volume}, {"distorts", distorts}, {"lit", material.lit}, {"smoke", smoke}, {"normal", std::move(normal)},
                  {"two_sided", material.twoSided}, {"code", std::move(code)}, {"inputs", std::move(inputs)}, {"outputs", std::move(outputs)}};
    static constexpr const char* kNames[] = {"Solid", "Masked", "Alpha", "Glow", "Cover", "Distort"};
    const std::string name = std::string("M_UZV_") + kNames[static_cast<size_t>(material.blend)] + "_" + Sha256Hex(json::WriteCanonical(json::Value(master))).substr(0, 12);
    master["name"] = name;
    m_masters.emplace(name, std::move(master));
    m_instances.emplace_back(Object{{"name", use.instance}, {"master", name}, {"vectors", std::move(vectors)}, {"textures", std::move(textures)}});
    return use;
}

void Materials::Write(Object& plan) const {
    Array masters, textures;
    for (const auto& [name, master] : m_masters) masters.emplace_back(master);
    for (const auto& [place, texture] : m_textures) textures.emplace_back(texture);
    plan["masters"] = std::move(masters);
    plan["materials"] = m_instances;
    plan["textures"] = std::move(textures);
}

}  // namespace uzvfx::niagara
