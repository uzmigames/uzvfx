#pragma once

// An effect ready to be simulated and drawn: the validated effect.json and manifest.json as plain
// structures. Parameters have their default value, and attachments the position the file gives for a
// preview. No GPU.

#include "gpu/commands.h"
#include "package/validate.h"
#include "render/math.h"

#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>

namespace uzvfx::render {

using Numbers = std::array<float, 4>;

struct Curve {
    enum class Interpolation : uint8_t { Smooth, Linear, Step };
    struct Key {
        float time = 0;
        Numbers value{};
    };
    Interpolation interpolation = Interpolation::Smooth;
    std::vector<Key> keys;

    Numbers At(float time) const;
};

/// Repeatable chance: a number from 0 to 1 that depends only on who asks and for what. src/niagara/plan.cpp writes the
/// same sums for Niagara, so there the same particles are born.
float Chance(uint32_t identity, uint32_t slot);
uint32_t Mix(uint32_t a, uint32_t b);
inline constexpr uint32_t kMix[] = {0x9e3779b1u, 0x7feb352du, 0x846ca68bu};

/// Random numbers of a particle that belong to no value of the file. A shape takes 3, a part of the velocity 2.
inline constexpr uint32_t kShapeSlot = 1, kAnywhereSlot = 13, kVelocitySlot = 15, kCountSlot = 21, kShareSlot = 22;
inline constexpr uint32_t kRandomSlot = 1000;  ///< Of `random` in shaders/layers/layer.hlsl.

/// Units of the noise in one turn of the `scale` of `curl_noise`. With it two places half a turn apart are hardly pushed alike.
inline constexpr float kNoiseSize = 0.6f;

/// No parameter begins with a capital letter, so this never meets the name of one.
inline constexpr char kAttachmentPrefix[] = "Attachment_";

/// A value of the format in any of its forms. `time` goes from 0 to 1; `identity` is that of the particle.
struct Setting {
    enum class Form : uint8_t { Constant, Random, Curve };
    Form form = Form::Constant;
    Numbers from{}, to{};
    Curve curve;
    /// Of a constant that the game may set: the name of the parameter, or `kAttachmentPrefix` and that of the attachment.
    std::string variable{};
    int parameter = -1;  ///< Its place in the effect. Then `Effect::Read` knows the value, and `to` is the largest there can be.
    uint32_t slot = 0;  ///< Of the random numbers; from the place in the file, so that an edit elsewhere changes nothing here.

    Numbers At(float time, uint32_t identity) const;
    float Largest() const;
};

/// What the game sets while the effect plays.
struct Parameter {
    std::string id;
    Numbers value{};
    Curve preview{};  ///< Over the duration of the effect, instead of `value`; without keys there is none.
};

/// The triangles of a mesh, to be born on.
struct Surface {
    struct Triangle {
        std::array<Vec3, 3> places, normals;
        float until = 0;  ///< Share of the whole area up to the end of this one.
    };
    std::vector<Triangle> triangles;
};

struct Shape {
    enum class Kind : uint8_t { Point, Disc, Sphere, Box, Line, Cylinder, Cone, Torus, Grid, Surface };
    Kind kind = Kind::Point;
    float radius = 0, innerRadius = 0, tubeRadius = 0, height = 0;
    float arc = 0, slope = 0;  ///< The arc in radians, and how much wider a cone is one unit further.
    Vec3 size{};
    std::array<uint32_t, 3> count{1, 1, 1};
    Setting from{}, to{};
    std::shared_ptr<const Surface> surface{};
    size_t mesh = 0;  ///< Of the surface.
};

struct Velocity {
    bool outward = false;
    Vec3 direction;
    float angle = 0;  ///< Radians.
    Setting speed;
};

struct Module {
    enum class Kind : uint8_t { Acceleration, Drag, CurlNoise, Vortex, Attract, LimitSpeed, Spin, ScaleSize, ScaleColor, ScaleOpacity, Collide };
    Kind kind = Kind::Acceleration;
    Setting value;  ///< `strength` where the format calls it so.
    Setting point;  ///< `center` or `target`.
    Vec3 axis;
    Vec3 scroll;
    float scale = 0;
    // Of the floor.
    float height = 0, radius = 0, bounce = 0, friction = 0;
    bool die = false;
};

struct Renderer {
    enum class Kind : uint8_t { Sprite, Mesh, Ribbon, Decal, Light, Volume };
    enum class Facing : uint8_t { Camera, Velocity, Ground, None };
    enum class Sort : uint8_t { None, Distance, Age };
    Kind kind = Kind::Sprite;
    Facing facing = Facing::Camera;
    Sort sort = Sort::None;
    size_t material = 0;
    size_t mesh = 0;
    float stretch = 0;
    float pivotX = 0.5f, pivotY = 0.5f;
    float tileLength = 0;  ///< 0: one texture covers the ribbon.
    float depth = 0;  ///< Centimetres: of a decal downwards, and of a volume upwards.
    Setting color, intensity, radius;
    bool onSmoke = true;  ///< Of a light.
};

struct Phase {
    std::string id;
    double start = 0;
    double duration = 0;
    std::string event;  ///< That starts it; empty when it starts at `start`.
};

/// Of an emitter whose particles are born of those of another one, its leader.
struct Origin {
    enum class At : uint8_t { Hit, Death, Path };
    size_t leader = 0;
    At at = At::Hit;
    uint32_t count = 0;  ///< The most that come from one particle. The numbers of its children begin at its own times this.
    double rate = 0;     ///< Along the path, per second.
    float velocity = 0;  ///< Share that they inherit.
    bool color = false;
};

/// None of the particles at one value of a parameter, and all of them at the other.
struct Share {
    size_t parameter = 0;
    float none = 0, all = 1;
};

struct Emitter {
    std::string id;
    uint32_t seed = 0;  ///< 31 bits: Unreal keeps it with a sign.
    size_t phase = 0;
    bool local = false;  ///< Moves with the effect; otherwise particles stay where they were born.
    bool continuous = false;  ///< `amount` is a rate per second, not a count.
    Setting amount;
    double delay = 0;
    double window = 0;  ///< Seconds during which a rate emits.
    std::optional<Origin> from{};  ///< Then the four above are not used.
    std::vector<Share> shares{};
    bool standIn = false;  ///< Shows what the game has there; no part of the effect itself.
    Setting life;
    Shape shape;
    Setting position;
    std::vector<Velocity> velocity;
    Setting width, height;
    bool square = true;  ///< `height` is not used.
    Setting scale, rotation, orientation, color, opacity, startFrame;
    std::vector<Module> modules;
    std::vector<Renderer> renderers;
};

struct TextureAsset {
    std::string id, file;
    bool srgb = false;
    bool tiling = false;
    Numbers sheet{1, 1, 1, 0};  ///< Of a flipbook: columns, rows, frames, and frames per second (0: once over the life).
};

struct MeshAsset {
    std::string id, file;
    bool carrier = false;  ///< Stands for the character that carries the effect.
};

struct LayerInput {
    std::string name;
    /// Numbers of a value, 1 to 4; 0 for a texture.
    int numbers = 0;
    Setting value;
    size_t texture = 0;
    int channel = -1;  ///< 0 to 3; -1 for an input that takes the whole texture.
    bool sheet = false;
};

struct Layer {
    std::string id, file, function;
    std::vector<LayerInput> inputs;
};

struct Material {
    std::string id;
    gpu::BlendMode blend = gpu::BlendMode::Cover;
    bool lit = false;
    bool twoSided = true;
    std::vector<Layer> layers;
};

struct Effect {
    double duration = 0;
    bool loop = false;
    uint32_t seed = 0;
    Vec3 boundsMin, boundsMax;
    std::vector<Parameter> parameters;
    std::vector<Phase> phases;
    std::vector<Emitter> emitters;
    std::vector<Material> materials;
    std::vector<TextureAsset> textures;
    std::vector<MeshAsset> meshes;

    /// A value at a moment of the effect: `clock` goes from 0 to 1 over its duration, and only parameters depend on it.
    Numbers Read(const Setting& setting, float time, uint32_t identity, float clock) const;
    float Number(const Setting& setting, float time, uint32_t identity, float clock) const { return Read(setting, time, identity, clock)[0]; }
    Vec3 Vector(const Setting& setting, float time, uint32_t identity, float clock) const {
        const Numbers v = Read(setting, time, identity, clock);
        return {v[0], v[1], v[2]};
    }
    Numbers Given(size_t parameter, float clock) const;
    /// Whether it lives on a creature, which its preview shows.
    bool OnCreature() const {
        return std::any_of(meshes.begin(), meshes.end(), [](const MeshAsset& mesh) { return mesh.carrier; });
    }
    /// From 0 to 1: how many of its particles are born at this moment.
    float ShareOf(const Emitter& emitter, float clock) const;
};

/// `checked` must have passed, and `files` are those that it was made of.
Effect Load(const package::Validation& checked, const package::Files& files);

}  // namespace uzvfx::render
