// What the generated part of a material uses to read its values. `pair` and `share` are the two particles that a
// pixel lies between: the same one twice, except in a ribbon.

float4 Value(uint slot, uint2 pair, float share) {
    StructuredBuffer<float4> inputs = ResourceDescriptorHeap[c.inputs];
    uint first = c.first_input + slot;
    return lerp(inputs[first + pair.x * c.inputs_per_particle], inputs[first + pair.y * c.inputs_per_particle], share);
}
// Of the whole draw: entry 0 has the pivot, the stretch and the depth of a decal; then the textures.
float4 Binding(uint slot) {
    StructuredBuffer<float4> inputs = ResourceDescriptorHeap[c.inputs];
    return inputs[c.bindings + slot];
}
Texture2D BoundTexture(uint slot) { return ResourceDescriptorHeap[(uint)Binding(slot).x]; }
