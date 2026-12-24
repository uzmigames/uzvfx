// Smoke and fire that were simulated (`uzvfx generate`): `book` holds heat, cover and the way to the next frame, `light` where
// it is lit from. On its way from one frame to the next each part moves, so that few frames look like many. `mirror` 1 turns
// half of the particles around, `pace` below 1 plays the beginning faster, `thickness` below 1 thins it out, `relief` is how
// much its lumps show, and `shade` how dark it is inside.
float2 Signed(float2 v) { return (v * 255 - 128) / 127; }

float4 Frame(Texture2D map, SamplerState map_sampler, float2 uv, float2 grid, float2 border, float2 across, float2 down, float number) {
    return map.SampleGrad(map_sampler, (clamp(uv, border, 1 - border) + float2(fmod(number, grid.x), floor(number / grid.x))) / grid, across, down);
}

void SmokeBook(inout Layer l, Texture2D book, SamplerState book_sampler, float4 book_sheet, Texture2D light, SamplerState light_sampler,
               float mirror, float pace, float thickness, float relief, float shade) {
    float2 grid = book_sheet.xy, uv = l.uv;
    float frames = book_sheet.z, side = mirror > 0.5 && frac(l.random * 7.31) < 0.5 ? -1 : 1;
    bool loops = book_sheet.w > 0;
    if (side < 0) uv.x = 1 - uv.x;
    float at = max(l.start_frame + (loops ? l.seconds * book_sheet.w : pow(saturate(l.age), pace) * (frames - 1)), 0), f = frac(at);
    float first = loops ? fmod(floor(at), frames) : min(floor(at), frames - 1);
    float second = loops ? fmod(first + 1, frames) : min(first + 1, frames - 1);
    // Half a texel away from the border, or the neighbour frame shows.
    float2 across = ddx(uv) / grid, down = ddy(uv) / grid, size;
    book.GetDimensions(size.x, size.y);
    float texel = exp2(ceil(log2(max(max(length(across * size), length(down * size)), 1))));
    float2 border = min(0.5 * texel * grid / size, 0.5);
    // The way is written as a share of 1/8 of a frame.
    float2 from = uv - Signed(Frame(book, book_sampler, uv, grid, border, across, down, first).ba) * (0.125 * f);
    float2 to = uv + Signed(Frame(book, book_sampler, uv, grid, border, across, down, second).ba) * (0.125 * (1 - f));
    float2 body = lerp(Frame(book, book_sampler, from, grid, border, across, down, first).rg, Frame(book, book_sampler, to, grid, border, across, down, second).rg, f);
    float3 lit = lerp(Frame(light, light_sampler, from, grid, border, across, down, first).rgb, Frame(light, light_sampler, to, grid, border, across, down, second).rgb, f);
    l.source.rg *= body;
    l.shape *= 1 - pow(max(1 - body.g, 1e-4), thickness);
    l.bump = Signed(lit.rg) * float2(side, 1) * relief;
    l.color *= lerp(1, lit.b, shade);
}
