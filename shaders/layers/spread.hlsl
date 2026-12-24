// How far something has come over a body: at `amount` 0 it is not there, and at 1 it is everywhere. It comes first to the
// height `from` and last to `to`, in centimetres on the mesh, and `rough` is how ragged the red of the source makes its front.
// Then that red is the front: 1 where it has just come, and 0 from `wide` behind it.
void Spread(inout Layer l, float amount, float from, float to, float rough, float wide) {
    float way = saturate((l.own_position.z - from) / (abs(to - from) < 0.01 ? 0.01 : to - from));
    float behind = saturate(amount) * (1.05 + wide) - 0.05 - lerp(way, l.source.r, rough);
    l.shape *= smoothstep(-0.05, 0, behind);
    l.source.r = 1 - saturate(behind / max(wide, 0.001));
}
