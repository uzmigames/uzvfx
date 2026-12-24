// Where smoke faces: `p` to the right and down, and the rest to the camera. `at` is the place from the camera and `uv` 0 to
// 1 over the picture. The Unreal materials have it too.
float3 RoundNormal(float3 at, float2 uv, float2 p) {
    float3 x = ddx(at), y = ddy(at);
    float2 ux = ddx(uv), uy = ddy(uv);
    float3 facing = cross(x, y), right = x * uy.y - y * ux.y, down = y * ux.x - x * uy.x;
    facing *= dot(facing, at) > 0 ? -1 : 1;
    p *= ux.x * uy.y < uy.x * ux.y ? -1 : 1;
    right *= p.x / max(length(right), 1e-12);
    down *= p.y / max(length(down), 1e-12);
    float3 normal = facing * (sqrt(saturate(1 - dot(p, p))) / max(length(facing), 1e-12)) + right + down;
    return normal / max(length(normal), 1e-6);
}
