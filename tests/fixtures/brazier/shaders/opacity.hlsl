// Fades with a value, usually a curve over life.
void Opacity(inout Layer l, float value) {
    l.fade *= saturate(value);
}
