// A hot line and the light around it: `core` where the source has red, `halo` by the square of its green.
void Filament(inout Layer l, float3 core, float3 halo) {
    l.color *= core * l.source.r + halo * l.source.g * l.source.g;
}
