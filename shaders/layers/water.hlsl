// Water that is seen into, for the blend mode `cover`: `deep` is its colour, and `clear` centimetres of it hide two thirds of
// what is below. White foam lies where something stands in it or comes near its surface, up to `foam` centimetres, and is
// broken up by the source.
void Water(inout Layer l, float3 deep, float clear, float foam) {
    float depth = max(l.scene_depth - l.view_depth, 0);
    float hides = 1 - exp(-depth / max(clear, 0.01));
    float white = saturate(1 - depth / max(foam, 0.01));
    white = smoothstep(0.45, 0.8, white * (0.3 + 1.7 * l.source.r));
    l.color = lerp(l.color * deep * hides, l.color, white);
    l.cover *= lerp(hides, 1, white);
    l.fade *= saturate(depth / 1.5);
}
