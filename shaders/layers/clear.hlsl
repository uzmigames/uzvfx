// Something clear, for the blend mode `cover`: it hides `least` of what is behind it, more where it turns away from the
// camera, and all of it where it is foam, which is where the source is above `foam`. A drop without foam has 2 there.
void Clear(inout Layer l, float least, float foam, float soft) {
    float turned = pow(1 - saturate(abs(dot(l.normal, l.view))), 3);
    float hides = lerp(saturate(least), 1, max(smoothstep(foam, foam + max(soft, 0.001), l.source.r), turned * 0.5));
    l.cover *= hides;
    l.color *= hides;
}
