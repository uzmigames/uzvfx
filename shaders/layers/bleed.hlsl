// Blood out of up to three wounds, each its place on the mesh and how wide it is, in centimetres; 0 wide is none. It soaks the
// skin around a wound, which is dark inside, and runs down below it, `reach` centimetres at the `amount` 1. The source is a
// picture that `wrap` has made tall: its red keeps the runs apart. They are thick, so that the light finds their edges.
void Bleed(inout Layer l, float4 first, float4 second, float4 third, float amount, float reach) {
    float4 wounds[3] = { first, second, third };
    float thick = 0, open = 0;
    for (int i = 0; i < 3; ++i) {
        if (wounds[i].w <= 0) continue;
        float3 to = l.own_position - wounds[i].xyz;
        float wide = wounds[i].w, soaked = wide * saturate(amount * 2) * lerp(0.45, 1.15, l.source.a);
        thick = max(thick, 1 - smoothstep(soaked * 0.75, soaked, length(to)));
        open = max(open, 1 - smoothstep(0, soaked * 0.7, length(to)));
        float below = -to.z, side = length(to.xy) / (wide + 0.4 * max(below, 0)), drop = reach * saturate(amount) * lerp(0.15, 1.25, l.source.g);
        float run = smoothstep(0.5, 0.6, l.source.r + 0.14 - 0.24 * saturate(below / max(reach, 1))) * (1 - smoothstep(0.75, 1.1, side));
        thick = max(thick, run * step(0, below) * (1 - smoothstep(drop * 0.92, drop, below)));
    }
    float high = thick * 0.35;
    float3 x = ddx(l.position), y = ddy(l.position), a = cross(y, l.normal), b = cross(l.normal, x);
    float area = dot(x, a);
    float3 slope = (ddx(high) * a + ddy(high) * b) * sign(area) / max(abs(area), 1e-9);
    l.normal = normalize(l.normal - slope / max(1, length(slope)));
    l.shape *= thick;
    l.color *= 1 - 0.8 * open;
    l.source.r = thick;
}
