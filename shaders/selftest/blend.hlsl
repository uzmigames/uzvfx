// One flat colour over the whole target, to check the arithmetic of the blend modes.
struct Constants { float4 color; };
ConstantBuffer<Constants> c : register(b0);

float4 FullVS(uint v : SV_VertexID) : SV_Position {
    return float4(float2((v << 1) & 2, v & 2) * float2(2, -2) + float2(-1, 1), 0.5, 1);
}
float4 FlatPS() : SV_Target { return c.color; }
