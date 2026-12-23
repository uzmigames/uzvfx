// From the drawn light to the picture: distortion, bloom, tone mapping, and the measurements.
struct Constants {
    uint source, other, painted, results;
    uint first_result, tiles_across;
    float2 texel;
    float strength;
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

// `strength` is the share of the light that spreads. The source has twice the size of the picture, so one sample
// is the mean of four.
float4 ToneMapPS(Full i) : SV_Target {
    Texture2D bloom = ResourceDescriptorHeap[c.other];
    float3 color = lerp(Sample(i.uv), bloom.SampleLevel(clamped, i.uv, 0).rgb, c.strength);
    color = color * (2.51 * color + 0.03) / (color * (2.43 * color + 0.59) + 0.14);  // Narkowicz, 2015
    return float4(pow(saturate(color), 1 / 2.2), 1);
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
