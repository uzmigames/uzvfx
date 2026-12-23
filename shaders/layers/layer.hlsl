// The contract between a material layer and whoever draws it: our renderer and the Unreal materials.
//
// A layer is `void Name(inout Layer l, <its inputs>)`, with the inputs in the order of manifest.json:
//   float, float2, float3, float4    one argument
//   texture                          Texture2D name, SamplerState name_sampler
//   channel                          Texture2D name, SamplerState name_sampler, float4 name_channel
//                                    (1 in the channel to read, 0 in the others)
//   flipbook                         as channel, and then float4 name_sheet: columns, rows, frames, and frames
//                                    per second; 0 in the last for a sheet that plays once over the life
// It reaches for nothing else: no resource, no constant and no function from outside its own file.
struct Layer {
    // Changed by the layers, stage by stage.
    float2 uv;      // coordinates; begins as uv0, or, on a ribbon with tile_length, with one unit per repeat
    float4 source;  // source; begins as 1
    float shape;    // shape: 0 outside, 1 inside; begins as 1
    float3 color;   // color: linear light; begins as 1
    float fade;     // fade: 0 to 1; begins as 1
    float cover;    // output, blend mode `cover`: how much of the opacity hides what is behind; begins as 1
    float2 offset;  // output, blend mode `distort`: movement of the picture behind, in centimetres; begins as 0

    // Given by the host; not to be changed.
    float2 uv0;         // of the sprite, mesh or ribbon, 0 to 1
    float age;          // of the particle, 0 to 1
    float seconds;      // since the particle was born
    float random;       // 0 to 1, fixed for each particle
    float start_frame;  // of the particle, for a flipbook
    float view_depth;   // of this pixel, in centimetres
    float scene_depth;  // of the solid scene behind it, in centimetres
    float3 normal;      // of the surface, in the world
    float3 view;        // from the surface to the camera
};
// The host multiplies by the colour and opacity of the particle after the last layer:
//   opacity = shape * fade * particle opacity
//   cover:  light = color * particle colour * opacity, hidden behind = opacity * cover
