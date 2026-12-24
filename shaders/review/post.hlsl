// From the drawn light to the picture: distortion, bloom, tone mapping, and the measurements.
struct Constants {
    uint source, other, painted, results;
    uint first_result, tiles_across;
    float2 texel;
    float strength;
    float exposure, vignette, grain;
    uint moment;
};
ConstantBuffer<Constants> c : register(b0);
SamplerState clamped : register(s2);

struct Full { float4 clip : SV_Position; float2 uv : TEXCOORD0; };
Full FullVS(uint v : SV_VertexID) {
    Full o;
    o.uv = float2((v << 1) & 2, v & 2);
    o.clip = float4(o.uv * float2(2, -2) + float2(-1, 1), 0, 1);
    return o;
}

// A number from 0 to 1 for a pixel and a moment (PCG3D of Jarzynski and Olano, 2020).
float Dice(uint3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16;
    v.x += v.y * v.z;
    return (v.x >> 8) / 16777216.0;
}

float3 Sample(float2 uv) { Texture2D source = ResourceDescriptorHeap[c.source]; return source.SampleLevel(clamped, uv, 0).rgb; }

// Everything drawn so far moves, also what glows. A value that is not a number becomes black here.
float4 DistortPS(Full i) : SV_Target {
    Texture2D offsets = ResourceDescriptorHeap[c.other];
    float2 offset = clamp(offsets.SampleLevel(clamped, i.uv, 0).rg, -0.25, 0.25);
    return float4(min(max(Sample(i.uv - offset), 0), 60000), 1);
}

// Half the size, with 13 samples (Jimenez, 2014).
float4 DownPS(Full i) : SV_Target {
    float2 t = c.texel;
    float3 middle = Sample(i.uv + t * float2(-1, -1)) + Sample(i.uv + t * float2(1, -1)) + Sample(i.uv + t * float2(-1, 1)) + Sample(i.uv + t * float2(1, 1));
    float3 corners = Sample(i.uv + t * float2(-2, -2)) + Sample(i.uv + t * float2(2, -2)) + Sample(i.uv + t * float2(-2, 2)) + Sample(i.uv + t * float2(2, 2));
    float3 sides = Sample(i.uv + t * float2(0, -2)) + Sample(i.uv + t * float2(-2, 0)) + Sample(i.uv + t * float2(2, 0)) + Sample(i.uv + t * float2(0, 2));
    return float4(middle * 0.125 + Sample(i.uv) * 0.125 + sides * 0.0625 + corners * 0.03125, 1);
}

// Adds a smaller size, widened, to the one above it.
float4 UpPS(Full i) : SV_Target {
    float2 t = c.texel;
    float3 sum = Sample(i.uv) * 4;
    sum += (Sample(i.uv + t * float2(-1, 0)) + Sample(i.uv + t * float2(1, 0)) + Sample(i.uv + t * float2(0, -1)) + Sample(i.uv + t * float2(0, 1))) * 2;
    sum += Sample(i.uv + t * float2(-1, -1)) + Sample(i.uv + t * float2(1, -1)) + Sample(i.uv + t * float2(-1, 1)) + Sample(i.uv + t * float2(1, 1));
    return float4(sum / 16, c.strength);
}

// `strength` is the share of the light that spreads. The source has twice the size of the picture. Its four points are
// mixed as they look on a screen, and not before: otherwise a spark smaller than a pixel would be far brighter than in a
// game, where a pixel that it covers can only be white. The pictures of the review have an exposure of 1, and neither
// vignette nor grain; only the window has them.
float4 ToneMapPS(Full i) : SV_Target {
    Texture2D source = ResourceDescriptorHeap[c.source], bloom = ResourceDescriptorHeap[c.other];
    float2 size;
    source.GetDimensions(size.x, size.y);
    float3 spread = bloom.SampleLevel(clamped, i.uv, 0).rgb, sum = 0;
    float2 away = i.uv - 0.5;
    float light = c.exposure * (1 - c.vignette * smoothstep(0.1, 0.6, dot(away, away)));
    for (uint corner = 0; corner < 4; ++corner) {
        float3 color = lerp(Sample(i.uv + (float2(corner & 1, corner >> 1) - 0.5) / size), spread, c.strength) * light;
        sum += saturate(color * (2.51 * color + 0.03) / (color * (2.43 * color + 0.59) + 0.14));  // Narkowicz, 2015
    }
    return float4(pow(sum / 4, 1 / 2.2) + c.grain * (Dice(uint3(i.clip.xy, c.moment)) - 0.5), 1);
}

// How many times each pixel is painted: blue once, green 4 times, yellow 8, red 16, white 32 and more.
float4 OverdrawPS(Full i) : SV_Target {
    Texture2D painted = ResourceDescriptorHeap[c.painted];
    float times = painted.SampleLevel(clamped, i.uv, 0).r;
    static const float3 kSteps[6] = { float3(0, 0, 0), float3(0.05, 0.15, 0.6), float3(0.05, 0.6, 0.25), float3(0.95, 0.85, 0.1), float3(0.9, 0.12, 0.05), float3(1, 1, 1) };
    float at = times < 1 ? times : times < 4 ? 1 + log2(times) / 2 : min(log2(times), 5);
    uint low = min((uint)at, 4);
    float3 scene = Sample(i.uv);
    return float4(lerp(kSteps[low], kSteps[low + 1], at - low) + 0.12 * saturate(pow(max(dot(scene, float3(0.2126, 0.7152, 0.0722)), 0), 1 / 2.2)) * saturate(1 - times), 1);
}

struct Tile { uint covered; float light; float peak; uint painted; float times; float most_times; uint2 unused; };
groupshared float4 shared_pixels[256];  // covered, light, peak, times painted

// `source` is the scene alone and `other` the scene with the effect. One result for each 16 x 16 pixels.
[numthreads(16, 16, 1)]
void MeasureCS(uint3 pixel : SV_DispatchThreadID, uint3 group : SV_GroupID, uint index : SV_GroupIndex) {
    Texture2D scene = ResourceDescriptorHeap[c.source], effect = ResourceDescriptorHeap[c.other], painted = ResourceDescriptorHeap[c.painted];
    const float3 weight = float3(0.2126, 0.7152, 0.0722);
    float3 a = scene.Load(int3(pixel.xy, 0)).rgb, b = effect.Load(int3(pixel.xy, 0)).rgb;
    float3 seen = abs(b / (1 + b) - a / (1 + a));
    bool covered = max(seen.x, max(seen.y, seen.z)) > 0.01;
    shared_pixels[index] = float4(covered, covered ? dot(b - a, weight) : 0, covered ? dot(b, weight) : 0, painted.Load(int3(pixel.xy, 0)).r);
    GroupMemoryBarrierWithGroupSync();
    if (index != 0) return;
    Tile tile = (Tile)0;
    for (uint i = 0; i < 256; ++i) {
        float4 p = shared_pixels[i];
        tile.covered += (uint)p.x;
        tile.light += p.y;
        tile.peak = max(tile.peak, p.z);
        tile.painted += p.w > 0;
        tile.times += p.w;
        tile.most_times = max(tile.most_times, p.w);
    }
    RWStructuredBuffer<Tile> tiles = ResourceDescriptorHeap[c.results];
    tiles[c.first_result + group.y * c.tiles_across + group.x] = tile;
}
