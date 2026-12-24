// Ice on a body: `milk` where it has just come, on what faces up, along its crystals and where it turns away, and otherwise
// `clear`, which hides only `least` of the skin below. What is clear shines more.
void Rime(inout Layer l, float3 clear, float3 milk, float least) {
    float turned = pow(1 - saturate(abs(dot(l.normal, l.view))), 2.5);
    float crystals = smoothstep(0.4, 0.8, l.source.b) * lerp(0.25, 1, l.source.a);
    float fallen = smoothstep(0.1, 0.8, l.normal.z + (l.source.a - 0.5) * 0.9);
    float white = saturate(max(smoothstep(0.1, 0.9, l.source.r), max(crystals * 0.8, fallen)) + turned * 0.7);
    l.color *= lerp(clear, milk, white);
    l.shape *= lerp(saturate(least), 1, white);
    l.gloss = lerp(0.88, 0.35, white);
}
