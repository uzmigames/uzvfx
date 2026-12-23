// Plays a sheet of frames and blends each one into the next. A sheet that loops keeps its own speed; one that
// does not is spread over the life of the particle.
void Flipbook(inout Layer l, Texture2D map, SamplerState map_sampler, float4 map_channel, float4 map_sheet) {
    float2 grid = map_sheet.xy;
    float frames = map_sheet.z;
    bool loops = map_sheet.w > 0;
    float at = max(l.start_frame + (loops ? l.seconds * map_sheet.w : l.age * (frames - 1)), 0);
    float first = loops ? fmod(floor(at), frames) : min(floor(at), frames - 1);
    float second = loops ? fmod(first + 1, frames) : min(first + 1, frames - 1);
    float2 across = ddx(l.uv) / grid, down = ddy(l.uv) / grid;
    // Half a texel away from the border, or the neighbour frame shows. Far away, the texel is that of a smaller mip.
    float2 size;
    map.GetDimensions(size.x, size.y);
    float texel = exp2(ceil(log2(max(max(length(across * size), length(down * size)), 1))));
    float2 border = min(0.5 * texel * grid / size, 0.5), inside = clamp(l.uv, border, 1 - border);
    float a = dot(map.SampleGrad(map_sampler, (inside + float2(fmod(first, grid.x), floor(first / grid.x))) / grid, across, down), map_channel);
    float b = dot(map.SampleGrad(map_sampler, (inside + float2(fmod(second, grid.x), floor(second / grid.x))) / grid, across, down), map_channel);
    l.source *= lerp(a, b, frac(at));
}
