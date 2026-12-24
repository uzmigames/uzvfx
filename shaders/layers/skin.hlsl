// The colour and the shine of a surface, from a picture that keeps its colour around a third: the colour of the particle stays
// the mean. Its alpha is how it shines, times `shine`. The grain stands out by `bump`, as if what is bright were high.
float Bright(Texture2D map, SamplerState map_sampler, float2 uv) { return dot(map.Sample(map_sampler, uv).rgb, float3(0.3, 0.6, 0.1)); }

float3 Grained(float3 normal, float3 position, float2 uv, float2 p) {
    float3 x = ddx(position), y = ddy(position);
    float2 ux = ddx(uv), uy = ddy(uv);
    float3 right = x * uy.y - y * ux.y, down = y * ux.x - x * uy.x;
    right -= normal * dot(normal, right);
    down -= normal * dot(normal, down);
    p *= ux.x * uy.y < uy.x * ux.y ? -1 : 1;
    return normalize(normal + right * (p.x / max(length(right), 1e-12)) + down * (p.y / max(length(down), 1e-12)));
}
void Skin(inout Layer l, Texture2D map, SamplerState map_sampler, float strength, float shine, float bump) {
    float2 size;
    map.GetDimensions(size.x, size.y);
    float2 next = max(1 / size, max(abs(ddx(l.uv)), abs(ddy(l.uv))));
    float4 found = map.Sample(map_sampler, l.uv);
    float here = dot(found.rgb, float3(0.3, 0.6, 0.1));
    float2 rise = float2(Bright(map, map_sampler, l.uv + float2(next.x, 0)), Bright(map, map_sampler, l.uv + float2(0, next.y))) - here;
    l.normal = Grained(l.normal, l.position, l.uv, clamp(-rise * bump, -0.8, 0.8));
    l.color *= lerp(1, found.rgb * 3, strength);
    l.gloss = saturate(found.a * shine);
}
