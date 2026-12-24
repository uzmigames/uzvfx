// The review scene: a floor half dark (x < 0) and half light, with a line every metre, and a figure of 1.8 m.

struct Solid { float4 clip : SV_Position; float3 position : TEXCOORD0; float3 normal : TEXCOORD1; nointerpolation uint part : TEXCOORD2; };

static const float2 kQuad[6] = { float2(0, 0), float2(1, 0), float2(1, 1), float2(0, 0), float2(1, 1), float2(0, 1) };
static const uint kSides = 24, kRings = 11;
static const float2 kFigure[kRings + 1] = {  // radius and height
    float2(0, 0), float2(15, 0), float2(13, 45), float2(19, 92), float2(16, 110), float2(23, 138),
    float2(18, 149), float2(7, 153), float2(7, 157), float2(11, 166), float2(9, 176), float2(0, 181)
};

Solid SceneVS(uint v : SV_VertexID) {
    Frame frame = CurrentFrame();
    float2 q = kQuad[v % 6];
    uint quad = v / 6;
    Solid o;
    if (quad == 0) {
        o.position = float3((q - 0.5) * 20000, 0);
        o.normal = float3(0, 0, 1);
        o.part = 0;
    } else {
        uint side = (quad - 1) % kSides, ring = (quad - 1) / kSides;
        float angle = (side + q.x) / kSides * 6.28319;
        float2 at = lerp(kFigure[ring], kFigure[ring + 1], q.y), along = kFigure[ring + 1] - kFigure[ring];
        o.position = frame.figure + float3(cos(angle) * at.x, sin(angle) * at.x, at.y);
        o.normal = normalize(float3(cos(angle) * along.y, sin(angle) * along.y, -along.x));
        o.part = 1;
    }
    o.clip = Project(frame, o.position);
    return o;
}

float4 ScenePS(Solid i) : SV_Target {
    Frame frame = CurrentFrame();
    float albedo = 0.18;
    if (i.part == 0) {
        albedo = i.position.x < 0 ? 0.035 : 0.42;
        float2 metre = abs(frac(i.position.xy / 100 + 0.5) - 0.5) * 100;
        float2 width = max(fwidth(i.position.xy), 0.5);
        float2 on = saturate(1.5 - metre / width) * min(1, 1.5 / width);
        albedo *= 1 + (i.position.x < 0 ? 0.35 : -0.18) * max(on.x, on.y);
        // The figure stands on the floor instead of floating over it.
        albedo *= lerp(0.45, 1, smoothstep(8, 45, length(i.position.xy - frame.figure.xy)));
    }
    return float4(albedo * SceneLight(frame, i.position, normalize(i.normal), -1, true), 1);
}
