// How a lit surface shines: from `least` in its hollows to `most` on its edges, by the source. 0 is dull, and 1 a mirror.
void Gloss(inout Layer l, float least, float most) {
    l.gloss = lerp(least, most, saturate(l.source.r));
}
