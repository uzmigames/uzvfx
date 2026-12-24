// A drop or a bubble on a flat sprite: it faces outwards from its middle, up to `strength` at the border, and the light and
// `rim` see it as round.
float3 Round(float3 normal, float3 position, float2 uv, float2 p) {
    float3 x = ddx(position), y = ddy(position);
    float2 ux = ddx(uv), uy = ddy(uv);
    float3 right = x * uy.y - y * ux.y, down = y * ux.x - x * uy.x;
    p *= ux.x * uy.y < uy.x * ux.y ? -1 : 1;
    right *= p.x / max(length(right), 1e-12);
    down *= p.y / max(length(down), 1e-12);
    return normalize(normal * sqrt(max(1 - dot(p, p), 0.02)) + right + down);
}
void Lens(inout Layer l, float strength) {
    l.normal = Round(l.normal, l.position, l.uv0, (l.uv0 * 2 - 1) * strength);
}
