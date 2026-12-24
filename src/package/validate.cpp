#include "package/validate.h"

#include "core/json_access.h"
#include "core/sha256.h"
#include "package/schema.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <optional>
#include <set>

namespace uzvfx::package {

using namespace json;

namespace {

constexpr char kManifestSchema[] = {
#embed "../../schemas/manifest.schema.json"
};
constexpr char kEffectSchema[] = {
#embed "../../schemas/effect.schema.json"
};
constexpr char kRecipeSchema[] = {
#embed "../../schemas/recipe.schema.json"
};

constexpr const char* kManifest = "manifest.json";
constexpr const char* kEffect = "effect.json";
constexpr const char* kRecipe = "recipe.json";
constexpr size_t kMaxShaderBytes = 64 * 1024;
/// Far beyond any length, time or brightness, and safe in the 32-bit numbers of a GPU.
constexpr double kMaxNumber = 1e9;

// Starting values of gate 5 (docs/analysis/uzvfx-foundation/08-quality-gates.md), until measured.
constexpr size_t kManyEmitters = 8, kManyPasses = 10, kManyTextures = 3;
constexpr double kManyParticles = 250, kManyParticlesInLevel = 400, kManyInOneFrame = 100;

uint32_t BigEndian(std::string_view bytes, size_t at) {
    uint32_t value = 0;
    for (size_t i = 0; i < 4; ++i) value = value << 8 | static_cast<unsigned char>(bytes[at + i]);
    return value;
}

std::string Plain(double value) {
    char text[32];
    std::snprintf(text, sizeof(text), "%g", value);
    return text;
}

class Validator {
public:
    explicit Validator(const Files& files) : m_files(files) {}

    Validation Run() {
        static const Schema manifestSchema({kManifestSchema, sizeof(kManifestSchema)});
        static const Schema effectSchema({kEffectSchema, sizeof(kEffectSchema)});
        static const Schema recipeSchema({kRecipeSchema, sizeof(kRecipeSchema)});
        Schema::Result effect;
        const bool manifestRead = Document(kManifest, manifestSchema, m_out.manifest, true);
        const bool effectRead = Document(kEffect, effectSchema, m_out.effect, true, &effect);
        CheckNumbers(m_out.effect, "");
        Value recipe, report;
        Document(kRecipe, recipeSchema, recipe, false);
        Parse("preview/report.json", report);
        if (manifestRead) CheckManifest(AsObject(m_out.manifest));
        if (manifestRead && effectRead) {
            m_effect = &AsObject(m_out.effect);
            CheckReferences(effect.references);
            // The rest follows the names, so it needs them all to exist.
            if (m_out.errors.empty()) CheckEffect();
        }
        if (!m_out.errors.empty()) m_out.particles = 0;
        return std::move(m_out);
    }

private:
    void Error(std::string file, std::string path, std::string message) { m_out.errors.push_back({std::move(file), std::move(path), std::move(message)}); }
    void Warn(std::string path, std::string message) { m_out.warnings.push_back({kEffect, std::move(path), std::move(message)}); }

    // ── documents ──────────────────────────────────────────────────────────

    bool Parse(const std::string& name, Value& value) {
        const auto file = m_files.find(name);
        if (file == m_files.end()) return false;
        try {
            value = json::Parse(file->second);
            return true;
        } catch (const json::ParseError& error) {
            const std::string before = file->second.substr(0, error.offset());
            const size_t line = before.rfind('\n');
            Error(name, "", "not valid JSON at line " + std::to_string(1 + std::count(before.begin(), before.end(), '\n')) + ", column " +
                                std::to_string(line == std::string::npos ? before.size() + 1 : before.size() - line) + ": " + error.what());
            return false;
        }
    }

    bool Document(const std::string& name, const Schema& schema, Value& value, bool required, Schema::Result* result = nullptr) {
        if (!m_files.contains(name)) {
            if (required) Error(name, "", "is missing");
            return false;
        }
        if (!Parse(name, value)) return false;
        Schema::Result checked = schema.Check(value);
        for (Problem& problem : checked.problems) Error(name, std::move(problem.path), std::move(problem.message));
        const bool valid = checked.problems.empty();
        if (result) *result = std::move(checked);
        return valid;
    }

    void CheckNumbers(const Value& value, const std::string& path) {
        if (value.IsNumber() && std::fabs(AsNumber(value)) > kMaxNumber) Error(kEffect, path, "is beyond " + Plain(kMaxNumber));
        if (value.IsArray()) {
            for (size_t i = 0; i < AsArray(value).size(); ++i) CheckNumbers(AsArray(value)[i], Step(path, i));
        }
        if (value.IsObject()) {
            for (const auto& [key, member] : AsObject(value)) CheckNumbers(member, Step(path, key));
        }
    }

    // ── manifest and files ─────────────────────────────────────────────────

    void CheckManifest(const Object& manifest) {
        std::string prefix = AsText(manifest.at("category")) + "/";
        std::transform(prefix.begin(), prefix.end(), prefix.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        if (!AsText(manifest.at("id")).starts_with(prefix)) Error(kManifest, "/id", "must begin with '" + prefix + "', its category");
        if (Find(manifest, "group") && AsText(manifest.at("category")) != "Spells") Error(kManifest, "/group", "only Spells have an element");

        std::set<std::string> listed;
        const Array& assets = AsArray(manifest.at("assets"));
        for (size_t i = 0; i < assets.size(); ++i) {
            const Object& asset = AsObject(assets[i]);
            const std::string path = Step("/assets", i), &id = AsText(asset.at("id")), &file = AsText(asset.at("file"));
            if (!m_assets.emplace(id, &asset).second) Error(kManifest, path + "/id", "'" + id + "' is used twice");
            if (!listed.insert(file).second) Error(kManifest, path + "/file", "'" + file + "' is listed twice");
            const Object& origin = AsObject(asset.at("origin"));
            if (AsText(origin.at("license")).starts_with("CC-BY") && !origin.contains("author")) {
                Error(kManifest, path + "/origin", "the licence " + AsText(origin.at("license")) + " requires 'author'");
            }
            CheckColor(asset, path);
            const auto found = m_files.find(file);
            if (found == m_files.end()) {
                Error(kManifest, path + "/file", "'" + file + "' is not in the package");
                continue;
            }
            if (Sha256Hex(found->second) != AsText(asset.at("sha256"))) {
                Error(kManifest, path + "/sha256", "is not the hash of '" + file + "'; `pack --update-hashes` writes it after a wanted change");
            }
            CheckContent(asset, path, file, found->second);
        }
        static const std::set<std::string> kKnown = {kManifest, kEffect, kRecipe, "preview/poster.png", "preview/sheet.png", "preview/report.json"};
        for (const auto& [name, bytes] : m_files) {
            if (!kKnown.contains(name) && !listed.contains(name)) Error(name, "", "is not listed in manifest.json");
        }
    }

    void CheckColor(const Object& asset, const std::string& path) {
        const Value* channels = Find(asset, "channels");
        if (!channels || AsText(asset.at("color_space")) != "srgb") return;
        for (const auto& [slot, name] : AsObject(*channels)) {
            static const std::set<std::string> kColors = {"red", "green", "blue", "alpha", "mask"};
            if (!kColors.contains(AsText(name)) || (AsText(name) == "mask" && slot != "a")) {
                Error(kManifest, path + "/color_space", "'" + AsText(name) + "' is data, so the texture must be linear");
            }
        }
    }

    void CheckContent(const Object& asset, const std::string& path, const std::string& file, std::string_view bytes) {
        if (file.ends_with(".glb")) {
            const bool valid = bytes.size() >= 12 && bytes.starts_with("glTF") && bytes.substr(4, 4) == std::string_view("\2\0\0\0", 4) &&
                               std::byteswap(BigEndian(bytes, 8)) == bytes.size();
            if (!valid) Error(file, "", "is not a GLB file of version 2");
        } else if (file.ends_with(".exr")) {
            if (!bytes.starts_with("\x76\x2f\x31\x01")) Error(file, "", "is not an OpenEXR file");
        } else if (file.ends_with(".png")) {
            CheckPng(asset, path, file, bytes);
        } else {
            CheckShader(AsText(asset.at("function")), file, bytes);
        }
    }

    void CheckPng(const Object& asset, const std::string& path, const std::string& file, std::string_view bytes) {
        if (bytes.size() < 33 || !bytes.starts_with("\x89PNG\r\n\x1a\n") || bytes.substr(12, 4) != "IHDR") {
            Error(file, "", "is not a PNG file");
            return;
        }
        const uint32_t width = BigEndian(bytes, 16), height = BigEndian(bytes, 20);
        if (width == 0 || height == 0 || width > 8192 || height > 8192) Error(file, "", "must have 1 to 8192 pixels on each side");
        const int type = bytes[25];
        const std::string_view present = type == 0 ? "r" : type == 2 ? "rgb" : type == 4 ? "ra" : type == 6 ? "rgba" : "";
        if (present.empty()) Error(file, "", "has a palette; only grey and RGB, with or without alpha, are accepted");
        for (const auto& [slot, name] : AsObject(asset.at("channels"))) {
            if (!present.empty() && !present.contains(slot)) Error(kManifest, Step(path + "/channels", slot), "the picture has no channel '" + slot + "'");
        }
        if (AsText(asset.at("kind")) != "flipbook") return;
        const auto columns = std::get<int64_t>(asset.at("columns").data), rows = std::get<int64_t>(asset.at("rows").data);
        if (width % columns != 0 || height % rows != 0) {
            Error(kManifest, path, std::to_string(width) + "x" + std::to_string(height) + " pixels do not divide into " + std::to_string(columns) + "x" + std::to_string(rows) + " frames");
        }
        if (std::get<int64_t>(asset.at("frames").data) > columns * rows) Error(kManifest, path + "/frames", "more frames than columns x rows");
    }

    /// A shader is code. It may not reach outside its own text; the compiler and the time limit of the GPU
    /// deal with the rest.
    void CheckShader(const std::string& function, const std::string& file, std::string_view bytes) {
        if (bytes.size() > kMaxShaderBytes) {
            Error(file, "", "is larger than " + std::to_string(kMaxShaderBytes / 1024) + " KiB");
            return;
        }
        if (!std::all_of(bytes.begin(), bytes.end(), [](char c) { return (c >= ' ' && c <= '~') || c == '\n' || c == '\r' || c == '\t'; })) {
            Error(file, "", "has a character outside plain ASCII");
            return;
        }
        // Lines joined by a backslash first, or they would hide a word.
        std::string text;
        for (size_t i = 0; i < bytes.size(); ++i) {
            if (bytes[i] != '\\') {
                text += bytes[i];
                continue;
            }
            size_t next = i + 1;
            while (next < bytes.size() && (bytes[next] == ' ' || bytes[next] == '\t' || bytes[next] == '\r')) ++next;
            if (next < bytes.size() && bytes[next] == '\n') i = next;
            else text += bytes[i];
        }
        for (const char* word : {"include", "embed", "ResourceDescriptorHeap", "SamplerDescriptorHeap", "register"}) {
            if (text.contains(word)) Error(file, "", std::string("may not contain the word '") + word + "', not even in a comment: a layer receives everything as a parameter");
        }
        if (!text.contains("void " + function + "(")) Error(file, "", "does not define 'void " + function + "(...)'");
    }

    // ── names ──────────────────────────────────────────────────────────────

    void CheckReferences(const std::vector<Reference>& references) {
        for (const Reference& reference : references) {
            m_used[reference.kind].insert(reference.name);
            if (reference.kind == "curve") Components(reference.path, reference.name, reference.components, reference.least);
            else if (reference.kind == "parameter") ParameterComponents(reference.path, reference.name, reference.components, reference.least);
            else if (reference.kind == "attachment") Exists(Section(*m_effect, "attachments").contains(reference.name), reference, "attachment");
            else if (reference.kind == "material") Exists(Section(*m_effect, "materials").contains(reference.name), reference, "material");
            else if (reference.kind == "phase") Exists(Item("phases", reference.name) != nullptr, reference, "phase");
            else if (reference.kind == "emitter") Exists(Item("emitters", reference.name) != nullptr, reference, "emitter");
            else Asset(reference);
        }
    }

    void Exists(bool exists, const Reference& reference, const char* what) {
        if (!exists) Error(kEffect, reference.path, std::string("no ") + what + " is called '" + reference.name + "'");
    }

    void Asset(const Reference& reference) {
        m_used["asset"].insert(reference.name);
        const auto asset = m_assets.find(reference.name);
        const std::string kind = asset == m_assets.end() ? "" : AsText(asset->second->at("kind"));
        if (kind.empty()) Error(kEffect, reference.path, "no asset of manifest.json has the id '" + reference.name + "'");
        else if (kind != reference.kind && !(reference.kind == "texture" && kind == "flipbook")) {
            Error(kEffect, reference.path, "'" + reference.name + "' is a " + kind + ", not a " + reference.kind);
        }
    }

    /// The item of a list of the effect with this id.
    const Object* Item(const char* list, const std::string& id) const {
        for (const Value& item : AsArray(m_effect->at(list))) {
            if (AsText(AsObject(item).at("id")) == id) return &AsObject(item);
        }
        return nullptr;
    }

    void Components(const std::string& path, const std::string& name, int wanted, std::optional<double> least = {}) {
        m_used["curve"].insert(name);
        const Value* curve = Find(Section(*m_effect, "curves"), name);
        if (!curve) {
            Error(kEffect, path, "no curve is called '" + name + "'");
            return;
        }
        const Array& keys = AsArray(AsObject(*curve).at("keys"));
        const size_t has = AsArray(keys.front()).size() - 1;
        if (wanted != 0 && has != static_cast<size_t>(wanted)) {
            Error(kEffect, path, "the curve '" + name + "' has " + std::to_string(has) + " values per key, and " + std::to_string(wanted) + " are needed");
        }
        if (least && std::any_of(keys.begin(), keys.end(), [&](const Value& key) { return AsNumber(AsArray(key)[1]) < *least; })) {
            Error(kEffect, path, "the curve '" + name + "' goes below " + Plain(*least));
        }
    }

    void ParameterComponents(const std::string& path, const std::string& name, int wanted, std::optional<double> least = {}) {
        m_used["parameter"].insert(name);
        const Value* parameter = Find(Section(*m_effect, "parameters"), name);
        if (!parameter) {
            Error(kEffect, path, "no parameter is called '" + name + "'");
            return;
        }
        const std::string& type = AsText(AsObject(*parameter).at("type"));
        if ((type == "float" ? 1 : 3) != wanted) Error(kEffect, path, "the parameter '" + name + "' is a " + type + ", which does not fit here");
        else if (least && AsNumber(AsObject(*parameter).at("min")) < *least) Error(kEffect, path, "the parameter '" + name + "' can go below " + Plain(*least));
    }

    // ── effect ─────────────────────────────────────────────────────────────

    void CheckEffect() {
        const Object& bounds = AsObject(m_effect->at("bounds"));
        for (size_t axis = 0; axis < 3; ++axis) {
            if (AsNumber(AsArray(bounds.at("min"))[axis]) >= AsNumber(AsArray(bounds.at("max"))[axis])) Error(kEffect, "/bounds", "min must be below max on every axis");
        }
        for (const auto& [name, value] : Section(*m_effect, "parameters")) {
            const Object& parameter = AsObject(value);
            if (AsText(parameter.at("type")) != "float") continue;
            const double least = AsNumber(parameter.at("min")), most = AsNumber(parameter.at("max")), standard = AsNumber(parameter.at("default"));
            if (!(least < most && least <= standard && standard <= most)) Error(kEffect, Step("/parameters", name), "needs min < max, and a default between them");
            const Value* preview = Find(parameter, "preview");
            const Value* curve = preview ? Find(Section(*m_effect, "curves"), AsText(*preview)) : nullptr;
            const Array none;
            for (const Value& key : curve ? AsArray(AsObject(*curve).at("keys")) : none) {
                const double given = AsNumber(AsArray(key)[1]);
                if (given >= least && given <= most) continue;
                Error(kEffect, Step("/parameters", name) + "/preview", "the curve '" + AsText(*preview) + "' goes to " + Plain(given) + ", which is not between min and max");
                break;
            }
        }
        for (const auto& [name, value] : Section(*m_effect, "curves")) CheckCurve(name, AsObject(value));
        CheckPhases();
        for (const auto& [name, value] : Section(*m_effect, "materials")) CheckMaterial(name, AsObject(value));
        CheckEmitters();
        CheckTiers();
        CheckUnused();
    }

    void CheckCurve(const std::string& name, const Object& curve) {
        const Array& keys = AsArray(curve.at("keys"));
        const std::string path = Step("/curves", name) + "/keys";
        for (size_t i = 0; i < keys.size(); ++i) {
            if (AsArray(keys[i]).size() != AsArray(keys[0]).size()) Error(kEffect, Step(path, i), "has another number of values than the first key");
            if (i > 0 && AsNumber(AsArray(keys[i])[0]) <= AsNumber(AsArray(keys[i - 1])[0])) Error(kEffect, Step(path, i), "its time is not after the key before it");
        }
        if (AsNumber(AsArray(keys.front())[0]) != 0 || AsNumber(AsArray(keys.back())[0]) != 1) Error(kEffect, path, "the first key must be at time 0 and the last at time 1");
    }

    void CheckPhases() {
        const Array& phases = AsArray(m_effect->at("phases"));
        const double duration = AsNumber(m_effect->at("duration"));
        std::set<std::string> ids;
        for (size_t i = 0; i < phases.size(); ++i) {
            const Object& phase = AsObject(phases[i]);
            const std::string path = Step("/phases", i), &id = AsText(phase.at("id"));
            if (!ids.insert(id).second) Error(kEffect, path + "/id", "'" + id + "' is used twice");
            const Value& start = phase.at("start");
            if (start.IsNumber() && AsNumber(start) + AsNumber(phase.at("duration")) > duration * 1.000001) Error(kEffect, path, "ends after the duration of the effect");
            if (!m_used["phase"].contains(id)) Warn(path, "no emitter belongs to the phase '" + id + "'");
        }
    }

    void CheckMaterial(const std::string& name, const Object& material) {
        static constexpr std::array<std::string_view, 6> kStages = {"coordinates", "source", "shape", "color", "fade", "output"};
        const Array& layers = AsArray(material.at("layers"));
        const std::string base = Step("/materials", name) + "/layers";
        std::set<std::string> textures;
        size_t reached = 0;
        for (size_t i = 0; i < layers.size(); ++i) {
            const Object& use = AsObject(layers[i]);
            const std::string path = Step(base, i), &id = AsText(use.at("layer"));
            const Object& layer = *m_assets.at(id);
            const size_t stage = static_cast<size_t>(std::find(kStages.begin(), kStages.end(), AsText(layer.at("stage"))) - kStages.begin());
            if (stage < reached) Error(kEffect, path, "'" + id + "' belongs to the stage " + std::string(kStages[stage]) + ", which comes before " + std::string(kStages[reached]));
            reached = std::max(reached, stage);
            const Object& inputs = Section(use, "inputs");
            std::set<std::string> declared;
            for (const Value& item : AsArray(layer.at("inputs"))) {
                const std::string& input = AsText(AsObject(item).at("name"));
                declared.insert(input);
                const Value* value = Find(inputs, input);
                if (!value) Error(kEffect, path + "/inputs", "'" + input + "' is missing; '" + id + "' needs it");
                else CheckInput(Step(path + "/inputs", input), AsText(AsObject(item).at("type")), *value, textures);
            }
            for (const auto& [input, value] : inputs) {
                if (!declared.contains(input)) Error(kEffect, Step(path + "/inputs", input), "'" + id + "' has no input with this name");
            }
        }
        if (textures.size() > kManyTextures) Warn(Step("/materials", name), std::to_string(textures.size()) + " textures; more than " + std::to_string(kManyTextures) + " is expensive");
    }

    void CheckInput(const std::string& path, const std::string& type, const Value& value, std::set<std::string>& textures) {
        const auto* form = std::get_if<Object>(&value.data);
        const Value* texture = form ? Find(*form, "texture") : nullptr;
        if (type == "texture" || type == "channel" || type == "flipbook" || type == "book") {
            const bool whole = type == "texture" || type == "book";
            const Value* channel = form ? Find(*form, "channel") : nullptr;
            if (!texture || whole == (channel != nullptr)) {
                Error(kEffect, path, whole ? "must be {\"texture\": id}" : "must be {\"texture\": id, \"channel\": name}");
                return;
            }
            textures.insert(AsText(*texture));
            if ((type == "flipbook" || type == "book") && AsText(m_assets.at(AsText(*texture))->at("kind")) != "flipbook") Error(kEffect, path, "'" + AsText(*texture) + "' is a texture, not a flipbook");
            if (!channel) return;
            for (const auto& [slot, name] : AsObject(m_assets.at(AsText(*texture))->at("channels"))) {
                if (name == *channel) return;
            }
            Error(kEffect, path, "'" + AsText(*texture) + "' has no channel called '" + AsText(*channel) + "'");
            return;
        }
        const int wanted = type == "float" ? 1 : type.back() - '0';
        if (texture) Error(kEffect, path, "must be a " + type + ", not a texture");
        else if (const Value* curve = form ? Find(*form, "curve") : nullptr) Components(path, AsText(*curve), wanted);
        else if (const Value* parameter = form ? Find(*form, "parameter") : nullptr) ParameterComponents(path, AsText(*parameter), wanted);
        else {
            // A number and a random range have one value; a list says how many.
            const size_t has = value.IsArray() ? AsArray(value).size() : 1;
            if (has != static_cast<size_t>(wanted)) Error(kEffect, path, "must have " + std::to_string(wanted) + (wanted == 1 ? " value" : " values") + ", not " + std::to_string(has));
        }
    }

    /// The largest number a value can take. The schema has checked that names exist.
    double Largest(const Value& value) const {
        if (value.IsNumber()) return AsNumber(value);
        const Object& form = AsObject(value);
        if (const Value* random = Find(form, "random")) return AsNumber(AsArray(*random)[1]);
        if (const Value* parameter = Find(form, "parameter")) return AsNumber(AsObject(Section(*m_effect, "parameters").at(AsText(*parameter))).at("max"));
        double most = 0;
        for (const Value& key : AsArray(AsObject(Section(*m_effect, "curves").at(AsText(form.at("curve")))).at("keys"))) most = std::max(most, AsNumber(AsArray(key)[1]));
        return most;
    }

    void CheckEmitters() {
        const Array& emitters = AsArray(m_effect->at("emitters"));
        std::set<std::string> ids;
        size_t passes = 0;
        double total = 0;
        for (size_t i = 0; i < emitters.size(); ++i) {
            const Object& emitter = AsObject(emitters[i]);
            const std::string path = Step("/emitters", i), &id = AsText(emitter.at("id"));
            if (!ids.insert(id).second) Error(kEffect, path + "/id", "'" + id + "' is used twice");
            CheckSpawn(path + "/spawn", emitter);
            if (!IsStandIn(emitter)) {
                passes += AsArray(emitter.at("render")).size();
                total += Most(emitter);
                CheckCover(path, emitter);
            }
            const Value* shares = Find(emitter, "share");
            for (size_t s = 0; shares && s < AsArray(*shares).size(); ++s) {
                const Object& share = AsObject(AsArray(*shares)[s]);
                const Value *none = Find(share, "none"), *all = Find(share, "all");
                if ((none ? AsNumber(*none) : 0) == (all ? AsNumber(*all) : 1)) Error(kEffect, Step(path + "/share", s), "none and all are the same value");
            }
            CheckShape(path + "/init", Section(emitter, "init"));
            for (size_t r = 0; r < AsArray(emitter.at("render")).size(); ++r) {
                const Object& renderer = AsObject(AsArray(emitter.at("render"))[r]);
                const std::string& kind = AsText(renderer.at("kind"));
                if (kind != "decal" && kind != "volume") continue;
                const std::string& blend = AsText(AsObject(Section(*m_effect, "materials").at(AsText(renderer.at("material")))).at("blend"));
                if (blend == "solid" || blend == "masked") Error(kEffect, Step(path + "/render", r) + "/material", "a " + kind + " cannot be " + blend + "; use alpha, additive or cover");
            }
            if (const Value* modules = Find(emitter, "simulate")) {
                for (size_t m = 0; m < AsArray(*modules).size(); ++m) {
                    const Value* axis = Find(AsObject(AsArray(*modules)[m]), "axis");
                    if (axis && IsZero(*axis)) Error(kEffect, Step(path + "/simulate", m) + "/axis", "has no direction");
                }
            }
        }
        m_out.particles = static_cast<int64_t>(std::ceil(std::min(total, 1e15)));
        const bool level = AsText(AsObject(m_out.manifest).at("category")) == "Biomes";
        if (emitters.size() > kManyEmitters) Warn("/emitters", std::to_string(emitters.size()) + " emitters; more than " + std::to_string(kManyEmitters) + " is unusual");
        if (passes > kManyPasses) Warn("/emitters", std::to_string(passes) + " render passes; more than " + std::to_string(kManyPasses) + " is unusual");
        if (total > (level ? kManyParticlesInLevel : kManyParticles)) Warn("/emitters", "up to about " + Plain(std::ceil(total)) + " particles at once; more than " + Plain(level ? kManyParticlesInLevel : kManyParticles) + " is unusual");
    }

    /// The most particles that it can have alive.
    double Most(const Object& emitter) const {
        const Object& spawn = AsObject(emitter.at("spawn"));
        const bool loop = std::get<bool>(m_effect->at("loop").data);
        const double life = Largest(emitter.at("life")), phase = AsNumber(Item("phases", AsText(emitter.at("phase")))->at("duration"));
        if (const Value* from = Find(spawn, "from")) {
            const Object& leader = *Item("emitters", AsText(*from));
            if (Find(AsObject(leader.at("spawn")), "from")) return 0;  // an error, and maybe a circle
            const Value* stream = Find(AsObject(leader.at("spawn")), "rate");
            const double leads = Largest(leader.at("life"));
            if (const Value* rate = Find(spawn, "rate")) return Most(leader) * AsNumber(*rate) * (stream ? life : std::min(life, leads));
            return AsNumber(spawn.at("count")) * (stream ? Largest(*stream) * life : Most(leader));
        }
        if (const Value* count = Find(spawn, "count")) return Largest(*count) * (loop ? std::ceil(life / AsNumber(m_effect->at("duration"))) : 1);
        const Value *delay = Find(spawn, "delay"), *duration = Find(spawn, "duration");
        const double window = duration ? AsNumber(*duration) : phase - (delay ? AsNumber(*delay) : 0);
        return Largest(spawn.at("rate")) * (loop ? life : std::min(life, window));
    }

    static bool IsStandIn(const Object& emitter) {
        const Value* is = Find(emitter, "stand_in");
        return is && std::get<bool>(is->data);
    }

    /// What is drawn on the mesh of the carrier lies over the character in the game, so it can only be where that is.
    void CheckCover(const std::string& path, const Object& emitter) {
        size_t covers = 0;
        const Array& renderers = AsArray(emitter.at("render"));
        for (size_t r = 0; r < renderers.size(); ++r) {
            const Object& renderer = AsObject(renderers[r]);
            const Value* mesh = Find(renderer, "mesh");
            const Value* carrier = mesh ? Find(*m_assets.at(AsText(*mesh)), "carrier") : nullptr;
            if (!carrier || !std::get<bool>(carrier->data)) continue;
            ++covers;
            const std::string& blend = AsText(AsObject(Section(*m_effect, "materials").at(AsText(renderer.at("material")))).at("blend"));
            if (blend == "solid" || blend == "masked") Error(kEffect, Step(path + "/render", r) + "/material", "covers the character that carries the effect and cannot be " + blend + "; use alpha, additive or cover, or make the emitter a stand_in");
        }
        if (covers == 0) return;
        if (covers < renderers.size()) Error(kEffect, path + "/render", "a cover of the character needs an emitter of its own");
        if (AsText(emitter.at("space")) != "local") Error(kEffect, path + "/space", "a cover moves with its character, so it must be local");
        for (const char* key : {"shape", "position", "velocity", "scale", "orientation"}) {
            if (Section(emitter, "init").contains(key)) Error(kEffect, path + "/init/" + key, "a cover lies on its character and cannot be placed");
        }
        const Value* modules = Find(emitter, "simulate");
        for (size_t m = 0; modules && m < AsArray(*modules).size(); ++m) {
            const std::string& module = AsText(AsObject(AsArray(*modules)[m]).at("module"));
            if (module != "scale_opacity" && module != "scale_color") Error(kEffect, Step(path + "/simulate", m), "a cover lies on its character and cannot be moved");
        }
    }

    /// Checks what is asked of the emitter that these particles come from.
    void CheckLeader(const std::string& path, const Object& emitter, const Object& spawn) {
        const std::string &name = AsText(spawn.at("from")), &at = AsText(spawn.at("at")), from = path + "/from";
        const Object& leader = *Item("emitters", name);
        if (Find(AsObject(leader.at("spawn")), "from")) {
            Error(kEffect, from, "'" + name + "' comes from another emitter itself; only one that does not can be named");
            return;
        }
        for (const char* key : {"phase", "space"}) {
            if (leader.at(key) != emitter.at(key)) Error(kEffect, from, "'" + name + "' has another " + key + "; both need the same");
        }
        if (IsStandIn(leader) && !IsStandIn(emitter)) Error(kEffect, from, "'" + name + "' only stands in for something and is not in the game");
        const Value* modules = Find(leader, "simulate");
        const auto collides = [](const Value& module) { return AsText(AsObject(module).at("module")) == "collide"; };
        if (at == "hit" && !(modules && std::any_of(AsArray(*modules).begin(), AsArray(*modules).end(), collides))) Error(kEffect, from, "'" + name + "' never hits anything: it has no module 'collide'");
        const Value& life = leader.at("life");
        if (at == "path" && life.IsObject() && Find(AsObject(life), "parameter")) Error(kEffect, from, "the life of '" + name + "' is a parameter, but how many are born depends on it");
        const Array& renderers = AsArray(emitter.at("render"));
        for (size_t r = 0; r < renderers.size(); ++r) {
            if (AsText(AsObject(renderers[r]).at("kind")) == "ribbon") Error(kEffect, Step(path.substr(0, path.rfind('/')) + "/render", r), "a ribbon would join what comes from different particles");
        }
    }

    /// Checks the times of a spawn.
    void CheckSpawn(const std::string& path, const Object& emitter) {
        const Object& spawn = AsObject(emitter.at("spawn"));
        if (Find(spawn, "from")) return CheckLeader(path, emitter, spawn);
        const double phase = AsNumber(Item("phases", AsText(emitter.at("phase")))->at("duration"));
        const Value* delay = Find(spawn, "delay");
        const double start = delay ? AsNumber(*delay) : 0;
        if (start >= phase) Error(kEffect, path + "/delay", "is not inside the phase, which lasts " + Plain(phase) + " s");
        if (const Value* count = Find(spawn, "count")) {
            const double most = Largest(*count);
            if (most > kManyInOneFrame) Warn(path + "/count", Plain(most) + " particles in one frame; spread them over several");
            return;
        }
        const Value* duration = Find(spawn, "duration");
        const double window = duration ? AsNumber(*duration) : phase - start;
        if (start + window > phase * 1.000001) Error(kEffect, path + "/duration", "ends after the phase, which lasts " + Plain(phase) + " s");
    }

    static bool IsZero(const Value& vector) {
        return std::all_of(AsArray(vector).begin(), AsArray(vector).end(), [](const Value& v) { return AsNumber(v) == 0; });
    }

    void CheckShape(const std::string& path, const Object& init) {
        const Object& shape = Section(init, "shape");
        if (const Value* inner = Find(shape, "inner_radius"); inner && AsNumber(*inner) > AsNumber(shape.at("radius"))) Error(kEffect, path + "/shape/inner_radius", "is larger than the radius");
        if (const Value* tube = Find(shape, "tube_radius"); tube && AsNumber(*tube) > AsNumber(shape.at("radius"))) Error(kEffect, path + "/shape/tube_radius", "is larger than the radius");
        const Value* velocity = Find(init, "velocity");
        for (size_t i = 0; velocity && i < AsArray(*velocity).size(); ++i) {
            const Value* direction = Find(AsObject(AsArray(*velocity)[i]), "direction");
            if (direction && IsZero(*direction)) Error(kEffect, Step(path + "/velocity", i) + "/direction", "has no direction");
        }
    }

    void CheckTiers() {
        for (const auto& [level, value] : Section(*m_effect, "tiers")) {
            const Object& tier = AsObject(value);
            const std::string path = Step("/tiers", level);
            const Value* disabled = Find(tier, "disable");
            for (size_t i = 0; disabled && i < AsArray(*disabled).size(); ++i) {
                const std::string& id = AsText(AsArray(*disabled)[i]);
                if (AsText(Item("emitters", id)->at("importance")) == "gameplay") Error(kEffect, Step(path + "/disable", i), "'" + id + "' has gameplay importance and must always show");
            }
            for (const auto& [name, other] : Section(tier, "materials")) {
                if (!Section(*m_effect, "materials").contains(name)) Error(kEffect, Step(path + "/materials", name), "no material is called '" + name + "'");
            }
        }
    }

    void CheckUnused() {
        const std::pair<const char*, const char*> sections[] = {{"curves", "curve"}, {"parameters", "parameter"}, {"attachments", "attachment"}, {"materials", "material"}};
        for (const auto& [section, kind] : sections) {
            for (const auto& [name, value] : Section(*m_effect, section)) {
                if (!m_used[kind].contains(name)) Warn(Step(std::string("/") + section, name), "nothing uses it");
            }
        }
        for (const auto& [id, asset] : m_assets) {
            if (!m_used["asset"].contains(id)) m_out.warnings.push_back({kManifest, "/assets", "nothing uses '" + id + "'"});
        }
    }

    const Files& m_files;
    Validation m_out;
    const Object* m_effect = nullptr;
    std::map<std::string, const Object*> m_assets;
    std::map<std::string, std::set<std::string>, std::less<>> m_used;
};

}  // namespace

Validation Validate(const Files& files) { return Validator(files).Run(); }

std::string Shelf(const json::Object& manifest) {
    const Value* group = Find(manifest, "group");
    return AsText(manifest.at("category")) + (group ? "/" + AsText(*group) : "");
}

}  // namespace uzvfx::package
