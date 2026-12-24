// Light out of the cracks: where the source is lower than `level`, and softer up to `soft` above it. A `level` that falls
// over the life lets a molten stone go cold. Each particle flickers on its own by the share `flicker`.
void Seams(inout Layer l, float3 color, float level, float soft, float flicker) {
    float lit = 1 - smoothstep(level, level + max(soft, 0.001), l.source.r);
    float beat = 0.5 + 0.5 * sin(l.seconds * 11 + l.random * 40) * sin(l.seconds * 6.3 + l.random * 17);
    l.glow += color * (lit * lit * (1 - flicker * beat));
}
