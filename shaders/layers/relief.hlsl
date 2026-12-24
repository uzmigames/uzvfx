// The source as heights, `height` centimetres from 0 to 1, by the share that `channels` gives to each channel: the light sees
// them, and so do `rim` and `fresnel`. It needs no coordinates.
void Relief(inout Layer l, float4 channels, float height) {
    float high = dot(l.source, channels) * height;
    float3 x = ddx(l.position), y = ddy(l.position), a = cross(y, l.normal), b = cross(l.normal, x);
    float area = dot(x, a);
    float3 slope = (ddx(high) * a + ddy(high) * b) * sign(area) / max(abs(area), 1e-9);
    // Far away a pixel spans many heights, and says nothing about any of them.
    l.normal = normalize(l.normal - slope / max(1, length(slope)));
}
