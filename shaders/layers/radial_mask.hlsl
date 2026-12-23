// A round shape: full at the centre, nothing at the border. `stretch` narrows it on each axis.
void RadialMask(inout Layer l, float2 stretch, float power) {
    float2 p = (l.uv0 * 2 - 1) * stretch;
    l.shape *= pow(saturate(1 - length(p)), power);
}
