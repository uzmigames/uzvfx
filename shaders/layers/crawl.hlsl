// Lightning that crawls over a body: thin lines, `width` centimetres, that jump to other places `rate` times a second. They run
// where a picture of clouds crosses its middle, one picture on `size` centimetres, and each time only over some of the body.
// Gives the source its red, the line, and its green, the light around it, for `filament`.
void Crawl(inout Layer l, Texture2D map, SamplerState map_sampler, float size, float rate, float width) {
    float jump = floor(l.seconds * rate) + l.random * 91.7;
    float3 chance = frac(sin(jump * float3(12.9898, 78.233, 37.719)) * 43758.5453), at = l.own_position / max(size, 0.01) + chance, side = pow(abs(l.own_normal), 4);
    side /= max(side.x + side.y + side.z, 1e-6);
    float4 found = map.Sample(map_sampler, at.yz) * side.x + map.Sample(map_sampler, at.xz) * side.y + map.Sample(map_sampler, at.xy) * side.z;
    float away = abs(found.r - 0.5), change = length(float2(ddx(found.r), ddy(found.r))), pixel = max(length(ddx(l.own_position)), length(ddy(l.own_position)));
    // How far the line is, in centimetres; it is never thinner than a pixel.
    float far = away / max(change, 1e-4) * pixel, thin = max(width, pixel), here = smoothstep(0.25, 0.85, sin(dot(at, (chance - 0.5) * 14)));
    l.source = float4(saturate(1.5 - far / thin) * min(1, width / pixel * 1.5), exp(-far / (width * 5)), 0, 1) * here;
}
