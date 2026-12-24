// A picture laid on a body from three sides, by the place on the mesh itself: it needs no coordinates, and stays where it is
// when the body moves. One picture is `size` centimetres wide and `tall` times as high, and it runs down by `run` pictures a
// second. The source takes all four channels.
void Wrap(inout Layer l, Texture2D map, SamplerState map_sampler, float size, float tall, float run) {
    float3 at = l.own_position / max(size, 0.01), side = pow(abs(l.own_normal), 4);
    at.z = at.z / max(tall, 0.01) + run * l.seconds;
    side /= max(side.x + side.y + side.z, 1e-6);
    l.source = map.Sample(map_sampler, at.yz) * side.x + map.Sample(map_sampler, at.xz + 0.37) * side.y + map.Sample(map_sampler, at.xy + 0.71) * side.z;
}
