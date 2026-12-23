// Colour by strength: dark and weak on the left of the gradient, hot and strong on the right.
void Ramp(inout Layer l, Texture2D gradient, SamplerState gradient_sampler, float intensity, float offset) {
    float at = clamp(l.source.r + offset, 0.004, 0.996);
    l.color *= gradient.SampleLevel(gradient_sampler, float2(at, 0.5), 0).rgb * intensity;
}
