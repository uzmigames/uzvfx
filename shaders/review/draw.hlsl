// Last part of the shader of a material: where the particles are, and what the host does before and after the
// layers. The generated part before it gives kBlend, kLit, kSmoke, kTwoSided, kDecal, kVolume, kRibbon and `RunLayers`.

static const uint kSolid = 0, kMasked = 1, kAlpha = 2, kAdditive = 3, kCover = 4, kDistort = 5;

struct Varying {
    float4 clip : SV_Position;
    float2 uv : TEXCOORD0;
    float share : TEXCOORD1;
    float3 position : TEXCOORD2;
    float3 normal : TEXCOORD3;
    nointerpolation uint2 pair : TEXCOORD4;
    float along : TEXCOORD5;  // a ribbon: 0 at its youngest end, 1 at the oldest
    float3 own_position : TEXCOORD6;  // a mesh: as in the contract of the layers
    float3 own_normal : TEXCOORD7;
};

static const float2 kCorners[6] = { float2(0, 0), float2(1, 0), float2(1, 1), float2(0, 0), float2(1, 1), float2(0, 1) };

Particle ReadParticle(uint index) { StructuredBuffer<Particle> particles = ResourceDescriptorHeap[c.particles]; return particles[c.first_particle + index]; }

void Rotate(inout float3 right, inout float3 up, float degrees) {
    float s, k;
    sincos(radians(degrees), s, k);
    float3 r = right * k + up * s;
    up = up * k - right * s;
    right = r;
}

Varying SpriteVS(uint v : SV_VertexID, uint instance : SV_InstanceID) {
    Frame frame = CurrentFrame();
    Particle p = ReadParticle(instance);
    float4 shape = Binding(0);
    float2 q = kCorners[v], size = p.size;
    Varying o;
    float3 right = frame.right, up = frame.up;
    o.normal = -frame.forward;
    float speed = length(p.velocity);
    if (c.facing == 1 && speed > 0.001) {
        up = p.velocity / speed;
        right = normalize(cross(up, p.position - frame.eye));
        o.normal = normalize(cross(up, right));
        size.y += speed * shape.z;
    }
    if (c.facing == 2) {
        up = float3(1, 0, 0);
        right = float3(0, 1, 0);
        o.normal = float3(0, 0, 1);
    }
    Rotate(right, up, p.rotation);
    o.position = p.position + right * ((q.x - shape.x) * size.x) + up * ((q.y - shape.y) * size.y);
    o.clip = Project(frame, o.position);
    o.uv = float2(q.x, 1 - q.y);
    o.pair = instance;
    o.share = o.along = 0;
    o.own_position = o.own_normal = 0;
    return o;
}

struct Vertex { float3 position; float3 normal; float2 uv; };

Varying MeshVS(uint v : SV_VertexID, uint instance : SV_InstanceID) {
    StructuredBuffer<Vertex> vertices = ResourceDescriptorHeap[c.geometry];
    StructuredBuffer<uint> indices = ResourceDescriptorHeap[c.indices];
    Vertex vertex = vertices[indices[v]];
    Particle p = ReadParticle(instance);
    float3x3 axes = float3x3(p.axis_x, p.axis_y, p.axis_z);
    Varying o;
    o.position = p.position + mul(vertex.position * p.scale, axes);
    o.normal = mul(vertex.normal, axes);
    o.clip = Project(CurrentFrame(), o.position);
    o.uv = vertex.uv;
    o.pair = instance;
    o.share = o.along = 0;
    o.own_position = vertex.position;
    o.own_normal = vertex.normal;
    return o;
}

struct Segment {
    float3 from; float width_from;
    float3 to; float width_to;
    float3 tangent_from; float u_from;
    float3 tangent_to; float u_to;
    uint2 pair; float share_from; float share_to;
    float along_from; float along_to; float2 unused;
};

Varying RibbonVS(uint v : SV_VertexID, uint instance : SV_InstanceID) {
    StructuredBuffer<Segment> segments = ResourceDescriptorHeap[c.geometry];
    Segment s = segments[c.first_segment + instance];
    Frame frame = CurrentFrame();
    float2 q = kCorners[v];
    Varying o;
    float3 at = lerp(s.from, s.to, q.x), tangent = lerp(s.tangent_from, s.tangent_to, q.x);
    float3 side = cross(tangent, at - frame.eye);
    side = side / max(length(side), 1e-4);
    o.position = at + side * ((q.y - 0.5) * lerp(s.width_from, s.width_to, q.x));
    float3 normal = cross(tangent, side);
    o.normal = normal / max(length(normal), 1e-4);
    o.clip = Project(frame, o.position);
    o.uv = float2(lerp(s.u_from, s.u_to, q.x), q.y);
    o.pair = s.pair;
    o.share = lerp(s.share_from, s.share_to, q.x);
    o.along = lerp(s.along_from, s.along_to, q.x);
    o.own_position = o.own_normal = 0;
    return o;
}

// The part of the picture that the box of the decal or of the volume can cover: all of it when the box reaches behind the
// camera. The pixel shader keeps what lies in the box.
Varying DecalVS(uint v : SV_VertexID, uint instance : SV_InstanceID) {
    Frame frame = CurrentFrame();
    Particle p = ReadParticle(instance);
    float3 up = float3(1, 0, 0), right = float3(0, 1, 0);
    Rotate(right, up, p.rotation);
    float bottom = kDecal ? -Binding(0).w : 0, top = kDecal ? 1 : Binding(0).w;
    float2 low = 1, high = -1;
    for (uint corner = 0; corner < 8; ++corner) {
        float2 side = (float2(corner & 1, corner >> 1 & 1) - 0.5) * p.size;
        float3 to = p.position + right * side.x + up * side.y + float3(0, 0, corner & 4 ? top : bottom) - frame.eye;
        float ahead = dot(to, frame.forward);
        float2 seen = float2(dot(to, frame.right) / frame.tan_x, dot(to, frame.up) / frame.tan_y) / max(ahead, 1e-3);
        low = min(low, ahead < 1 ? -1 : seen);
        high = max(high, ahead < 1 ? 1 : seen);
    }
    float2 at = lerp(max(low, -1), min(high, 1), kCorners[v]);
    Varying o;
    o.clip = float4(at, 0.5, 1);
    o.position = frame.eye + frame.forward + frame.right * (at.x * frame.tan_x) + frame.up * (at.y * frame.tan_y);
    o.normal = float3(0, 0, 1);
    o.uv = 0;
    o.pair = instance;
    o.share = o.along = 0;
    o.own_position = o.own_normal = 0;
    return o;
}

// Of a volume, as in the contract of the layers.
struct Passage { float3 enter, leave, extent, across, along; };

// Moves the pixel of a volume to where the line of sight goes into its box. Discards what goes past it, and what the scene
// hides.
void PlaceInVolume(inout Varying i, Frame frame, inout Passage passage, out float view, float scene) {
    Particle p = ReadParticle(i.pair.x);
    float3 up = float3(1, 0, 0), right = float3(0, 1, 0), way = normalize(i.position - frame.eye), from = frame.eye - p.position;
    Rotate(right, up, p.rotation);
    passage.extent = float3(p.size, Binding(0).w);
    passage.across = right;
    passage.along = -up;
    float3 start = float3(dot(from, right), -dot(from, up), from.z) / passage.extent + float3(0.5, 0.5, 0);
    float3 stride = float3(dot(way, right), -dot(way, up), way.z) / passage.extent;
    stride = select(abs(stride) < 1e-9, 1e-9, stride);
    float3 a = -start / stride, b = (1 - start) / stride, first = min(a, b), last = max(a, b);
    float forward = dot(way, frame.forward), near = max(max(first.x, first.y), max(first.z, 0));
    float far = min(min(last.x, last.y), min(last.z, scene / forward));
    if (frame.flags & kMirrored) near = max(near, -frame.eye.z / way.z);
    if (far <= near) discard;
    passage.enter = start + stride * near;
    passage.leave = start + stride * far;
    i.position = frame.eye + way * near;
    i.uv = passage.enter.xy;
    view = near * forward;
}

// Discards what the scene hides. Moves a decal pixel to the surface it lies on.
void Place(inout Varying i, Frame frame, out Passage passage, out float view, out float scene) {
    bool writes = kBlend == kSolid || kBlend == kMasked;
    scene = writes ? 1e9 : SceneDepth(i.clip.xy);
    passage = (Passage)0;
    if (kVolume) {
        PlaceInVolume(i, frame, passage, view, scene);
        return;
    }
    view = dot(i.position - frame.eye, frame.forward);
    if (!kDecal) {
        // What covers a body has the depth of the body.
        if (view * 0.9995 >= scene || (frame.flags & kMirrored && i.position.z < 0)) discard;
        return;
    }
    Particle p = ReadParticle(i.pair.x);
    i.position = frame.eye + (i.position - frame.eye) * scene;
    float3 local = i.position - p.position, up = float3(1, 0, 0), right = float3(0, 1, 0);
    Rotate(right, up, p.rotation);
    i.uv = float2(dot(local, right) / p.size.x + 0.5, 0.5 - dot(local, up) / p.size.y);
    if (any(i.uv != saturate(i.uv)) || local.z > 1 || local.z < -Binding(0).w) discard;
    view = scene;
    scene = 1e9;
}

float4 MaterialPS(Varying i) : SV_Target {
    Frame frame = CurrentFrame();
    float view, scene;
    Passage passage;
    Place(i, frame, passage, view, scene);
    Particle a = ReadParticle(i.pair.x), b = ReadParticle(i.pair.y);
    float strength = lerp(a.opacity, b.opacity, i.share);
    float3 tint = lerp(a.color, b.color, i.share);

    Layer l;
    l.uv = l.uv0 = i.uv;
    if (kRibbon) l.uv0.x = i.along;
    l.source = 1;
    l.shape = l.fade = l.cover = 1;
    l.color = 1;
    l.glow = 0;
    l.bump = l.uv0 * 2 - 1;
    l.gloss = 0;
    l.offset = 0;
    l.age = lerp(a.age, b.age, i.share);
    l.seconds = lerp(a.seconds, b.seconds, i.share);
    l.random = a.random;
    l.start_frame = a.start_frame;
    l.view_depth = view;
    l.scene_depth = scene;
    l.position = i.position - frame.eye;
    l.view = -normalize(l.position);
    l.normal = normalize(i.normal);
    l.own_position = i.own_position;
    l.own_normal = i.own_normal;
    l.enter = passage.enter;
    l.leave = passage.leave;
    l.extent = passage.extent;
    l.across = passage.across;
    l.along = passage.along;
    if (kTwoSided && dot(l.normal, l.view) < 0) l.normal = -l.normal;
    RunLayers(l, i.pair, i.share);

    float opacity = saturate(l.shape * l.fade * strength);
    float3 color = max(l.color * tint, 0), own = max(l.glow, 0);
    float hides = kBlend == kCover ? opacity * saturate(l.cover) : opacity;
    // Along a ribbon it does not turn.
    if (kSmoke) l.normal = RoundNormal(l.position, l.uv0, l.bump * float2(!kRibbon, 1));
    if (kLit) {
        const bool solid = kBlend == kSolid || kBlend == kMasked;
        color *= SceneLight(frame, i.position, l.normal, kSmoke ? hides : -1, solid);
        if (!kSmoke && l.gloss > 0) color += SceneShine(frame, i.position, l.normal, 1 - saturate(l.gloss), solid);
    }
    if (kBlend == kCover) return float4(color * opacity + own * saturate(l.fade * strength), hides);
    color += own;
    if (kBlend == kSolid) return float4(color, 1);
    if (kBlend == kMasked) {
        if (opacity < 0.3333) discard;
        return float4(color, 1);
    }
    if (kBlend == kDistort) return float4(l.offset * float2(1, -1) / (2 * view * float2(frame.tan_x, frame.tan_y)) * saturate(strength), 0, 0);
    return float4(color, opacity);
}

// One for every time a pixel is painted.
float4 CountPS(Varying i) : SV_Target {
    float view, scene;
    Passage passage;
    Place(i, CurrentFrame(), passage, view, scene);
    return float4(1, 0, 0, 0);
}
