// A shape from a picture that covers the whole sprite. The source bends it by up to `bend` of its size.
void Mask(inout Layer l, Texture2D map, SamplerState map_sampler, float4 map_channel, float bend) {
    float2 at = l.uv0 + (l.source.r - 0.5) * bend;
    l.shape *= all(at == saturate(at)) ? dot(map.Sample(map_sampler, at), map_channel) : 0;
}
