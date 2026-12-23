// Scene of `uzvfx selftest`: the effect of spikes/render-core. One entry point per pass.
// Bindless (SM 6.6): every resource is an index in the root constants.

struct Constants {
    uint particles, args, depth, color;  // descriptor indices
    uint count, step, pass, size;
    float time, dt, pad0, pad1;
};
ConstantBuffer<Constants> c : register(b0);
SamplerState LinearClamp : register(s2);

struct Particle {
    float3 pos; float age;
    float3 vel; float life;
    float size, rot, seed, kind;  // kind 0 = flame, 1 = ember
};

// ── helpers ────────────────────────────────────────────────────────────────
uint Hash(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; return x ^ (x >> 16); }
float Rnd(uint a, uint b) { return (Hash(a * 1664525u + b * 1013904223u + 7u) & 0xffffff) / 16777216.0; }
float Noise(float3 p) {
    int3 i = (int3)floor(p); float3 f = frac(p); f = f * f * (3 - 2 * f);
    float r = 0;
    for (uint n = 0; n < 8; ++n) {
        int3 o = int3(n & 1, (n >> 1) & 1, n >> 2);
        uint3 q = (uint3)(i + o);
        float3 w = lerp(1 - f, f, (float3)o);
        r += w.x * w.y * w.z * (Hash(q.x * 73856093u ^ q.y * 19349663u ^ q.z * 83492791u) & 0xffff) / 65535.0;
    }
    return r;
}
float Fbm(float3 p) { return Noise(p) * 0.55 + Noise(p * 2.1 + 9.2) * 0.29 + Noise(p * 4.3 + 3.7) * 0.16; }

// Camera: above the shoulder, looking at the origin. Reversed Z.
static const float3 Eye = float3(0, -420, 330), Target = float3(0, 0, 70);
static const float Near = 10, Tan = 0.42;
void Basis(out float3 f, out float3 r, out float3 u) {
    f = normalize(Target - Eye); r = normalize(cross(f, float3(0, 0, 1))); u = cross(r, f);
}
float4 Project(float3 p) {
    float3 f, r, u; Basis(f, r, u);
    float3 d = p - Eye;
    return float4(dot(d, r) / Tan, dot(d, u) / Tan, Near, dot(d, f));
}
float ViewDepth(float device) { return Near / max(device, 1e-6); }

// ── 1. simulation (compute) ────────────────────────────────────────────────
[numthreads(64, 1, 1)]
void SimulateCS(uint3 id : SV_DispatchThreadID) {
    if (id.x >= c.count) return;
    RWStructuredBuffer<Particle> buffer = ResourceDescriptorHeap[c.particles];
    Particle p = buffer[id.x];
    uint i = id.x;
    bool ember = (i % 6) == 5;
    if (c.step == 0) { p = (Particle)0; p.age = -Rnd(i, 1) * 1.1; p.life = 0; }
    p.age += c.dt;
    if (p.life == 0 || p.age > p.life) {
        if (p.life > 0) p.age = 0;
        uint k = i + c.step * 7919u;
        float a = Rnd(k, 2) * 6.2832, r = sqrt(Rnd(k, 3)) * 26;
        p.pos = float3(cos(a) * r, sin(a) * r, 62);
        p.vel = ember ? float3(cos(a) * 45, sin(a) * 45, 150 + 130 * Rnd(k, 4)) : float3(cos(a) * -6, sin(a) * -6, 65 + 55 * Rnd(k, 4));
        p.life = ember ? 0.9 + Rnd(k, 5) * 0.9 : 0.55 + Rnd(k, 5) * 0.5;
        p.size = ember ? 1.6 + Rnd(k, 6) * 1.6 : 26 + Rnd(k, 6) * 20;
        p.rot = (Rnd(k, 7) - 0.5) * 0.9; p.seed = Rnd(k, 8) * 64; p.kind = ember;
    }
    if (p.age > 0) {
        float3 q = p.pos * 0.018 + float3(0, 0, -c.time * 1.4);
        float3 swirl = float3(Noise(q + 11.1), Noise(q + 37.7), Noise(q + 71.3)) - 0.5;
        p.vel += (swirl * (ember ? 900 : 420) + float3(0, 0, ember ? -120 : 70)) * c.dt;
        p.vel *= 1 - (ember ? 0.9 : 1.6) * c.dt;
        p.pos += p.vel * c.dt;
    }
    buffer[id.x] = p;
}

// The GPU writes the draw arguments, as a GPU emitter would.
[numthreads(1, 1, 1)]
void ArgsCS() {
    RWStructuredBuffer<uint> args = ResourceDescriptorHeap[c.args];
    args[0] = 6; args[1] = c.count; args[2] = 0; args[3] = 0; args[4] = 0;
}

// ── 2. opaque scene: floor (half dark, half light) and a bowl ──────────────
struct Solid { float4 clip : SV_Position; float3 pos : TEXCOORD0; float3 normal : TEXCOORD1; float kind : TEXCOORD2; };
Solid SceneVS(uint v : SV_VertexID) {
    static const float2 Q[6] = { float2(0,0), float2(1,0), float2(1,1), float2(0,0), float2(1,1), float2(0,1) };
    Solid o; float2 q = Q[v % 6]; uint quad = v / 6;
    if (quad == 0) { o.pos = float3((q - 0.5) * 1600, 0); o.normal = float3(0, 0, 1); o.kind = 0; }
    else {
        uint s = (quad - 1) % 32, ring = (quad - 1) / 32;
        static const float2 P[5] = { float2(16, 0), float2(9, 26), float2(30, 48), float2(42, 66), float2(30, 60) };
        float a = (s + q.x) / 32 * 6.2832; float2 h = lerp(P[ring], P[ring + 1], q.y); float2 t = P[ring + 1] - P[ring];
        o.pos = float3(cos(a) * h.x, sin(a) * h.x, h.y);
        o.normal = normalize(float3(cos(a) * t.y, sin(a) * t.y, -t.x)); o.kind = 1;
    }
    o.clip = Project(o.pos);
    return o;
}
float4 ScenePS(Solid i) : SV_Target {
    float flicker = 0.85 + 0.3 * Noise(float3(c.time * 9, 1, 2));
    float3 toFire = float3(0, 0, 95) - i.pos; float d2 = dot(toFire, toFire);
    float3 n = normalize(i.normal);
    float fire = saturate(dot(n, normalize(toFire))) * 5200 * flicker / (d2 + 900);
    float tile = Fbm(i.pos * 0.05);
    float3 albedo = i.kind > 0.5 ? float3(0.09, 0.085, 0.08) : (i.pos.x < 0 ? 0.035 : 0.42) * (0.75 + 0.5 * tile);
    float3 sky = float3(0.10, 0.12, 0.16) * (0.6 + 0.4 * n.z) + saturate(dot(n, normalize(float3(-0.4, -0.5, 0.8)))) * 0.22;
    return float4(albedo * (sky + fire * float3(1.0, 0.42, 0.12)), 1);
}

// ── 3. particles: one quad each, premultiplied alpha ───────────────────────
struct Sprite { float4 clip : SV_Position; float2 uv : TEXCOORD0; nointerpolation float4 data : TEXCOORD1; float view : TEXCOORD2; };
Sprite SpriteVS(uint v : SV_VertexID, uint inst : SV_InstanceID) {
    StructuredBuffer<Particle> buffer = ResourceDescriptorHeap[c.particles];
    Particle p = buffer[inst];
    float t = saturate(p.age / max(p.life, 1e-3));
    float2 q = float2(v & 1, v >> 1) * 2 - 1;
    float3 f, r, u; Basis(f, r, u);
    float2 ext = p.kind > 0.5 ? p.size.xx : p.size * float2(0.75, 1.15) * (0.65 + 0.75 * t);
    float s, k; sincos(p.rot, s, k);
    float2 offset = float2(q.x * k - q.y * s, q.x * s + q.y * k) * ext;
    if (p.kind > 0.5) {  // embers stretch along their velocity on screen
        float2 dir = float2(dot(p.vel, r), dot(p.vel, u)); float len = max(length(dir), 1); dir /= len;
        offset = q.x * float2(-dir.y, dir.x) * p.size * 0.5 + q.y * dir * p.size * (1 + len * 0.012);
    }
    float3 pos = p.pos + r * offset.x + u * offset.y;
    Sprite o; o.clip = Project(pos); o.uv = q; o.view = o.clip.w; o.data = float4(t, p.seed, p.kind, p.age);
    if (p.age <= 0) o.clip = float4(0, 0, 0, 0);
    return o;
}
float3 FireRamp(float x) {
    return x < 0.35 ? lerp(float3(0.10, 0.012, 0.004), float3(1.3, 0.16, 0.02), x / 0.35)
         : x < 0.75 ? lerp(float3(1.3, 0.16, 0.02), float3(5.0, 1.7, 0.28), (x - 0.35) / 0.4)
                    : lerp(float3(5.0, 1.7, 0.28), float3(9.0, 6.2, 3.0), saturate((x - 0.75) / 0.25));
}
float4 SpritePS(Sprite i) : SV_Target {
    Texture2D<float> depth = ResourceDescriptorHeap[c.depth];
    float scene = ViewDepth(depth.Load(int3(i.clip.xy, 0)));
    float soft = saturate((scene - i.view) / 14);  // soft particle, and the depth test at once
    if (soft <= 0) discard;
    float t = i.data.x;
    if (i.data.z > 0.5) {
        float m = saturate(1 - dot(i.uv, i.uv)); float heat = 1 - t;
        return float4(lerp(float3(1.6, 0.2, 0.03), float3(14, 6, 1.6), heat) * m * soft * heat, 0);
    }
    // the layers of one flame: coordinates → source → shape → colour → fade → output
    float2 uv = i.uv; uv.x += (Noise(float3(uv * 1.6, i.data.y + i.data.w * 2.2)) - 0.5) * 0.7;
    float n = Fbm(float3(uv.x * 1.7, uv.y * 1.2 - i.data.w * 2.6, i.data.y));
    float mask = saturate(1 - length(float2(uv.x * 1.15, uv.y + 0.15)));
    float heat = saturate(mask * 1.5 + (n - 0.5) * 1.2 - t * 0.55);
    float body = smoothstep(t * 0.55, t * 0.55 + 0.30, heat);              // erosion over life
    float fade = saturate(t * 9) * saturate((1 - t) * 3) * soft;
    float3 glow = FireRamp(heat * (1.05 - 0.55 * t)) * body * fade * 0.34;
    float cover = body * fade * lerp(0.16, 0.42, t);                       // it also darkens: visible on a light floor
    return float4(glow, cover);
}

// ── 4. a mesh emitter: ground ring with scrolling noise ────────────────────
struct Ring { float4 clip : SV_Position; float2 uv : TEXCOORD0; float2 polar : TEXCOORD1; };
Ring RingVS(uint v : SV_VertexID) {
    static const float2 Q[6] = { float2(0,0), float2(1,0), float2(1,1), float2(0,0), float2(1,1), float2(0,1) };
    float2 q = Q[v % 6]; float a = (v / 6 + q.x) / 64 * 6.2832;
    float t = frac(c.time / 1.4), radius = 40 + 190 * (1 - pow(1 - t, 3));
    float r = radius + (q.y - 1) * (18 + 40 * t);
    Ring o; o.clip = Project(float3(cos(a) * r, sin(a) * r, 1)); o.uv = float2(a, q.y); o.polar = float2(cos(a), sin(a));
    return o;
}
float4 RingPS(Ring i) : SV_Target {
    float t = frac(c.time / 1.4);
    float n = Fbm(float3(i.polar * 5, i.uv.y * 1.5 - c.time * 2));
    float edge = pow(saturate(i.uv.y), 2.5) * saturate((1 - i.uv.y) * 9);
    float a = smoothstep(t * 0.9, t * 0.9 + 0.35, edge * 0.7 + n * 0.75) * edge * saturate((1 - t) * 1.6);
    return float4(float3(3.2, 0.75, 0.12) * a, a * 0.35);
}

// ── 5. bloom and tone mapping, in one full-screen pass ─────────────────────
struct Full { float4 clip : SV_Position; float2 uv : TEXCOORD0; };
Full FullVS(uint v : SV_VertexID) {
    Full o; o.uv = float2((v << 1) & 2, v & 2); o.clip = float4(o.uv * float2(2, -2) + float2(-1, 1), 0, 1); return o;
}
float4 ToneMapPS(Full i) : SV_Target {
    Texture2D hdr = ResourceDescriptorHeap[c.color];
    float3 color = hdr.SampleLevel(LinearClamp, i.uv, 0).rgb, glow = 0; float sum = 0;
    for (int n = 0; n < 48; ++n) {
        float r = sqrt((n + 0.5) / 48), a = n * 2.39996; float w = 1 - r * 0.85;
        glow += min(hdr.SampleLevel(LinearClamp, i.uv + float2(cos(a), sin(a)) * r * 0.075, 0).rgb, 6) * w; sum += w;
    }
    color = color + max(glow / sum - 0.12, 0) * 0.32;
    color = color * (2.51 * color + 0.03) / (color * (2.43 * color + 0.59) + 0.14);  // Narkowicz 2015
    return float4(pow(saturate(color), 1 / 2.2), 1);
}
