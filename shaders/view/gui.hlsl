// The controls of the window: the triangles of Dear ImGui (src/view/gui.cpp).
struct Constants {
    uint vertices, indices, picture, first_index;
    float2 origin, scale;
    uint first_vertex;
};
ConstantBuffer<Constants> c : register(b0);
SamplerState clamped : register(s2);

struct Vertex { float2 position; float2 uv; uint color; };
struct Varying { float4 clip : SV_Position; float2 uv : TEXCOORD0; float4 color : COLOR0; };

Varying GuiVS(uint v : SV_VertexID) {
    StructuredBuffer<Vertex> vertices = ResourceDescriptorHeap[c.vertices];
    StructuredBuffer<uint> indices = ResourceDescriptorHeap[c.indices];
    Vertex vertex = vertices[c.first_vertex + indices[c.first_index + v]];
    Varying o;
    o.clip = float4((vertex.position - c.origin) * c.scale + float2(-1, 1), 0, 1);
    o.uv = vertex.uv;
    o.color = float4(vertex.color & 255, vertex.color >> 8 & 255, vertex.color >> 16 & 255, vertex.color >> 24) / 255;
    return o;
}

float4 GuiPS(Varying i) : SV_Target {
    Texture2D picture = ResourceDescriptorHeap[c.picture];
    return i.color * picture.Sample(clamped, i.uv);
}
