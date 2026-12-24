// Poison under the skin: veins, where the green of the source is above `thin`, with branches out of the blue near them, in the
// colour `vein`; and `stain` around them and in blotches between them, which hides at most `least` of the skin.
void Fester(inout Layer l, float3 vein, float3 stain, float thin, float least) {
    float near = smoothstep(0, thin, l.source.g + 0.6 * l.source.a - 0.25);
    float lines = max(smoothstep(thin, 1, l.source.g), 0.8 * near * smoothstep(thin, 1, l.source.b));
    float blotch = max(smoothstep(0.35, 0.75, l.source.a) * 0.7, near) * saturate(least);
    l.color *= lerp(stain, vein, lines);
    l.shape *= max(lines * 0.92, blotch);
    l.gloss = lerp(0.35, 0.7, lines);
}
