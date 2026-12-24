// First part of every shader that draws the review scene or an effect in it (src/render/renderer.cpp joins the
// parts). Bindless: every resource is an index in the root constants. Reversed Z: the far plane is 0.
struct Constants {
    uint frames, frame, lights, particles;
    uint first_particle, inputs, first_input, inputs_per_particle;
    uint bindings, layers, depth, geometry;
    uint first_segment, indices, facing;
};
ConstantBuffer<Constants> c : register(b0);
SamplerState clamped : register(s2);
SamplerState wrapped : register(s3);

// A camera, and the light around it (`GpuFrame` in src/render/renderer.cpp).
struct Frame {
    float3 eye; float tan_x;
    float3 right; float tan_y;
    float3 up; uint first_light;
    float3 forward; uint light_count;
    float3 figure; uint emitters;     // one bit for each emitter that is shown
    float3 sky; float air;            // light from above, and how much of the light the air gives back
    float3 ground; uint flags;        // light from below
    float3 key; float wet;            // the one strong light, and the share of the floor that is wet
    float3 to_key; float unused_a;
    float3 horizon; float unused_b;
    uint4 mirror;                     // what the floor shows, each picture half as large as the one before
};
struct PointLight { float3 position; float radius; float3 color; uint emitter; };

struct Particle {
    float3 position; float age;       // 0 to 1
    float3 velocity; float seconds;
    float2 size; float rotation; float random;
    float3 color; float opacity;
    float3 axis_x; float scale;       // of a mesh
    float3 axis_y; float start_frame;
    float3 axis_z; float unused;
};

static const float kNear = 5;
// `flags`. A mirrored camera stands below the floor and sees what the floor reflects.
static const uint kMirrored = 1, kFigureStands = 2, kLines = 4, kReflects = 8;

Frame CurrentFrame() { StructuredBuffer<Frame> frames = ResourceDescriptorHeap[c.frames]; return frames[c.frame]; }

float4 Project(Frame frame, float3 position) {
    float3 d = position - frame.eye;
    return float4(dot(d, frame.right) / frame.tan_x, dot(d, frame.up) / frame.tan_y, kNear, dot(d, frame.forward));
}

// The solid scene behind a pixel, in centimetres from the camera plane.
float SceneDepth(float2 pixel) {
    Texture2D<float> depth = ResourceDescriptorHeap[c.depth];
    return kNear / max(depth.Load(int3(pixel, 0)), 1e-7);
}

// The share of the light from `to` that comes back to `view`. `smoke` is how thick smoke is, and -1 for a surface. The
// model is Unreal's for translucent materials (SubsurfaceBxDF in ShadingModels.ush): light goes around thin smoke, and
// through it when the camera looks towards the light.
float Reflected(float3 normal, float3 to, float3 view, float smoke) {
    if (smoke < 0) return saturate(dot(normal, to));
    float around = lerp(1, pow(saturate((dot(normal, to) + 0.5) / 1.5), 1.5) * 2.5 / 1.5, smoke);
    float through = pow(saturate(-dot(to, view)), 12) * lerp(3, 0.1, smoke);
    return lerp(around / 2, 3.14159, through);
}

// Light that a white surface, or white smoke, gives back.
float3 SceneLight(Frame frame, float3 position, float3 normal, float smoke) {
    float3 view = normalize(frame.eye - position);
    float3 light = lerp(frame.ground, frame.sky, normal.z * 0.5 + 0.5);
    light += Reflected(normal, frame.to_key, view, smoke) * frame.key;
    StructuredBuffer<PointLight> lights = ResourceDescriptorHeap[c.lights];
    for (uint i = 0; i < frame.light_count; ++i) {
        PointLight p = lights[frame.first_light + i];
        if (!(frame.emitters >> p.emitter & 1)) continue;
        float3 to = p.position - position;
        float metres = max(dot(to, to) * 1e-4, 1e-3), reach = dot(to, to) / (p.radius * p.radius);
        float window = saturate(1 - reach * reach);
        // Candela over metres squared, as in Unreal.
        light += p.color * Reflected(normal, normalize(to), view, smoke) * window * window / (metres * 3.14159);
    }
    return light;
}
