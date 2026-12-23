// Bends the coordinates with a moving noise.
void Wobble(inout Layer l, Texture2D noise, SamplerState noise_sampler, float4 noise_channel, float2 tile, float2 speed, float strength) {
    float2 at = l.uv0 * tile + speed * l.seconds + l.random;
    float x = dot(noise.Sample(noise_sampler, at), noise_channel);
    float y = dot(noise.Sample(noise_sampler, at.yx + 0.37), noise_channel);
    l.uv += (float2(x, y) - 0.5) * strength;
}
