// Around the middle: u runs `tile.x` times around, which must be a whole number, and v `tile.y` times from the middle to the
// border. `twist` turns the outside against the middle, in turns, so that rays become a spiral. It moves by `speed` a second.
void Polar(inout Layer l, float2 tile, float2 speed, float twist) {
    float2 p = l.uv0 * 2 - 1;
    float away = length(p), turn = atan2(p.y, p.x) * 0.15915494 + twist * away;
    // Where one turn ends, the other count goes on, so there is no line where the picture starts again.
    float other = frac(turn);
    float2 one = float2(ddx_coarse(turn), ddy_coarse(turn)), two = float2(ddx_coarse(other), ddy_coarse(other));
    turn = dot(abs(one), 1) <= dot(abs(two), 1) ? turn : other;
    l.uv = float2(turn, away) * tile + speed * l.seconds + frac(l.random * float2(7, 3.77)) * float2(0, 1);
}
