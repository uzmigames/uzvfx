// What a blade leaves in the air, on a mesh or ribbon whose u runs with the blow and whose v runs out to the tip. Along u it
// ends hard at `head` and fades over `tail` behind it; across, it is full at the tip and `thin` times weaker inwards. Raise
// `head` from 0 to above 1 over the blow.
void Sweep(inout Layer l, float head, float tail, float thin) {
    float behind = head - l.uv0.x;
    float along = saturate(behind / 0.04) * saturate(1 - behind / max(tail, 0.01));
    l.shape *= along * pow(saturate(l.uv0.y), max(thin, 0.01)) * saturate((1 - l.uv0.y) / 0.03);
}
