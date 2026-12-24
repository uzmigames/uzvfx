// Small waves on a surface, or the lumps of something wet: what follows sees them, the light, `rim`, `fresnel`. They are the
// heights of a picture, `tile` times over the surface, that moves by `speed` a second; `strength` is how steep they are.
// Two of them with other speeds make water that lives. The source is multiplied by the height.
float3 Leaning(float3 normal, float3 position, float2 uv, float2 slope) {
    float3 x = ddx(position), y = ddy(position);
    float2 ux = ddx(uv), uy = ddy(uv);
    float3 right = x * uy.y - y * ux.y, down = y * ux.x - x * uy.x;
    right -= normal * dot(normal, right);
    down -= normal * dot(normal, down);
    slope *= ux.x * uy.y < uy.x * ux.y ? -1 : 1;
    right *= slope.x / max(length(right), 1e-12);
    down *= slope.y / max(length(down), 1e-12);
    return normalize(normal + right + down);
}
void Waves(inout Layer l, Texture2D map, SamplerState map_sampler, float4 map_channel, float2 tile, float2 speed, float strength) {
    float2 at = l.uv0 * tile + speed * l.seconds, size;
    map.GetDimensions(size.x, size.y);
    // As far apart as the pixels are, or the light would flicker far away.
    float2 apart = max(1 / size, 0.5 * (abs(ddx(at)) + abs(ddy(at))));
    float height = dot(map.Sample(map_sampler, at), map_channel);
    float right = dot(map.Sample(map_sampler, at + float2(apart.x, 0)), map_channel);
    float down = dot(map.Sample(map_sampler, at + float2(0, apart.y)), map_channel);
    l.normal = Leaning(l.normal, l.position, l.uv0, (height - float2(right, down)) / apart * strength);
    l.source.r *= height;
}
