// Reads one channel of a texture.
void SampleChannel(inout Layer l, Texture2D map, SamplerState map_sampler, float4 map_channel) {
    l.source *= dot(map.Sample(map_sampler, l.uv), map_channel);
}
