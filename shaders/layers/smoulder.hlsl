// Burnt skin: black, with fire at its front, which is the red of the source, and in its cracks, where the blue is above
// `cracks`. The cracks breathe `pace` times a second, each place at its own time. The left of the gradient must be black.
void Smoulder(inout Layer l, Texture2D gradient, SamplerState gradient_sampler, float intensity, float cracks, float pace) {
    float breath = 0.55 + 0.45 * sin(6.2831853 * (l.seconds * pace + l.source.a * 2 + l.own_position.z * 0.011));
    float open = smoothstep(cracks, 1, l.source.b) * breath;
    float heat = clamp(max(l.source.r * l.source.r, open), 0.004, 0.996);
    l.color *= lerp(0.6, 1.5, l.source.a);
    l.glow += gradient.SampleLevel(gradient_sampler, float2(heat, 0.5), 0).rgb * intensity * l.shape;
}
