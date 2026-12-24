// Light that hot parts give, by their heat in the source: the colour on the left of the gradient is that of what is cold, and
// must be black. Raise `cooled` over the life of the particle: what is weak goes out first.
void Burn(inout Layer l, Texture2D gradient, SamplerState gradient_sampler, float intensity, float cooled) {
    float at = clamp(l.source.r - max(cooled, 0), 0.004, 0.996);
    l.glow += gradient.SampleLevel(gradient_sampler, float2(at, 0.5), 0).rgb * intensity;
}
