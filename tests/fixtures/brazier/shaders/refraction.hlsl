// Moves the picture behind by the source, up to `strength` centimetres.
void Refraction(inout Layer l, float strength) {
    l.offset += (l.source.rg - 0.5) * 2 * strength * l.shape * l.fade;
}
