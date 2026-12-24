// Light where the surface turns away from the camera, and where the source is strong: ice, crystal, a soul, a shield. It is
// `color` strong at the edge, `power` sharp, and `inside` is the share that the source gives everywhere.
void Rim(inout Layer l, float3 color, float power, float inside) {
    float edge = pow(saturate(1 - abs(dot(l.normal, l.view))), power);
    l.glow += color * (edge + inside * l.source.r * l.source.r);
}
