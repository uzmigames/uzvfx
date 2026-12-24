// Tears a sheet into strands along v, where the source is weak: closed up to the source `from` at v = 0, and `to` at v = 1.
// For water that falls and for a flag that burns away.
void Tear(inout Layer l, float from, float to, float soft) {
    float level = lerp(from, to, l.uv0.y);
    l.shape *= smoothstep(level, level + max(soft, 0.001), l.source.r);
}
