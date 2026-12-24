// What a line has burnt, from a sheet of lightning: the line by `line_part`, and the soot around it by `around`.
void Brand(inout Layer l, float line_part, float around) {
    l.shape *= saturate(l.source.r * line_part + l.source.g * l.source.g * around);
}
