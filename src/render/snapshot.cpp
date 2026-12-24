#include "render/snapshot.h"

#include "package/zip.h"

#include <algorithm>
#include <cmath>

namespace uzvfx::render {

namespace {

constexpr float kPitch = 45, kFieldOfView = 40;     // degrees; the second is vertical
constexpr float kGameDistance = 1500;               // centimetres
constexpr float kFill = 0.92f;                      // share of the picture that the bounds may take
constexpr int kPiecesPerStep = 4;                   // of a ribbon, between two particles
constexpr size_t kMostBytes = size_t{1} << 30;      // of all moments together

Camera Toward(Vec3 target, float distance, float aspect) {
    Camera camera;
    camera.forward = {0, -std::cos(kPitch * kPi / 180), -std::sin(kPitch * kPi / 180)};
    camera.right = Normalize(Cross({0, 0, 1}, camera.forward));
    camera.up = Cross(camera.forward, camera.right);
    camera.tanY = std::tan(kFieldOfView * kPi / 360);
    camera.tanX = camera.tanY * aspect;
    camera.eye = target - camera.forward * distance;
    return camera;
}

Vec3 Now(const Particle& particle, Vec3 value) { return value * particle.colorFactor; }
float Width(const Particle& particle) { return std::max(0.0f, particle.width * particle.sizeFactor); }
float Height(const Particle& particle) { return std::max(0.0f, particle.height * particle.sizeFactor); }
float Scale(const Particle& particle) { return std::max(0.0f, particle.scale * particle.sizeFactor); }

/// Curve through four points, between the second and the third.
Vec3 Along(Vec3 a, Vec3 b, Vec3 c, Vec3 d, float t) {
    return (b * 2 + (c - a) * t + (a * 2 - b * 5 + c * 4 - d) * (t * t) + (b * 3 - a - c * 3 + d) * (t * t * t)) * 0.5f;
}

}  // namespace

Camera CloseCamera(Vec3 boundsMin, Vec3 boundsMax, float aspect) {
    const Vec3 center = (boundsMin + boundsMax) * 0.5f, half = (boundsMax - boundsMin) * 0.5f;
    Camera camera = Toward(center, 0, aspect);
    float distance = 0;
    for (int corner = 0; corner < 8; ++corner) {
        const Vec3 at = half * Vec3{corner & 1 ? 1.0f : -1.0f, corner & 2 ? 1.0f : -1.0f, corner & 4 ? 1.0f : -1.0f};
        const float needed = std::max(std::fabs(Dot(at, camera.right)) / camera.tanX, std::fabs(Dot(at, camera.up)) / camera.tanY) / kFill;
        distance = std::max(distance, needed - Dot(at, camera.forward));
    }
    camera.eye = center - camera.forward * distance;
    return camera;
}

Camera GameCamera(float aspect) { return Toward({0, 0, 90}, kGameDistance, aspect); }

Vec3 FigurePlace(Vec3 boundsMin) { return {boundsMin.x - 45, 0, 0}; }

/// The axes of a mesh in the effect.
static Axes AxesOf(const Renderer& renderer, const Particle& particle) {
    Axes axes = Turn(particle.orientation);
    // Around its own up axis, so before the orientation.
    const float spun = particle.spun * kPi / 180, s = std::sin(spun), k = std::cos(spun);
    axes = {axes.x * k + axes.y * s, axes.y * k - axes.x * s, axes.z};
    if (renderer.facing != Renderer::Facing::Velocity) return axes;
    Axes along;
    along.x = Normalize(particle.velocity, {1, 0, 0});
    along.y = Normalize(Cross({0, 0, 1}, along.x), {0, 1, 0});
    along.z = Cross(along.x, along.y);
    const auto carry = [&](Vec3 v) { return along.x * v.x + along.y * v.y + along.z * v.z; };
    return {carry(axes.x), carry(axes.y), carry(axes.z)};
}

/// A place of the mesh in the effect.
static Vec3 OnMesh(const Renderer& renderer, const Particle& particle, Vec3 place) {
    const Axes axes = AxesOf(renderer, particle);
    return particle.position + (axes.x * place.x + axes.y * place.y + axes.z * place.z) * Scale(particle);
}

/// As `SpriteVS`, the decals and the volumes of shaders/review/draw.hlsl place it.
static void AddSprite(Box& box, const Renderer& renderer, const Particle& particle) {
    const float left = renderer.pivotX * Width(particle), right = Width(particle) - left;
    const float speed = Length(particle.velocity), turn = (particle.rotation + particle.spun) * kPi / 180;
    const bool along = renderer.kind == Renderer::Kind::Sprite && renderer.facing == Renderer::Facing::Velocity && speed > 1e-3f;
    const float height = Height(particle) + (along ? speed * renderer.stretch : 0), below = renderer.pivotY * height, above = height - below;
    const bool decal = renderer.kind == Renderer::Kind::Decal, volume = renderer.kind == Renderer::Kind::Volume;
    if (decal || volume || renderer.facing == Renderer::Facing::Ground) {
        const Vec3 across{std::sin(turn), std::cos(turn), 0}, up{std::cos(turn), -std::sin(turn), 0};
        for (const float x : {-left, right}) {
            for (const float y : {-below, above}) {
                box.Add(particle.position + across * x + up * y, {});
                if (decal || volume) box.Add(particle.position + across * x + up * y + Vec3{0, 0, volume ? renderer.depth : -renderer.depth}, {});
            }
        }
        return;
    }
    const float side = std::max(std::fabs(left), std::fabs(right));
    if (along && turn == 0) {
        const Vec3 up = particle.velocity * (1 / speed);
        box.Add(particle.position + up * above, {side, side, side});
        box.Add(particle.position - up * below, {side, side, side});
        return;
    }
    // Turned to a camera that may be anywhere.
    const float reach = std::hypot(side, std::max(std::fabs(below), std::fabs(above)));
    box.Add(particle.position, {reach, reach, reach});
}

Box Extent(const Effect& effect, const Simulation& simulation, const std::vector<Size>& sizes, bool creature) {
    Box box;
    for (size_t i = 0; i < effect.emitters.size(); ++i) {
        for (const Renderer& renderer : effect.emitters[i].renderers) {
            if (renderer.kind == Renderer::Kind::Light) continue;
            for (const Particle& particle : simulation.Emitters()[i].particles) {
                if (creature && (renderer.kind != Renderer::Kind::Mesh || !effect.meshes[renderer.mesh].carrier)) continue;
                const float half = Width(particle) / 2;
                if (renderer.kind == Renderer::Kind::Ribbon) box.Add(particle.position, {half, half, half});
                else if (renderer.kind == Renderer::Kind::Mesh) {
                    const auto& [size, reach] = sizes[renderer.mesh];
                    const float far = Scale(particle) * reach;
                    for (int corner = 0; corner < 8; ++corner) {
                        const Vec3 to = OnMesh(renderer, particle, {corner & 1 ? size.max.x : size.min.x, corner & 2 ? size.max.y : size.min.y, corner & 4 ? size.max.z : size.min.z}) - particle.position;
                        box.Add(particle.position + Vec3{std::clamp(to.x, -far, far), std::clamp(to.y, -far, far), std::clamp(to.z, -far, far)}, {});
                    }
                } else {
                    AddSprite(box, renderer, particle);
                }
            }
        }
    }
    return box;
}

void AddBalls(const Effect& effect, const Simulation& simulation, const std::vector<Size>& sizes, std::vector<Ball>& balls) {
    for (size_t i = 0; i < effect.emitters.size(); ++i) {
        for (const Renderer& renderer : effect.emitters[i].renderers) {
            if (renderer.kind == Renderer::Kind::Light) continue;
            for (const Particle& particle : simulation.Emitters()[i].particles) {
                const bool mesh = renderer.kind == Renderer::Kind::Mesh;
                const Vec3 low = mesh ? sizes[renderer.mesh].box.min : Vec3{}, high = mesh ? sizes[renderer.mesh].box.max : Vec3{};
                const float size = renderer.kind == Renderer::Kind::Ribbon ? Width(particle) / 2 : mesh ? Scale(particle) * Length(high - low) / 2 : std::max(Width(particle), Height(particle)) / 2;
                balls.push_back({mesh ? OnMesh(renderer, particle, (low + high) * 0.5f) : particle.position, size, size * size * std::clamp(particle.opacity * particle.opacityFactor, 0.0f, 1.0f)});
            }
        }
    }
}

uint32_t InputsPerParticle(const Material& material) {
    uint32_t count = 0;
    for (const Layer& layer : material.layers) {
        for (const LayerInput& input : layer.inputs) count += input.numbers > 0;
    }
    return count;
}

void Recorder::Take(const Simulation& simulation) {
    Snapshot& snapshot = snapshots.emplace_back();
    snapshot.time = simulation.Time();
    snapshot.alive = simulation.Alive();
    snapshot.box = Extent(m_effect, simulation, m_sizes);
    snapshot.firstLight = static_cast<uint32_t>(lights.size());
    const float clock = simulation.Clock();
    for (size_t e = 0; e < m_effect.emitters.size(); ++e) {
        const Emitter& emitter = m_effect.emitters[e];
        const std::vector<Particle>& alive = simulation.Emitters()[e].particles;
        if (alive.empty()) continue;
        for (size_t r = 0; r < emitter.renderers.size(); ++r) {
            const Renderer& renderer = emitter.renderers[r];
            const bool ribbon = renderer.kind == Renderer::Kind::Ribbon;
            if (renderer.kind == Renderer::Kind::Light) {
                for (const Particle& particle : alive) {
                    const float age = particle.Age(), strength = std::max(0.0f, m_effect.Number(renderer.intensity, age, particle.identity, clock));
                    const Vec3 color = m_effect.Vector(renderer.color, age, particle.identity, clock) * Now(particle, particle.color) * strength;
                    lights.push_back({particle.position, std::max(m_effect.Number(renderer.radius, age, particle.identity, clock), 0.01f), color, static_cast<uint32_t>(e) | (renderer.onSmoke ? 0 : kNotOnSmoke)});
                }
                continue;
            }
            std::vector<const Particle*> order;
            for (const Particle& particle : alive) order.push_back(&particle);
            if (renderer.sort == Renderer::Sort::Distance) {
                std::stable_sort(order.begin(), order.end(), [&](const Particle* a, const Particle* b) { return Dot(a->position, m_forward) > Dot(b->position, m_forward); });
            }
            if (ribbon) std::reverse(order.begin(), order.end());

            Draw draw{e, r, static_cast<uint32_t>(particles.size()), static_cast<uint32_t>(inputs.size()), static_cast<uint32_t>(segments.size()), static_cast<uint32_t>(order.size())};
            const Material& material = m_effect.materials[renderer.material];
            m_bytes += order.size() * (sizeof(GpuParticle) + InputsPerParticle(material) * sizeof(Numbers) + (ribbon ? kPiecesPerStep * sizeof(GpuSegment) : 0));
            if (m_bytes > kMostBytes) throw package::PackageError("effect.json", "is too much to draw: its particles and their inputs take more than " + std::to_string(kMostBytes >> 30) + " GiB");
            for (const Particle* particle : order) {
                const float age = particle->Age();
                // A ribbon is one thing: what is random in it is the same from one end to the other.
                const uint32_t identity = ribbon ? simulation.Of().emitters[e].seed : particle->identity;
                GpuParticle& out = particles.emplace_back();
                out.position = particle->position;
                out.age = age;
                out.velocity = particle->velocity;
                out.seconds = static_cast<float>(particle->age);
                out.width = Width(*particle);
                out.height = Height(*particle);
                out.rotation = particle->rotation + particle->spun;
                out.random = Chance(identity, kRandomSlot);
                out.color = Now(*particle, particle->color);
                out.opacity = std::max(0.0f, particle->opacity * particle->opacityFactor);
                out.scale = Scale(*particle);
                out.startFrame = particle->startFrame;
                if (renderer.kind == Renderer::Kind::Mesh) {
                    const Axes axes = AxesOf(renderer, *particle);
                    out.axisX = axes.x;
                    out.axisY = axes.y;
                    out.axisZ = axes.z;
                }
                for (const Layer& layer : material.layers) {
                    for (const LayerInput& input : layer.inputs) {
                        if (input.numbers > 0) inputs.push_back(m_effect.Read(input.value, age, identity, clock));
                    }
                }
            }
            if (ribbon) AddRibbon(emitter, renderer, order, draw);
            if (draw.instances > 0) snapshot.draws.push_back(draw);
        }
    }
    snapshot.lights = static_cast<uint32_t>(lights.size()) - snapshot.firstLight;
}

/// `order` begins with the youngest particle, where u is 0.
void Recorder::AddRibbon(const Emitter&, const Renderer& renderer, const std::vector<const Particle*>& order, Draw& draw) {
    const size_t count = order.size();
    const auto place = [&](size_t i, int step) {
        const auto at = static_cast<int64_t>(i) + step;
        return order[static_cast<size_t>(std::clamp<int64_t>(at, 0, static_cast<int64_t>(count) - 1))]->position;
    };
    std::vector<float> distance(count);
    for (size_t i = 1; i < count; ++i) distance[i] = distance[i - 1] + Length(order[i]->position - order[i - 1]->position);
    const auto share = [&](size_t i) { return distance.back() > 0 ? distance[i] / distance.back() : 0; };
    // Measured when each particle was born, so the texture stays on the ribbon while it grows.
    const auto coordinate = [&](size_t i) { return renderer.tileLength > 0 ? -order[i]->path / renderer.tileLength : share(i); };
    draw.instances = 0;
    for (size_t i = 0; i + 1 < count; ++i) {
        const Vec3 a = place(i, -1), b = place(i, 0), c = place(i, 1), d = place(i, 2);
        for (int piece = 0; piece < kPiecesPerStep; ++piece) {
            const float from = static_cast<float>(piece) / kPiecesPerStep, to = static_cast<float>(piece + 1) / kPiecesPerStep;
            const auto tangent = [&](float t) { return Normalize(Along(a, b, c, d, t + 0.05f) - Along(a, b, c, d, t - 0.05f), Normalize(c - b)); };
            const auto between = [](float x, float y, float t) { return x + (y - x) * t; };
            GpuSegment& segment = segments.emplace_back();
            segment.from = Along(a, b, c, d, from);
            segment.to = Along(a, b, c, d, to);
            segment.tangentFrom = tangent(from);
            segment.tangentTo = tangent(to);
            segment.widthFrom = between(Width(*order[i]), Width(*order[i + 1]), from);
            segment.widthTo = between(Width(*order[i]), Width(*order[i + 1]), to);
            segment.uFrom = between(coordinate(i), coordinate(i + 1), from);
            segment.uTo = between(coordinate(i), coordinate(i + 1), to);
            segment.alongFrom = between(share(i), share(i + 1), from);
            segment.alongTo = between(share(i), share(i + 1), to);
            segment.first = static_cast<uint32_t>(i);
            segment.second = static_cast<uint32_t>(i + 1);
            segment.shareFrom = from;
            segment.shareTo = to;
            ++draw.instances;
        }
    }
}

}  // namespace uzvfx::render
