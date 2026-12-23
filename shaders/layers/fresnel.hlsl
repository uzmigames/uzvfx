// Strong where the surface turns away from the camera, `least` where it faces it. A high `power` gives a thin edge.
void Fresnel(inout Layer l, float power, float least) {
    float edge = pow(1 - saturate(abs(dot(normalize(l.normal), normalize(l.view)))), max(power, 0.01));
    l.shape *= lerp(saturate(least), 1, edge);
}
