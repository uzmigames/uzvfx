#include "niagara/materials.h"

#include "core/sha256.h"
#include "niagara/text.h"
#include "render/renderer.h"

#include <algorithm>
#include <array>
#include <cctype>
#include <set>
#include <tuple>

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

std::string Numbers(const render::Numbers& value, int count) {
    std::string text;
    for (int i = 0; i < count; ++i) text += (i ? ", " : "") + Hlsl(value[static_cast<size_t>(i)]);
    return count == 1 ? text : "float" + std::to_string(count) + "(" + text + ")";
}

/// `Curve::At`, at the number that stands in `at`.
std::string CurveAt(const render::Curve& curve, int count, const std::string& at) {
    std::string text = Numbers(curve.keys.back().value, count);
    for (size_t i = curve.keys.size() - 1; i-- > 0;) {
        const auto &a = curve.keys[i], &b = curve.keys[i + 1];
        const std::string from = Numbers(a.value, count), to = Numbers(b.value, count), start = Hlsl(a.time), stop = Hlsl(b.time);
        const std::string between = curve.interpolation == render::Curve::Interpolation::Step     ? from
                                    : curve.interpolation == render::Curve::Interpolation::Smooth ? "lerp(" + from + ", " + to + ", smoothstep(" + start + ", " + stop + ", " + at + "))"
                                                                                                  : "lerp(" + from + ", " + to + ", saturate((" + at + " - " + start + ") / " + Hlsl(b.time - a.time) + "))";
        text = "(" + at + " < " + stop + " ? " + between + " : " + text + ")";
    }
    return text;
}

}  // namespace

/// The text of a master while it grows, and what its instance gives to it.
struct Materials::Draft {
    std::string code{kContract, sizeof(kContract)};
    Array inputs;
    Object vectors, scalars, textures;
    std::map<std::string, std::string> spaces;  ///< By the file of a layer.
    std::set<std::string> known;                ///< Inputs that several materials share.
    int count = 0;                              ///< Of textures.

    void Input(std::string name, const char* is, Object more = {}) {
        more["name"] = std::move(name);
        more["is"] = is;
        inputs.emplace_back(std::move(more));
    }
    void Once(const std::string& name, const char* is, Object more = {}) {
        if (known.insert(name).second) Input(name, is, std::move(more));
    }
    void Number(const std::string& name, const std::array<float, 4>& value) {
        Input(name, "number");
        vectors[name] = Array{Plain(value[0]), Plain(value[1]), Plain(value[2]), Plain(value[3])};
    }
    /// The files of its layers, each in a space of its own, so that two of them may use the same name. A Custom node is the
    /// body of a function, where a structure can hold functions and a namespace cannot stand.
    void Files(const render::Material& material, const package::Files& files) {
        for (const Layer& layer : material.layers) {
            const auto [found, added] = spaces.emplace(layer.file, "file_" + std::to_string(spaces.size()));
            if (added) code += "struct Of_" + found->second + " {\n" + files.at(layer.file) + "\n} " + found->second + ";\n";
        }
    }
};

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

    Draft draft;
    draft.Files(material, m_files);
    std::string& code = draft.code;
    const auto mentions = [&](const char* field) { return HasLayerWith(material, field); };
    const auto input = [&](std::string name, const char* is, Object more = {}) { draft.Input(std::move(name), is, std::move(more)); };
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

    Layers(draft, material, "", [&](const LayerInput& given, const std::string& name) { return particle({PerParticle::From::Input, &given.value, given.numbers, name}); });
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
                  {"two_sided", material.twoSided}, {"code", std::move(code)}, {"inputs", std::move(draft.inputs)}, {"outputs", std::move(outputs)}};
    static constexpr const char* kNames[] = {"Solid", "Masked", "Alpha", "Glow", "Cover", "Distort"};
    Keep(std::move(master), kNames[static_cast<size_t>(material.blend)], use.instance, draft);
    return use;
}

bool Materials::HasLayerWith(const render::Material& material, const char* field) const {
    return std::any_of(material.layers.begin(), material.layers.end(), [&](const Layer& layer) { return Mentions(m_files.at(layer.file), field); });
}

/// The calls of the layers, one after another. `given`: the text of a value that is no constant.
template <class Function>
void Materials::Layers(Draft& draft, const render::Material& material, const std::string& prefix, const Function& given) {
    std::string& code = draft.code;
    for (size_t i = 0; i < material.layers.size(); ++i) {
        const Layer& layer = material.layers[i];
        const std::string own = prefix + layer.function + "_" + std::to_string(i) + "_";
        // Before the call, because what is given may add to the text.
        std::string call = draft.spaces.at(layer.file) + "." + layer.function + "(l";
        const auto constant = [&](const std::string& name, const std::array<float, 4>& value, int count) {
            draft.Number(name, value);
            call += ", " + name + "." + std::string("xyzw").substr(0, static_cast<size_t>(count));
        };
        for (const LayerInput& one : layer.inputs) {
            const std::string name = own + one.name;
            if (one.numbers > 0) {
                if (IsFixed(one.value)) constant(name, {one.value.from[0], one.value.from[1], one.value.from[2], one.value.from[3]}, one.numbers);
                else call += ", " + given(one, name);
                continue;
            }
            const render::TextureAsset& asset = m_effect.textures[one.texture];
            const std::string slot = "texture_" + std::to_string(draft.count++);
            const std::string file = "T_" + m_name + "_" + UnrealName(asset.id);
            draft.Input(slot, "texture", {{"srgb", asset.srgb}});
            call += ", " + slot + ", " + slot + "Sampler";
            draft.textures[slot] = file;
            m_textures[one.texture] = {{"name", file}, {"file", asset.file}, {"srgb", asset.srgb}, {"tiling", asset.tiling}};
            if (one.channel >= 0) {
                std::array<float, 4> mask{};
                mask[static_cast<size_t>(one.channel)] = 1;
                constant(name + "_channel", mask, 4);
            }
            if (one.sheet) constant(name + "_sheet", {asset.sheet[0], asset.sheet[1], asset.sheet[2], asset.sheet[3]}, 4);
        }
        code += call + ");\n";
    }
}

void Materials::Keep(Object master, const char* kind, const std::string& instance, Draft& draft) {
    const std::string name = std::string("M_UZV_") + kind + "_" + Sha256Hex(json::WriteCanonical(json::Value(master))).substr(0, 12);
    master["name"] = name;
    m_masters.emplace(name, std::move(master));
    Object made{{"name", instance}, {"master", name}, {"vectors", std::move(draft.vectors)}, {"textures", std::move(draft.textures)}};
    if (!draft.scalars.empty()) made["scalars"] = std::move(draft.scalars);
    m_instances.emplace_back(std::move(made));
}

/// A value of a cover, which has no particle that could bring it: `age` is the name of its own in the text, and of what
/// is random it takes the middle.
std::string Materials::Read(Draft& draft, const Setting& setting, int numbers, const std::string& name) const {
    if (setting.form == Setting::Form::Curve) return CurveAt(setting.curve, numbers, "age");
    if (!setting.variable.empty()) {
        const render::Numbers& standard = setting.parameter >= 0 ? m_effect.parameters[static_cast<size_t>(setting.parameter)].value : setting.from;
        const std::string own = "set_" + UnrealName(setting.variable);
        const bool first = draft.known.insert(own).second;
        if (first) draft.Input(own, numbers == 1 ? "scalar" : "number", {{"parameter", setting.variable}});
        if (numbers == 1) {
            draft.scalars[setting.variable] = Plain(standard[0]);
            return own;
        }
        draft.vectors[setting.variable] = Array{Plain(standard[0]), Plain(standard[1]), Plain(standard[2]), Plain(standard[3])};
        return own + "." + std::string("xyzw").substr(0, static_cast<size_t>(numbers));
    }
    std::array<float, 4> value;
    for (size_t i = 0; i < value.size(); ++i) value[i] = setting.form == Setting::Form::Random ? (setting.from[i] + setting.to[i]) / 2 : setting.from[i];
    draft.Number(name, value);
    return name + "." + std::string("xyzw").substr(0, static_cast<size_t>(numbers));
}

std::string Materials::Worn(const std::string& name, const std::vector<Cover>& covers) {
    using gpu::BlendMode;
    using Kind = render::Module::Kind;
    const auto material = [&](const Cover& cover) -> const render::Material& { return m_effect.materials[cover.emitter->renderers[0].material]; };
    const bool lit = std::any_of(covers.begin(), covers.end(), [&](const Cover& cover) { return material(cover).lit; });
    const BlendMode first = material(covers[0]).blend;
    const bool solid = first == BlendMode::Solid || first == BlendMode::Masked;
    Draft draft;
    for (const Cover& cover : covers) draft.Files(material(cover), m_files);
    std::string& code = draft.code;

    // The clock of the game, from the moment that the game has set; or the one that it sets itself.
    draft.Input("now", "time");
    for (const auto& [own, parameter, standard] : {std::tuple{"began", "Began", 0.0}, {"by_hand", "Seconds", -1.0}}) {
        draft.Input(own, "scalar", {{"parameter", parameter}});
        draft.scalars[parameter] = standard;
    }
    draft.Input("uv", "uv");
    for (const char* own : {"vertex_normal", "view"}) draft.Input(own, own);
    code += "float clock = by_hand < 0 ? now - began : by_hand;\nfloat3 base = 0, light = 0, faces_out = normalize(vertex_normal);\nfloat hidden = 0, covered = 0, dull_out = 1, shine_out = 0;\n";

    for (size_t i = 0; i < covers.size(); ++i) {
        const Cover& cover = covers[i];
        const render::Emitter& emitter = *cover.emitter;
        const render::Material& own = material(cover);
        const std::string prefix = "cover_" + std::to_string(i) + "_", period = Hlsl(static_cast<float>(cover.period));
        if (own.blend == BlendMode::Distort) throw package::PackageError("effect.json", "emitter '" + emitter.id + "' bends the picture behind the character, which the material over it cannot do");
        const auto mentions = [&](const char* field) { return HasLayerWith(own, field); };
        const auto field = [&](const char* what, const char* is, const char* otherwise) {
            if (mentions(what)) draft.Once(what, is);
            code += std::string("l.") + what + " = " + (mentions(what) ? what : otherwise) + ";\n";
        };
        code += "{\nfloat seconds = clock - " + Hlsl(static_cast<float>(cover.start)) + ";\n";
        // One that lasts as long as its loop never goes: what moves in it need not begin again with each turn.
        const bool always = cover.again && cover.start <= 0 && IsFixed(emitter.life) && double{emitter.life.from[0]} >= cover.period - 0.001;
        const std::string life = always ? "" : "max(" + Read(draft, emitter.life, 1, prefix + "life") + ", 0.001)";
        if (cover.again && !always) code += "seconds -= floor(seconds / " + period + ") * " + period + ";\n";
        code += "float age = " + (always ? "frac(max(seconds, 0) / " + period + ")" : "saturate(seconds / " + life + ")") + ", there = seconds >= 0" + (always ? "" : " && seconds < " + life) + ";\n";
        code += "Layer l;\nl.uv = l.uv0 = uv.xy;\nl.source = 1;\nl.shape = l.fade = l.cover = 1;\nl.color = 1;\nl.glow = 0;\nl.bump = l.uv0 * 2 - 1;\nl.gloss = 0;\nl.offset = 0;\n";
        code += "l.age = age;\nl.seconds = seconds;\nl.enter = l.leave = l.extent = l.across = l.along = 0;\nl.view = view;\nl.normal = normalize(vertex_normal);\n";
        if (own.twoSided) code += "if (dot(l.normal, l.view) < 0) l.normal = -l.normal;\n";
        if (mentions("random")) {
            draft.Once("random", "scalar", {{"parameter", "Random"}});
            draft.scalars["Random"] = 0.5;
        }
        code += std::string("l.random = ") + (mentions("random") ? "random" : "0") + ";\n";
        code += "l.start_frame = " + (mentions("start_frame") ? Read(draft, emitter.startFrame, 1, prefix + "start_frame") : "0") + ";\n";
        if (solid) code += "l.scene_depth = 1e9;\n";  // what writes depth cannot read it
        else field("scene_depth", "scene_depth", "1e9");
        field("view_depth", "view_depth", "0");
        field("own_position", "own_position", "0");
        field("own_normal", "own_normal", "float3(0, 0, 1)");
        if (mentions("position")) draft.Once("from_camera", "from_camera");
        code += std::string("l.position = ") + (mentions("position") ? "from_camera" : "0") + ";\n";
        Layers(draft, own, prefix, [&](const LayerInput& given, const std::string& input) { return Read(draft, given.value, given.numbers, input); });

        std::string tint = Read(draft, emitter.color, 3, prefix + "color"), strength = Read(draft, emitter.opacity, 1, prefix + "strength");
        for (size_t m = 0; m < emitter.modules.size(); ++m) {
            const render::Module& module = emitter.modules[m];
            const std::string input = prefix + "module_" + std::to_string(m);
            if (module.kind == Kind::ScaleColor) tint += " * " + Read(draft, module.value, 3, input);
            if (module.kind == Kind::ScaleOpacity) strength += " * " + Read(draft, module.value, 1, input);
        }
        for (const render::Share& share : emitter.shares) {
            const render::Parameter& parameter = m_effect.parameters[share.parameter];
            Setting set;
            set.variable = parameter.id;
            set.parameter = static_cast<int>(share.parameter);
            strength += " * saturate((" + Read(draft, set, 1, "") + " - " + Hlsl(share.none) + ") * " + Hlsl(1 / (share.all - share.none)) + ")";
        }

        // As the end of a material for particles, but the blending with what lies below is done here.
        const bool glows = mentions("glow"), covering = own.blend == BlendMode::Cover, adds = own.blend == BlendMode::Additive;
        code += "float strength = there * max(" + strength + ", 0), opacity = saturate(l.shape * l.fade * strength);\nfloat3 color = max(l.color * " + tint + ", 0)" + (solid ? "" : " * opacity") + ", glow = " +
                (glows ? std::string("max(l.glow, 0)") + (solid ? "" : covering ? " * saturate(l.fade * strength)" : " * opacity") : "0") + ";\n";
        code += std::string("float seen = ") + (adds ? "0" : covering ? "opacity * saturate(l.cover)" : "opacity") + ";\n";
        code += std::string("light = glow + ") + (own.lit && !adds ? "" : "color + ") + "light * (1 - seen);\n";
        code += std::string("base = ") + (own.lit && !adds ? "color + " : "") + "base * (1 - seen);\nhidden = seen + hidden * (1 - seen);\n";
        if (own.lit && !adds) {
            code += "covered = opacity + covered * (1 - opacity);\nfloat share = opacity / max(covered, 0.0001);\nfaces_out = lerp(faces_out, l.normal, share);\ndull_out = lerp(dull_out, 1 - saturate(l.gloss), share);\n";
            code += "shine_out = shine_out * (1 - seen) + (l.gloss > 0 ? 0.5 * opacity : 0);\n";
        }
        code += "}\n";
    }

    Array outputs;
    json::Value normal;
    if (lit) {
        const auto output = [&](const char* own, int64_t count, const char* value) {
            outputs.emplace_back(Object{{"name", own}, {"numbers", count}});
            code += std::string(own) + " = " + value + ";\n";
        };
        output("faces", 3, "normalize(faces_out)");
        output("dull", 1, "dull_out");
        output("shine", 1, "shine_out");
        output("own_light", 3, "light");
        code += "return float4(base, hidden);\n";
        normal = Object{{"code", "return faces;\n"}, {"inputs", Array{Object{{"name", "faces"}, {"is", "faces"}}}}};
    } else {
        code += "return float4(light, hidden);\n";
    }
    const std::string instance = "MI_" + m_name + "_" + name;
    Object master{{"makers", kMakers}, {"blend", solid ? kBlends[static_cast<size_t>(first)] : "AlphaComposite"}, {"worn", true}, {"decal", false}, {"volume", false}, {"distorts", false}, {"lit", lit}, {"smoke", false}, {"normal", std::move(normal)},
                  {"two_sided", solid && material(covers[0]).twoSided}, {"code", std::move(code)}, {"inputs", std::move(draft.inputs)}, {"outputs", std::move(outputs)}};
    Keep(std::move(master), solid ? "Body" : "Over", instance, draft);
    return instance;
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
