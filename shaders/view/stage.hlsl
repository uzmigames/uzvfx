// The set of the window, after common.hlsl and scene.hlsl: a floor of worn slabs that shows the effect again, one strong
// light with soft shadows, and air that catches the light. src/render/renderer.cpp draws it.

static const uint kBackdrop = 2;

Solid StageVS(uint v : SV_VertexID) {
    Frame frame = CurrentFrame();
    if (v < 3) {
        float2 at = float2(v == 1 ? 3 : -1, v == 2 ? 3 : -1);
        Solid o;
        o.clip = float4(at, 1e-7, 1);  // behind everything
        o.position = frame.eye + (frame.forward + frame.right * (at.x * frame.tan_x) + frame.up * (at.y * frame.tan_y)) * 1000;
        o.normal = float3(0, 0, 1);
        o.part = kBackdrop;
        return o;
    }
    Solid o = SceneVS(v - 3);
    if (o.part == 0 ? frame.flags & kMirrored : !(frame.flags & kFigureStands)) o.clip = float4(2, 2, 2, 1);  // drawn nowhere
    return o;
}

float Dice(int2 place, uint salt) {
    uint3 v = uint3(place, salt) * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16;
    v.x += v.y * v.z;
    return (v.x >> 8) / 16777216.0;
}

float Rough(float2 at, uint salt) {
    int2 cell = (int2)floor(at);
    float2 f = at - cell, k = f * f * f * (f * (f * 6 - 15) + 10);
    return lerp(lerp(Dice(cell, salt), Dice(cell + int2(1, 0), salt), k.x), lerp(Dice(cell + int2(0, 1), salt), Dice(cell + int2(1, 1), salt), k.x), k.y);
}

// Several sizes together, from 0 to 1. What is smaller than `seen` is left out.
float Worn(float2 at, float size, float seen, uint salt) {
    float sum = 0, all = 0, weight = 1;
    for (uint i = 0; i < 5; ++i) {
        float shown = saturate(2 - 2 * seen / size);
        sum += lerp(0.5, Rough(at / size, salt + i), shown) * weight;
        all += weight;
        weight *= 0.52;
        size *= 0.47;
        at = float2(at.x * 0.8 - at.y * 0.6, at.x * 0.6 + at.y * 0.8);
    }
    return sum / all;
}

// One height in centimetres, how much of a joint it is, and a number of its own for each slab.
float Paving(float2 at, float seen, out float joint, out float slab) {
    at = float2(at.x * 0.956 - at.y * 0.292, at.x * 0.292 + at.y * 0.956);
    float2 bent = at + (float2(Worn(at, 60, seen, 11), Worn(at, 60, seen, 23)) - 0.5) * 9;
    const float deep = 92;
    int row = (int)floor(bent.y / deep);
    float wide = 105 + 75 * Dice(int2(row, 0), 3), x = bent.x + Dice(int2(row, 1), 3) * wide;
    int column = (int)floor(x / wide);
    float2 inside = float2(x - column * wide, bent.y - row * deep), edge = min(inside, float2(wide, deep) - inside);
    float2 corner = max(9 - edge, 0);
    float in_from_edge = 9 - length(corner);  // round corners
    slab = Dice(int2(column, row), 7);
    joint = 1 - smoothstep(0.8, 3.4, in_from_edge);
    float bevel = 1 - saturate(1 - in_from_edge / 9);
    return (1 - (1 - bevel) * (1 - bevel)) * 2.6 + (slab - 0.5) * 1.5 + (Worn(at, 46, seen, 31) - 0.5) * 5 + (Worn(at, 7, seen, 47) - 0.5) * 1.1;
}

// How much of a light far away in direction `to` passes a capsule: soft where the shadow is far from what throws it.
float Shadow(Frame frame, float3 from, float3 to, float reach, float hard) {
    if (!(frame.flags & kFigureStands)) return 1;
    const float3 a = frame.figure + float3(0, 0, 14), along = float3(0, 0, 142);
    const float radius = 15;
    float3 start = from - a;
    float across = dot(start, to), lean = dot(to, along), length2 = dot(along, along), up = dot(start, along);
    float2 nearest = float2(-across * length2 + lean * up, up - across * lean) / max(length2 - lean * lean, 1e-3);
    nearest = float2(max(nearest.x, 1e-3), saturate(nearest.y));
    if (nearest.x >= reach) return 1;
    float3 gap = a + along * nearest.y - (from + to * nearest.x);
    float open = saturate(hard * (length(gap) - radius) / nearest.x + 0.5);
    return open * open * (3 - 2 * open);
}

// Light that a glossy surface throws towards `view`, for one unit of light (GGX, with the visibility of Hammon).
float Gloss(float3 normal, float3 to, float3 view, float rough) {
    float nl = saturate(dot(normal, to)), nv = saturate(abs(dot(normal, view)) + 1e-4);
    float3 middle = normalize(to + view);
    float nh = saturate(dot(normal, middle)), a = rough * rough, a2 = a * a;
    float spread = a2 / (3.14159 * pow(nh * nh * (a2 - 1) + 1, 2));
    float seen = 0.5 / max(lerp(2 * nl * nv, nl + nv, a), 1e-4);
    float fresnel = 0.04 + 0.96 * pow(1 - saturate(dot(to, middle)), 5);
    return spread * seen * fresnel * nl;
}

float3 Lit(Frame frame, float3 position, float3 normal, float3 albedo, float rough, float open) {
    float3 view = normalize(frame.eye - position);
    float3 soft = lerp(frame.ground, frame.sky, normal.z * 0.5 + 0.5) * open;
    float key = Shadow(frame, position, frame.to_key, 1e6, 7);
    soft += frame.key * (saturate(dot(normal, frame.to_key)) * key);
    float3 shine = frame.key * (3.14159 * key * Gloss(normal, frame.to_key, view, rough));
    StructuredBuffer<PointLight> lights = ResourceDescriptorHeap[c.lights];
    for (uint i = 0; i < frame.light_count; ++i) {
        PointLight p = lights[frame.first_light + i];
        if (!(frame.emitters >> p.emitter & 1)) continue;
        float3 to = p.position - position;
        float away = length(to), metres = max(away * away * 1e-4, 1e-3), reach = away * away / (p.radius * p.radius);
        float window = saturate(1 - reach * reach);
        if (window <= 0) continue;
        to /= max(away, 1e-3);
        float3 arrives = p.color * (window * window / metres * Shadow(frame, position, to, away, 4));
        soft += arrives * (saturate(dot(normal, to)) / 3.14159);
        shine += arrives * Gloss(normal, to, view, max(rough, 0.25));
    }
    return albedo * soft + shine * open;
}

// Even near the horizon, so that nobody sees where the floor ends.
float3 Behind(Frame frame, float3 direction) {
    direction = normalize(direction);
    float2 along = normalize(direction.xy), key = normalize(frame.to_key.xy);
    // Brighter below the light, and dark overhead.
    return frame.horizon * lerp(1, 0.12, smoothstep(0.0, 0.55, abs(direction.z))) * lerp(0.55, 1.5, pow(saturate(dot(along, key) * 0.5 + 0.5), 3));
}

// What the floor shows at a place, softer the rougher it is there.
float3 InFloor(Frame frame, float3 position, float3 normal, float rough) {
    StructuredBuffer<Frame> frames = ResourceDescriptorHeap[c.frames];
    float4 at = Project(frames[c.frame + 1], position);
    float2 uv = at.xy / at.w * float2(0.5, -0.5) + 0.5;
    // A slope moves what is seen in it.
    uv += float2(dot(normal, frame.right), -dot(normal, float3(frame.forward.xy, 0))) * 0.11;
    float level = clamp(rough * 5.5 - 0.6, 0, 2.99);
    uint low = (uint)level;
    Texture2D sharp = ResourceDescriptorHeap[frame.mirror[low]], soft = ResourceDescriptorHeap[frame.mirror[low + 1]];
    return lerp(sharp.SampleLevel(clamped, uv, 0).rgb, soft.SampleLevel(clamped, uv, 0).rgb, level - low);
}

float4 StagePS(Solid i) : SV_Target {
    Frame frame = CurrentFrame();
    float3 toward = i.position - frame.eye;
    if (i.part == kBackdrop) return float4(Behind(frame, toward), 1);
    float3 normal = normalize(i.normal);
    if (i.part == 1) {
        // Round, though it is made of flat pieces.
        normal = normalize(float3(normalize(i.position.xy - frame.figure.xy + 1e-4) * length(normal.xy), normal.z));
        return float4(Lit(frame, i.position, normal, 0.24, 0.42, lerp(0.35, 1, saturate(i.position.z / 60))), 1);
    }

    float2 at = i.position.xy;
    float seen = max(length(fwidth(at)) * 0.7, 0.05), away = length(at);
    float joint, slab, unused_a, unused_b;
    float height = Paving(at, seen, joint, slab), e = max(0.45, seen);
    float2 slope = (float2(Paving(at + float2(e, 0), seen, unused_a, unused_b), Paving(at + float2(0, e), seen, unused_a, unused_b)) - height) / e;
    // Water stands in the joints and where the floor is low.
    float low = Worn(at, 210, seen, 61), wet = frame.wet * saturate(smoothstep(0.46, 0.60, low + joint * 0.10 - height * 0.012) + 0.18);
    normal = normalize(float3(-slope * lerp(0.9, 0.10, wet), 1));
    float stain = Worn(at, 75, seen, 71), fine = Worn(at, 5, seen, 83);
    float3 albedo = float3(0.205, 0.19, 0.172) * lerp(0.72, 1.24, slab) * lerp(0.6, 1.35, stain) * lerp(0.8, 1.2, fine);
    albedo = lerp(albedo, albedo * float3(0.34, 0.32, 0.27), joint) * lerp(1, 0.55, wet);
    float rough = lerp(lerp(0.62, 0.86, fine), 0.13, wet), open = lerp(1, 0.35, joint) * lerp(0.86, 1.05, saturate(height * 0.2 + 0.5));
    if (frame.flags & kFigureStands) open *= lerp(0.35, 1, smoothstep(8, 60, length(at - frame.figure.xy)));
    if (frame.flags & kLines) {
        float2 metre = abs(frac(at / 100 + 0.5) - 0.5) * 100, width = max(fwidth(at), 0.4);
        float2 on = saturate(1.5 - metre / width) * min(1, 1.5 / width);
        albedo = lerp(albedo, 0.75, max(on.x, on.y) * 0.45);
    }
    float3 color = Lit(frame, i.position, normal, albedo, rough, open);
    if (frame.flags & kReflects) {
        // The share of a rough surface that is a mirror (Karis, 2014).
        float nv = saturate(dot(normal, -normalize(toward)));
        float4 r = rough * float4(-1, -0.0275, -0.572, 0.022) + float4(1, 0.0425, 1.04, -0.04);
        float a = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
        color += InFloor(frame, i.position, normal, rough) * ((0.04 * (-1.04 * a + r.z) + 1.04 * a + r.w) * open);
    }
    // The set ends in the dark, or in the haze of the day.
    return float4(lerp(Behind(frame, float3(toward.xy, 0)), color, exp(-pow(away / 2600, 2))), 1);
}

// Light that the air between the eye and the scene catches from the lights of the effect.
float4 AirPS(Solid i) : SV_Target {
    Frame frame = CurrentFrame();
    float3 toward = (i.position - frame.eye) / 1000;
    float stretch = length(toward), far = min(SceneDepth(i.clip.xy) * stretch, 1e5);
    toward /= stretch;
    float3 sum = 0;
    StructuredBuffer<PointLight> lights = ResourceDescriptorHeap[c.lights];
    for (uint n = 0; n < frame.light_count; ++n) {
        PointLight p = lights[frame.first_light + n];
        if (!(frame.emitters >> p.emitter & 1)) continue;
        float3 to = p.position - frame.eye;
        float along = dot(to, toward), miss2 = max(dot(to, to) - along * along, 0), miss = sqrt(miss2 + 400);
        float window = saturate(1 - miss2 / (p.radius * p.radius));
        sum += p.color * (window * window * 100 * (atan((far - along) / miss) + atan(along / miss)) / miss);
    }
    return float4(sum * frame.air / 12.566, 1);
}
