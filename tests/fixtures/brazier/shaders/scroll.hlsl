// Tiles and moves the coordinates. Every particle starts somewhere else, so that no two look the same.
void Scroll(inout Layer l, float2 tile, float2 speed) {
    l.uv = l.uv * tile + speed * l.seconds + frac(l.random * float2(7.13, 3.77));
}
