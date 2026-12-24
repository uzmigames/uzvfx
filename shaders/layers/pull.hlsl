// Draws the picture behind towards the middle of the sprite, by up to `strength` centimetres: what bends light, as a black
// hole. A negative one pushes it out, as a blast does. `hole` is the share of the sprite that stays as it is, for what
// stands in the middle.
void Pull(inout Layer l, float strength, float hole) {
    float2 p = l.uv0 * 2 - 1;
    float away = length(p), in_ring = saturate((away - hole) / max(1 - hole, 0.01));
    float much = 6.75 * in_ring * (1 - in_ring) * (1 - in_ring);
    // Where the middle is on the screen, however the sprite lies or is turned.
    float2 right = ddx(l.uv0), down = ddy(l.uv0);
    float2 way = float2(p.y * down.x - p.x * down.y, p.y * right.x - p.x * right.y) * (right.x * down.y < right.y * down.x ? -1 : 1);
    l.offset += way / max(length(way), 1e-12) * strength * much * l.shape * l.fade;
}
