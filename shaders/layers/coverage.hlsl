// How much the layer hides what is behind it: 0 only adds light, 1 covers.
void Coverage(inout Layer l, float value) {
    l.cover *= saturate(value);
}
