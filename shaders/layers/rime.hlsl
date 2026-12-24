// Ice on a body: `milk` where it has just come, on what faces up, along its crystals and where it turns away, and otherwise
// `clear`, which hides only `least` of the skin below. What is clear shines more.
void Rime(inout Layer l, float3 clear, float3 milk, float least) {
    float turned = pow(1 - saturate(abs(dot(l.normal, l.view))), 2.5);
    float grain = lerp(0.35, 1.25, l.source.a) * lerp(0.7, 1.1, l.source.b);
    float crystals = smoothstep(0.55, 0.95, l.source.b) * 0.5;
    float fallen = smoothstep(-0.25, 0.7, l.normal.z) * grain;
    float white = saturate(max(smoothstep(0.1, 0.9, l.source.r), max(crystals, fallen)) + turned * 0.6 * grain);
    l.color *= lerp(clear, milk, white);
    l.shape *= lerp(saturate(least), 1, white);
    l.gloss = lerp(0.88, 0.35, white);
}
