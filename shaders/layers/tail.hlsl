// Lets what flies go cold behind its head, on a mesh whose u runs to the head: the source loses `cooled` at the far end, and
// less towards the head. What is weak goes out first, so the end is torn and not cut. Above 1 nothing is left at the end.
void Tail(inout Layer l, float cooled) {
    float behind = saturate(1 - l.uv0.x);
    l.source.r = max(l.source.r - cooled * behind * sqrt(behind), 0);
    l.shape *= smoothstep(0, 0.35, l.uv0.x) * saturate(min(l.uv0.y, 1 - l.uv0.y) / 0.06);
}
