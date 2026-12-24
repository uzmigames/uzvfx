// The relief of a mesh, from the texture that was made with it (library/models): red and green say where the surface faces,
// to the right and down in the picture, blue how open the place is, and alpha how high it lies, 0 in a crack and 1 on an
// edge. What follows sees the relief: the light, `rim`, `fresnel`. `strength` is that of the relief, and `hollow` how dark a
// closed place is. The source becomes height, openness, height, 1.
float3 Bent(float3 normal, float3 position, float2 uv, float2 p) {
    float3 x = ddx(position), y = ddy(position);
    float2 ux = ddx(uv), uy = ddy(uv);
    float3 right = x * uy.y - y * ux.y, down = y * ux.x - x * uy.x;
    right -= normal * dot(normal, right);
    down -= normal * dot(normal, down);
    p *= ux.x * uy.y < uy.x * ux.y ? -1 : 1;
    right *= p.x / max(length(right), 1e-12);
    down *= p.y / max(length(down), 1e-12);
    return normalize(normal * sqrt(max(1 - dot(p, p), 0.01)) + right + down);
}
void Carved(inout Layer l, Texture2D maps, SamplerState maps_sampler, float strength, float hollow) {
    float4 found = maps.Sample(maps_sampler, l.uv0);
    l.normal = Bent(l.normal, l.position, l.uv0, (found.rg * 255 - 128) / 127 * strength);
    l.source = float4(found.a, found.b, found.a, 1);
    l.color *= lerp(1, found.b, hollow);
}
