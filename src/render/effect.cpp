#include "render/effect.h"

#include "core/json_access.h"
#include "core/xxhash64.h"

#include <algorithm>
#include <cmath>
#include <span>

namespace uzvfx::render {

using namespace json;

uint32_t Mix(uint32_t a, uint32_t b) {
    uint32_t x = a * kMix[0] ^ b;
    x = (x ^ x >> 16) * kMix[1];
    x = (x ^ x >> 15) * kMix[2];
    return x ^ x >> 16;
}

float Chance(uint32_t identity, uint32_t slot) { return static_cast<float>(Mix(identity, slot) >> 8) / 16777216.0f; }

Numbers Curve::At(float time) const {
    if (time <= keys.front().time) return keys.front().value;
    if (time >= keys.back().time) return keys.back().value;
    size_t next = 1;
    while (keys[next].time <= time) ++next;
    const Key &a = keys[next - 1], &b = keys[next];
    if (interpolation == Interpolation::Step) return a.value;
    float k = (time - a.time) / (b.time - a.time);
    if (interpolation == Interpolation::Smooth) k = k * k * (3 - 2 * k);
    Numbers out;
    for (size_t i = 0; i < 4; ++i) out[i] = a.value[i] + (b.value[i] - a.value[i]) * k;
    return out;
}

Numbers Setting::At(float time, uint32_t identity) const {
    if (form == Form::Constant) return from;
    if (form == Form::Curve) return curve.At(time);
    Numbers out;
    for (uint32_t i = 0; i < 4; ++i) out[i] = from[i] + (to[i] - from[i]) * Chance(identity, slot + i);
    return out;
}

float Setting::Largest() const {
    if (form != Form::Curve) return form == Form::Random ? to[0] : from[0];
    float most = 0;
    for (const Curve::Key& key : curve.keys) most = std::max(most, key.value[0]);
    return most;
}

namespace {

uint32_t HashOf(std::string_view text) { return static_cast<uint32_t>(Xxh64(std::as_bytes(std::span(text)))); }

float Number(const json::Value& value) { return static_cast<float>(AsNumber(value)); }
float Number(const Object& object, std::string_view key, float standard) {
    const json::Value* found = Find(object, key);
    return found ? Number(*found) : standard;
}

/// A number, or a list of up to 4. The rest is 0.
Numbers List(const json::Value& value) {
    Numbers out{};
    if (value.IsNumber()) out[0] = Number(value);
    else {
        for (size_t i = 0; i < std::min<size_t>(4, AsArray(value).size()); ++i) out[i] = Number(AsArray(value)[i]);
    }
    return out;
}
Vec3 Vector(const json::Value& value) {
    const Numbers v = List(value);
    return {v[0], v[1], v[2]};
}

Setting Constant(float x, float y = 0, float z = 0) {
    Setting value;
    value.from = {x, y, z, 0};
    return value;
}

template <class Item>
size_t IndexOf(const std::vector<Item>& items, const std::string& id) {
    return static_cast<size_t>(std::find_if(items.begin(), items.end(), [&](const Item& item) { return item.id == id; }) - items.begin());
}

/// The place of `name` in a list of spellings.
template <class Kind>
Kind Among(const std::string& name, std::initializer_list<std::string_view> spellings) {
    return static_cast<Kind>(std::find(spellings.begin(), spellings.end(), name) - spellings.begin());
}

class Loader {
public:
    explicit Loader(const package::Validation& checked) : m_effect(AsObject(checked.effect)), m_manifest(AsObject(checked.manifest)) {}

    Effect Load() {
        m_out.duration = AsNumber(m_effect.at("duration"));
        m_out.loop = std::get<bool>(m_effect.at("loop").data);
        m_out.seed = static_cast<uint32_t>(std::get<int64_t>(m_effect.at("seed").data));
        m_out.boundsMin = Vector(AsObject(m_effect.at("bounds")).at("min"));
        m_out.boundsMax = Vector(AsObject(m_effect.at("bounds")).at("max"));
        for (const json::Value& item : AsArray(m_effect.at("phases"))) {
            const Object& phase = AsObject(item);
            const json::Value& start = phase.at("start");
            m_out.phases.push_back({AsText(phase.at("id")), start.IsNumber() ? AsNumber(start) : 0, AsNumber(phase.at("duration")), start.IsNumber() ? "" : AsText(AsObject(start).at("event"))});
        }
        for (const json::Value& item : AsArray(m_manifest.at("assets"))) LoadAsset(AsObject(item));
        for (const auto& [id, value] : Section(m_effect, "materials")) m_out.materials.push_back(LoadMaterial(id, AsObject(value)));
        for (const json::Value& item : AsArray(m_effect.at("emitters"))) m_out.emitters.push_back(LoadEmitter(AsObject(item)));
        for (Emitter& emitter : m_out.emitters) {
            if (!emitter.from) continue;
            const json::Object& spawn = AsObject(AsObject(AsArray(m_effect.at("emitters"))[static_cast<size_t>(&emitter - m_out.emitters.data())]).at("spawn"));
            emitter.from->leader = IndexOf(m_out.emitters, AsText(spawn.at("from")));
            if (emitter.from->at != Origin::At::Path) continue;
            const double longest = m_out.emitters[emitter.from->leader].life.Largest();
            emitter.from->count = static_cast<uint32_t>(std::max(1.0, std::ceil(longest * emitter.from->rate - 1e-3)));
        }
        return std::move(m_out);
    }

private:
    /// `place` names the value inside its emitter or material, for its random numbers.
    Setting Read(const json::Value& value, const std::string& place) const {
        Setting out;
        out.slot = HashOf(place);
        if (!value.IsObject()) {
            out.from = List(value);
            return out;
        }
        const Object& form = AsObject(value);
        if (const json::Value* random = Find(form, "random")) {
            out.form = Setting::Form::Random;
            out.from = List(AsArray(*random)[0]);
            out.to = List(AsArray(*random)[1]);
        } else if (const json::Value* curve = Find(form, "curve")) {
            out.form = Setting::Form::Curve;
            const Object& source = AsObject(Section(m_effect, "curves").at(AsText(*curve)));
            out.curve.interpolation = Among<Curve::Interpolation>(AsText(source.at("interpolation")), {"smooth", "linear", "step"});
            for (const json::Value& item : AsArray(source.at("keys"))) {
                const Array& key = AsArray(item);
                Curve::Key& added = out.curve.keys.emplace_back();
                added.time = Number(key[0]);
                for (size_t i = 1; i < key.size(); ++i) added.value[i - 1] = Number(key[i]);
            }
        } else if (const json::Value* parameter = Find(form, "parameter")) {
            out.variable = AsText(*parameter);
            out.from = List(AsObject(Section(m_effect, "parameters").at(out.variable)).at("default"));
        } else {
            const std::string& attachment = AsText(form.at("attachment"));
            out.variable = kAttachmentPrefix + attachment;
            out.from = List(AsObject(Section(m_effect, "attachments").at(attachment)).at("position"));
        }
        return out;
    }
    Setting Read(const Object& object, const std::string& key, const Setting& standard, const std::string& place) const {
        const json::Value* found = Find(object, key);
        return found ? Read(*found, place + "/" + key) : standard;
    }

    void LoadAsset(const Object& asset) {
        const std::string &kind = AsText(asset.at("kind")), &id = AsText(asset.at("id")), &file = AsText(asset.at("file"));
        if (kind == "mesh") m_out.meshes.push_back({id, file});
        if (kind == "layer") m_layers[id] = &asset;
        if (kind != "texture" && kind != "flipbook") return;
        TextureAsset texture;
        texture.id = id;
        texture.file = file;
        texture.srgb = AsText(asset.at("color_space")) == "srgb";
        if (kind == "texture") {
            texture.tiling = std::get<bool>(asset.at("tiling").data);
        } else {
            const float speed = std::get<bool>(asset.at("loop").data) ? Number(asset.at("fps")) : 0;
            texture.sheet = {Number(asset.at("columns")), Number(asset.at("rows")), Number(asset.at("frames")), speed};
        }
        m_channels[id] = &AsObject(asset.at("channels"));
        m_out.textures.push_back(std::move(texture));
    }

    Material LoadMaterial(const std::string& id, const Object& source) const {
        Material material;
        material.id = id;
        material.blend = *gpu::ParseBlendMode(AsText(source.at("blend")));
        if (const json::Value* lighting = Find(source, "lighting")) material.lit = AsText(*lighting) == "lit";
        if (const json::Value* sides = Find(source, "two_sided")) material.twoSided = std::get<bool>(sides->data);
        for (const json::Value& item : AsArray(source.at("layers"))) {
            const Object& use = AsObject(item);
            const Object& asset = *m_layers.at(AsText(use.at("layer")));
            const std::string place = "layer " + std::to_string(material.layers.size());
            Layer& layer = material.layers.emplace_back();
            layer.id = AsText(use.at("layer"));
            layer.file = AsText(asset.at("file"));
            layer.function = AsText(asset.at("function"));
            for (const json::Value& declared : AsArray(asset.at("inputs"))) {
                const std::string &name = AsText(AsObject(declared).at("name")), &type = AsText(AsObject(declared).at("type"));
                const json::Value& given = Section(use, "inputs").at(name);
                LayerInput& input = layer.inputs.emplace_back();
                input.name = name;
                if (type.starts_with("float")) {
                    input.numbers = type == "float" ? 1 : type.back() - '0';
                    input.value = Read(given, place + "/" + name);
                    continue;
                }
                const std::string& texture = AsText(AsObject(given).at("texture"));
                input.texture = IndexOf(m_out.textures, texture);
                input.sheet = type == "flipbook" || type == "book";
                if (const json::Value* channel = Find(AsObject(given), "channel")) {
                    for (const auto& [slot, holds] : *m_channels.at(texture)) {
                        if (holds == *channel) input.channel = static_cast<int>(std::string_view("rgba").find(slot));
                    }
                }
            }
        }
        return material;
    }

    Emitter LoadEmitter(const Object& source) const {
        Emitter emitter;
        emitter.id = AsText(source.at("id"));
        emitter.seed = Mix(m_out.seed, HashOf(emitter.id)) >> 1;
        emitter.phase = IndexOf(m_out.phases, AsText(source.at("phase")));
        emitter.local = AsText(source.at("space")) == "local";
        const Object& spawn = AsObject(source.at("spawn"));
        if (spawn.contains("from")) {
            Origin& from = emitter.from.emplace();
            from.at = Among<Origin::At>(AsText(spawn.at("at")), {"hit", "death", "path"});
            if (from.at == Origin::At::Path) from.rate = AsNumber(spawn.at("rate"));
            else from.count = static_cast<uint32_t>(AsNumber(spawn.at("count")));
            from.velocity = Number(spawn, "inherit_velocity", 0);
            if (const json::Value* color = Find(spawn, "inherit_color")) from.color = std::get<bool>(color->data);
        } else {
            emitter.continuous = spawn.contains("rate");
            emitter.amount = Read(spawn.at(emitter.continuous ? "rate" : "count"), "amount");
            emitter.delay = Number(spawn, "delay", 0);
            emitter.window = m_out.phases[emitter.phase].duration - emitter.delay;
            if (const json::Value* duration = Find(spawn, "duration")) emitter.window = AsNumber(*duration);
        }
        emitter.life = Read(source.at("life"), "life");

        const Object& init = Section(source, "init");
        const Object& shape = Section(init, "shape");
        if (!shape.empty()) {
            emitter.shape.kind = Among<Shape::Kind>(AsText(shape.at("kind")), {"point", "disc", "sphere", "box", "line", "cylinder", "cone", "torus", "grid"});
            emitter.shape.radius = Number(shape, "radius", 0);
            emitter.shape.innerRadius = Number(shape, "inner_radius", 0);
            emitter.shape.tubeRadius = Number(shape, "tube_radius", 0);
            emitter.shape.height = Number(shape, "height", 0);
            emitter.shape.arc = Number(shape, "arc", 360) * kPi / 180;
            emitter.shape.slope = std::tan(Number(shape, "angle", 0) * kPi / 180);
            if (const json::Value* count = Find(shape, "count")) {
                for (size_t axis = 0; axis < 3; ++axis) emitter.shape.count[axis] = static_cast<uint32_t>(AsNumber(AsArray(*count)[axis]));
            }
            if (const json::Value* size = Find(shape, "size")) emitter.shape.size = Vector(*size);
            emitter.shape.from = Read(shape, "from", {}, "shape");
            emitter.shape.to = Read(shape, "to", {}, "shape");
        }
        emitter.position = Read(init, "position", {}, "init");
        if (const json::Value* velocity = Find(init, "velocity")) {
            for (const json::Value& item : AsArray(*velocity)) {
                const Object& part = AsObject(item);
                const std::string place = "velocity " + std::to_string(emitter.velocity.size());
                Velocity& added = emitter.velocity.emplace_back();
                added.outward = AsText(part.at("kind")) == "outward";
                if (!added.outward) added.direction = Normalize(Vector(part.at("direction")));
                added.angle = Number(part, "angle", 0) * kPi / 180;
                added.speed = Read(part.at("speed"), place);
            }
        }
        const json::Value* size = Find(init, "size");
        emitter.square = !(size && size->IsObject() && AsObject(*size).contains("width"));
        if (emitter.square) {
            emitter.width = Read(init, "size", Constant(10), "init");
        } else {
            emitter.width = Read(AsObject(*size).at("width"), "width");
            emitter.height = Read(AsObject(*size).at("height"), "height");
        }
        emitter.scale = Read(init, "scale", Constant(1), "init");
        emitter.rotation = Read(init, "rotation", {}, "init");
        emitter.orientation = Read(init, "orientation", {}, "init");
        emitter.color = Read(init, "color", Constant(1, 1, 1), "init");
        emitter.opacity = Read(init, "opacity", Constant(1), "init");
        emitter.startFrame = Read(init, "start_frame", {}, "init");
        if (const json::Value* modules = Find(source, "simulate")) {
            for (const json::Value& item : AsArray(*modules)) emitter.modules.push_back(LoadModule(AsObject(item), "module " + std::to_string(emitter.modules.size())));
        }
        for (const json::Value& item : AsArray(source.at("render"))) emitter.renderers.push_back(LoadRenderer(AsObject(item), "renderer " + std::to_string(emitter.renderers.size())));
        return emitter;
    }

    Module LoadModule(const Object& source, const std::string& place) const {
        Module module;
        module.kind = Among<Module::Kind>(AsText(source.at("module")),
                                          {"acceleration", "drag", "curl_noise", "vortex", "attract", "limit_speed", "spin", "scale_size", "scale_color", "scale_opacity", "collide"});
        if (module.kind == Module::Kind::Collide) {
            module.height = Number(source, "height", 0);
            module.radius = Number(source, "radius", 0);
            module.bounce = Number(source, "bounce", 0);
            module.friction = Number(source, "friction", 0);
            if (const json::Value* die = Find(source, "die")) module.die = std::get<bool>(die->data);
            return module;
        }
        module.value = Read(source.at(source.contains("strength") ? "strength" : "value"), place);
        module.point = Read(source, "center", Read(source, "target", {}, place), place);
        if (const json::Value* axis = Find(source, "axis")) module.axis = Normalize(Vector(*axis));
        if (const json::Value* scroll = Find(source, "scroll")) module.scroll = Vector(*scroll);
        module.scale = Number(source, "scale", 0);
        return module;
    }

    Renderer LoadRenderer(const Object& source, const std::string& place) const {
        Renderer renderer;
        renderer.kind = Among<Renderer::Kind>(AsText(source.at("kind")), {"sprite", "mesh", "ribbon", "decal", "light", "volume"});
        if (const json::Value* material = Find(source, "material")) renderer.material = IndexOf(m_out.materials, AsText(*material));
        if (const json::Value* mesh = Find(source, "mesh")) renderer.mesh = IndexOf(m_out.meshes, AsText(*mesh));
        const bool sorts = renderer.kind == Renderer::Kind::Sprite || renderer.kind == Renderer::Kind::Mesh;
        renderer.sort = sorts ? Renderer::Sort::Distance : Renderer::Sort::None;
        if (const json::Value* sort = Find(source, "sort")) renderer.sort = Among<Renderer::Sort>(AsText(*sort), {"none", "distance", "age"});
        renderer.facing = renderer.kind == Renderer::Kind::Mesh ? Renderer::Facing::None : Renderer::Facing::Camera;
        if (const json::Value* facing = Find(source, "facing")) renderer.facing = Among<Renderer::Facing>(AsText(*facing), {"camera", "velocity", "ground", "none"});
        renderer.stretch = Number(source, "stretch", 0);
        if (const json::Value* pivot = Find(source, "pivot")) {
            renderer.pivotX = Number(AsArray(*pivot)[0]);
            renderer.pivotY = Number(AsArray(*pivot)[1]);
        }
        renderer.tileLength = Number(source, "tile_length", 0);
        renderer.depth = Number(source, renderer.kind == Renderer::Kind::Volume ? "height" : "depth", 0);
        renderer.color = Read(source, "color", Constant(1, 1, 1), place);
        renderer.intensity = Read(source, "intensity", Constant(1), place);
        renderer.radius = Read(source, "radius", Constant(1), place);
        if (const json::Value* smoke = Find(source, "on_smoke")) renderer.onSmoke = std::get<bool>(smoke->data);
        return renderer;
    }

    const Object& m_effect;
    const Object& m_manifest;
    std::map<std::string, const Object*> m_layers, m_channels;
    Effect m_out;
};

}  // namespace

Effect Load(const package::Validation& checked) { return Loader(checked).Load(); }

}  // namespace uzvfx::render
