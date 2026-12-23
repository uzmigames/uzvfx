// Eats the shape away where the source is weak. Raise `threshold` over the life of the particle.
void Erosion(inout Layer l, float threshold, float softness) {
    float body = l.shape * (0.35 + l.source.r);
    l.shape = smoothstep(threshold, threshold + max(softness, 0.001), body);
    l.source.r = saturate(body);
}
