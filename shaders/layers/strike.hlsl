// Lightning from a sheet of bolts: `rate` times a second it jumps to another frame or to its mirror picture, and never blends
// two, because a bolt does not move. Gives the source its red, the line, and its green, the light around it.
void Strike(inout Layer l, Texture2D book, SamplerState book_sampler, float4 book_sheet, float rate) {
    float jump = floor(l.seconds * rate), chance = frac(sin(l.random * 91.7 + jump * 12.9898) * 43758.5453);
    float frame = floor(chance * book_sheet.z), side = frac(chance * 57.31) < 0.5 ? -1 : 1;
    float2 at = float2((l.uv0.x - 0.5) * side + 0.5, l.uv0.y), across = ddx(at) / book_sheet.xy, down = ddy(at) / book_sheet.xy, size;
    book.GetDimensions(size.x, size.y);
    float texel = exp2(ceil(log2(max(max(length(across * size), length(down * size)), 1))));
    float2 border = min(0.5 * texel * book_sheet.xy / size, 0.5);
    at = clamp(at, border, 1 - border) + float2(fmod(frame, book_sheet.x), floor(frame / book_sheet.x));
    l.source = book.SampleGrad(book_sampler, at / book_sheet.xy, across, down);
}
