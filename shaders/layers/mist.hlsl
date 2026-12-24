// Fog that lies on the ground, for a renderer `volume`: it goes through the box, from where the line of sight comes in to
// where it leaves or meets something solid. The hills of the fog are a picture, `tile` times over the box, that drifts by
// `speed` a second over another one which goes the other way, and the highest reach the top. `density` is how much the height
// of the box hides, seen from above. It thins out towards the four sides.
float Hills(Texture2D map, SamplerState map_sampler, float4 map_channel, float2 uv, float2 tile, float2 drift, float level) {
    float wide = dot(map.SampleLevel(map_sampler, uv * tile + drift, level), map_channel);
    float other = dot(map.SampleLevel(map_sampler, uv * tile * 1.7 - drift.yx * 1.6 + 0.37, level), map_channel);
    return saturate(wide * 0.8 + other * 0.55 - 0.25) * smoothstep(0, 0.6, 1 - length(uv * 2 - 1));
}
void Mist(inout Layer l, Texture2D map, SamplerState map_sampler, float4 map_channel, float density, float2 tile, float2 speed) {
    static const int kSteps = 26;
    static const float kApart = 0.015;
    float2 drift = speed * l.seconds + frac(l.random * float2(7.13, 3.77)), pixels;
    map.GetDimensions(pixels.x, pixels.y);
    float3 way = l.leave - l.enter;
    float path = length(way * l.extent) / max(l.extent.z, 1), far = l.view_depth + 1;
    // Fog has no hard lumps: the hills come from a small copy of the picture, 1/8 as wide, and only its veils from a larger one.
    float sharp = max(log2(max(tile.x * pixels.x / max(l.extent.x, 1) * far * 0.0012, 1e-3)), 0), level = max(sharp, 3);

    // Each step starts a little further in for each pixel, so that the steps do not show as shelves.
    float begin = frac(sin(dot(l.view, float3(12.9898, 78.233, 37.719))) * 43758.5453);
    float through = 1, light = 0, weight = 1e-4;
    float3 place = 0;
    for (int i = 0; i < kSteps; ++i) {
        float3 at = l.enter + way * ((i + begin) / kSteps);
        float over = Hills(map, map_sampler, map_channel, at.xy, tile, drift, level) - at.z;
        float veil = dot(map.SampleLevel(map_sampler, at.xy * tile * 3.1 + drift * 2.3 + at.z * 0.09, sharp + 1), map_channel);
        float stays = exp(-saturate(over * 2.2) * saturate(0.25 + 1.5 * veil) * density * path / kSteps), taken = through * (1 - stays);
        // From above comes the most light: what lies deep is darker.
        light += taken * lerp(0.6, 1, exp(-max(over, 0) * 2.2));
        place += taken * at;
        weight += taken;
        through *= stays;
    }
    float2 uv = place.xy / weight;
    float here = Hills(map, map_sampler, map_channel, uv, tile, drift, level);
    float right = Hills(map, map_sampler, map_channel, uv + float2(kApart, 0), tile, drift, level);
    float down = Hills(map, map_sampler, map_channel, uv + float2(0, kApart), tile, drift, level);
    float2 slope = (here - float2(right, down)) * l.extent.z / (kApart * max(l.extent.xy, 1));
    l.normal = normalize(float3(0, 0, 1.5) + l.across * slope.x + l.along * slope.y);
    l.color *= light / weight;
    l.shape *= 1 - through;
}
