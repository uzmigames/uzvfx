// Smoke and fire on a grid, and the pictures of them (src/generate/simulate.cpp). The picture is 1 wide and 1 high, with
// x across, z up from its lower edge, and y away from whoever looks. Velocities are in pictures a second.
//
// Velocity lies on the faces of the cells: x, y and z of an entry are those at its left, near and lower face. The other
// quantities lie in the middle: smoke, heat, fuel.

struct Settings {
    uint3 size; uint sources;
    float cell, step, time, floor_height;
    float lift, weight, swirl, drag;
    float turbulence, turbulence_size, turbulence_speed, wind;
    float cooling, fade, burn, burn_heat;
    float burn_smoke, expansion, ignition, thickness;
    float glow, softness, reach, gather;
    uint picture, rays, seed, top;     // `top`: seen from above, with y up in the picture
    uint points; float stretch, spray, grain;
};
struct Source {
    float3 at; float radius;
    float3 push; float outward;
    float smoke, heat, fuel, uneven;
    float from, to, cells, flat_;
    float ring, spin; uint first_drop, points;
};
struct Constants { uint settings, sources, a, b, c, d, out_a, out_b, first, second; float sign; };
ConstantBuffer<Constants> c : register(b0);

Settings Set() { StructuredBuffer<Settings> all = ResourceDescriptorHeap[c.settings]; return all[0]; }
uint At(Settings s, uint3 p) { return p.x + s.size.x * (p.y + s.size.y * p.z); }
bool Inside(Settings s, int3 p) { return all(p >= 0) && all(p < (int3)s.size); }

// Of what lies in the middle of the cells. Nothing comes in from outside.
float4 Middle(StructuredBuffer<float4> field, Settings s, float3 p, out float4 least, out float4 most) {
    p -= 0.5;
    int3 low = (int3)floor(p);
    float3 f = p - low;
    float4 sum = 0;
    least = 1e30;
    most = -1e30;
    for (uint i = 0; i < 8; ++i) {
        int3 o = int3(i & 1, i >> 1 & 1, i >> 2), at = low + o;
        float4 v = Inside(s, at) ? field[At(s, at)] : 0;
        float3 w = select(o != 0, f, 1 - f);
        sum += v * (w.x * w.y * w.z);
        least = min(least, v);
        most = max(most, v);
    }
    return sum;
}

// Of one part of the velocity. Outside it goes on as it is at the border.
float Face(StructuredBuffer<float4> field, Settings s, float3 p, uint axis, out float least, out float most) {
    p -= 0.5;
    p[axis] += 0.5;
    int3 low = (int3)floor(p);
    float3 f = p - low;
    float sum = 0;
    least = 1e30;
    most = -1e30;
    for (uint i = 0; i < 8; ++i) {
        int3 o = int3(i & 1, i >> 1 & 1, i >> 2);
        float v = field[At(s, clamp(low + o, 0, (int3)s.size - 1))][axis];
        float3 w = select(o != 0, f, 1 - f);
        sum += v * (w.x * w.y * w.z);
        least = min(least, v);
        most = max(most, v);
    }
    return sum;
}

float3 Velocity(StructuredBuffer<float4> field, Settings s, float3 p) {
    float a, b;
    return float3(Face(field, s, p, 0, a, b), Face(field, s, p, 1, a, b), Face(field, s, p, 2, a, b));
}

// Where what is at `p` was, in cells.
float3 Before(StructuredBuffer<float4> flow, Settings s, float3 p, float step) {
    float k = step / s.cell;
    float3 half_way = p - Velocity(flow, s, p) * (0.5 * k);
    return p - Velocity(flow, s, half_way) * k;
}

uint3 Hash(uint3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return v;
}
float3 Dice(int3 p, uint seed) { return (Hash(uint3(p) + seed * uint3(73, 179, 283)) >> 8) / 8388608.0 - 1; }

float3 Noise(float3 p, uint seed) {
    int3 low = (int3)floor(p);
    float3 f = p - low, k = f * f * f * (f * (f * 6 - 15) + 10), sum = 0;
    for (uint i = 0; i < 8; ++i) {
        int3 o = int3(i & 1, i >> 1 & 1, i >> 2);
        float3 w = select(o != 0, k, 1 - k);
        sum += Dice(low + o, seed) * (w.x * w.y * w.z);
    }
    return sum;
}
float3 Rough(float3 p, uint seed) { return Noise(p, seed) + Noise(p * 2.03 + 17, seed + 1) * 0.55 + Noise(p * 4.09 + 31, seed + 2) * 0.3; }

// Moves the middle quantities: a the old ones, b the velocity.
[numthreads(8, 8, 4)] void MoveCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> from = ResourceDescriptorHeap[c.a], flow = ResourceDescriptorHeap[c.b];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    float4 least, most;
    to[At(s, id)] = Middle(from, s, Before(flow, s, id + 0.5, s.step * c.sign), least, most);
}

// The error of a move, seen by going there and back, is taken away (MacCormack; Selle and others, 2008). a the old ones,
// b the velocity, c once moved, d moved and moved back.
[numthreads(8, 8, 4)] void SharpenCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> from = ResourceDescriptorHeap[c.a], flow = ResourceDescriptorHeap[c.b], moved = ResourceDescriptorHeap[c.c], back = ResourceDescriptorHeap[c.d];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    float4 least, most;
    Middle(from, s, Before(flow, s, id + 0.5, s.step), least, most);
    uint at = At(s, id);
    to[at] = clamp(moved[at] + (from[at] - back[at]) * 0.5, least, most);
}

float3 FaceAt(uint3 id, uint axis) { float3 p = id + 0.5; p[axis] -= 0.5; return p; }

[numthreads(8, 8, 4)] void MoveFlowCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> from = ResourceDescriptorHeap[c.a], flow = ResourceDescriptorHeap[c.b];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    float4 v = 0;
    float least, most;
    for (uint axis = 0; axis < 3; ++axis) v[axis] = Face(from, s, Before(flow, s, FaceAt(id, axis), s.step * c.sign), axis, least, most);
    to[At(s, id)] = v;
}

[numthreads(8, 8, 4)] void SharpenFlowCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> from = ResourceDescriptorHeap[c.a], flow = ResourceDescriptorHeap[c.b], moved = ResourceDescriptorHeap[c.c], back = ResourceDescriptorHeap[c.d];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    uint at = At(s, id);
    float4 v = 0;
    for (uint axis = 0; axis < 3; ++axis) {
        float least, most;
        Face(from, s, Before(flow, s, FaceAt(id, axis), s.step), axis, least, most);
        v[axis] = clamp(moved[at][axis] + (from[at][axis] - back[at][axis]) * 0.5, least, most);
    }
    to[at] = v;
}

// The first layer above the floor; -1 without one.
int Ground(Settings s) { return s.floor_height < 0 ? -1 : (int)round(s.floor_height / s.cell); }

float3 Place(Settings s, float3 cell) { return float3((cell.x - s.size.x * 0.5) * s.cell, (cell.y - s.size.y * 0.5) * s.cell, cell.z * s.cell); }

// How much of a source is at a place, and the way out of it.
float Part(Settings s, Source source, float3 at, out float3 away) {
    float3 d = at - source.at;
    if (source.ring > 0) {
        float2 middle = normalize(d.xy + 1e-6) * source.ring;
        d.xy -= middle;
        away = normalize(float3(middle, 0) + 1e-6);
    } else {
        away = d / max(length(d), 1e-5);
    }
    d.z /= max(source.flat_, 0.01);
    float r = length(d) / source.radius;
    // Lumps, which move on so that a lasting source does not repeat itself.
    float lump = Rough(at * source.cells + float3(0, 0, -s.time * 3), s.seed + 40).x;
    r += lump * source.uneven;
    return saturate((1 - r) * 3);
}

// Fire, sources, cooling: a middle quantities; writes them, and how much the gas swells to b.
[numthreads(8, 8, 4)] void BurnCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> from = ResourceDescriptorHeap[c.a];
    StructuredBuffer<Source> sources = ResourceDescriptorHeap[c.sources];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    RWStructuredBuffer<float> swell = ResourceDescriptorHeap[c.out_b];
    uint index = At(s, id);
    float4 v = max(from[index], 0);
    float3 at = Place(s, id + 0.5), away;
    float swells = 0;
    for (uint i = 0; i < s.sources; ++i) {
        Source source = sources[i];
        if (s.time < source.from || s.time >= source.to) continue;
        float part = Part(s, source, at, away);
        // Towards the full amount, whatever the size of the step.
        float share = part * (1 - exp(-s.step * 60));
        v.xyz = lerp(v.xyz, max(v.xyz, float3(source.smoke, source.heat, source.fuel)), share);
        swells += part * source.outward;
    }
    float burns = v.y > s.ignition || v.z <= 0 ? min(v.z, s.burn * s.step) : 0;
    v.z -= burns;
    v.y += burns * s.burn_heat;
    v.x += burns * s.burn_smoke;
    swells += burns / max(s.step, 1e-6) * s.expansion;
    // Hot gas cools fast, warm gas slowly. Divided, not taken away: then no step takes more than there is.
    v.y /= 1 + s.cooling * s.step * (0.15 + v.y * v.y);
    v.x *= exp(-s.fade * s.step);
    // Nothing piles up where the picture ends.
    float3 edge = min(float3(id.xy + 0.5, s.floor_height < 0 ? id.z + 0.5 : s.size.z), float3(s.size.xy - id.xy - 0.5, s.size.z - id.z - 0.5)) / (float)s.size.x;
    float above = (s.size.z - id.z - 0.5) / s.size.z;  // it fades out slowly above, where it leaves the picture
    float keep = smoothstep(0, 0.045, min(edge.x, min(edge.y, edge.z))) * (s.top ? 1 : smoothstep(-0.04, 0.16, above));
    v *= lerp(1, keep, saturate(s.step * 60));
    if ((int)id.z < Ground(s)) v = 0;
    to[index] = v;
    swell[index] = swells;
}

// The turning of the flow in the middle of each cell: a the velocity.
[numthreads(8, 8, 4)] void CurlCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> flow = ResourceDescriptorHeap[c.a];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    int3 top = (int3)s.size - 1;
#define V(x, y, z) flow[At(s, clamp((int3)id + int3(x, y, z), 0, top))].xyz
    float3 dx = V(1, 0, 0) - V(-1, 0, 0), dy = V(0, 1, 0) - V(0, -1, 0), dz = V(0, 0, 1) - V(0, 0, -1);
    float3 curl = float3(dy.z - dz.y, dz.x - dx.z, dx.y - dy.x) * (0.5 / s.cell);
    to[At(s, id)] = float4(curl, length(curl));
}

float3 Force(StructuredBuffer<float4> field, StructuredBuffer<float4> curl, Settings s, int3 id) {
    int3 top = (int3)s.size - 1;
    id = clamp(id, 0, top);
    uint index = At(s, id);
    float4 v = field[index];
    float3 force = float3(0, 0, v.y * s.lift - v.x * s.weight);
#define T(x, y, z) curl[At(s, clamp(id + int3(x, y, z), 0, top))].w
    float3 to = float3(T(1, 0, 0) - T(-1, 0, 0), T(0, 1, 0) - T(0, -1, 0), T(0, 0, 1) - T(0, 0, -1));
    float size = length(to);
    // Gives back the small eddies that the grid loses (Fedkiw and others, 2001).
    if (size > 1e-4) force += cross(to / size, curl[index].xyz) * (s.swirl * s.cell * 30);
    float there = saturate((v.x + v.y) * 4);
    float3 at = Place(s, id + 0.5) / s.turbulence_size;
    return force + Rough(at + float3(0, 0, -s.time * s.turbulence_speed), s.seed) * (s.turbulence * there);
}

// a velocity, b middle quantities, c turning.
[numthreads(8, 8, 4)] void PushCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> flow = ResourceDescriptorHeap[c.a], field = ResourceDescriptorHeap[c.b], curl = ResourceDescriptorHeap[c.c];
    StructuredBuffer<Source> sources = ResourceDescriptorHeap[c.sources];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    float3 v = flow[At(s, id)].xyz, here = Force(field, curl, s, id);
    v.x += 0.5 * (here.x + Force(field, curl, s, (int3)id - int3(1, 0, 0)).x) * s.step;
    v.y += 0.5 * (here.y + Force(field, curl, s, (int3)id - int3(0, 1, 0)).y) * s.step;
    v.z += 0.5 * (here.z + Force(field, curl, s, (int3)id - int3(0, 0, 1)).z) * s.step;
    v.x += (s.wind - v.x) * (1 - exp(-s.step * abs(s.wind)));
    v *= exp(-s.drag * s.step);
    for (uint i = 0; i < s.sources; ++i) {
        Source source = sources[i];
        if (s.time < source.from || s.time >= source.to) continue;
        float3 away, at = Place(s, id + 0.5);
        float part = Part(s, source, at, away) * (1 - exp(-s.step * 60));
        float3 push = source.push + cross(float3(0, 0, 1), at - source.at) * source.spin;
        // Rough as its edge is: a smooth stream would blow up smooth bubbles.
        push += Rough(at * source.cells + 7, s.seed + 60) * (length(push) * source.uneven);
        v = lerp(v, push, part * (any(push != 0) ? 1 : 0));
    }
    to[At(s, id)] = float4(v, 0);
}

// How much more flows out of a cell than it may: a velocity, b what swells.
[numthreads(8, 8, 4)] void ExcessCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> flow = ResourceDescriptorHeap[c.a];
    StructuredBuffer<float> swell = ResourceDescriptorHeap[c.b];
    RWStructuredBuffer<float> to = ResourceDescriptorHeap[c.out_a];
    uint index = At(s, id);
    float3 v = flow[index].xyz, n;
    n.x = id.x + 1 < s.size.x ? flow[At(s, id + uint3(1, 0, 0))].x : v.x;
    n.y = id.y + 1 < s.size.y ? flow[At(s, id + uint3(0, 1, 0))].y : v.y;
    n.z = id.z + 1 < s.size.z ? flow[At(s, id + uint3(0, 0, 1))].z : v.z;
    int ground = Ground(s);
    if ((int)id.z <= ground) v.z = 0;
    if ((int)id.z < ground) n.z = 0;
    to[index] = (dot(n - v, 1) / s.cell - swell[index]) * s.cell * s.cell;
}

// One half of the cells, those of the colour `first`, as on a chess board: a excess; out_a the pressure.
[numthreads(8, 8, 4)] void PressureCS(uint3 group : SV_DispatchThreadID) {
    Settings s = Set();
    uint3 id = group;
    id.x = id.x * 2 + ((id.y + id.z + c.first) & 1);
    if (any(id >= s.size)) return;
    StructuredBuffer<float> excess = ResourceDescriptorHeap[c.a];
    RWStructuredBuffer<float> pressure = ResourceDescriptorHeap[c.out_a];
    uint index = At(s, id);
    int ground = Ground(s);
    float here = pressure[index], sum = 0, count = 6;
    // Outside of the picture the pressure is 0, so gas goes in and out. The floor is a wall.
    sum += id.x > 0 ? pressure[index - 1] : 0;
    sum += id.x + 1 < s.size.x ? pressure[index + 1] : 0;
    sum += id.y > 0 ? pressure[index - s.size.x] : 0;
    sum += id.y + 1 < s.size.y ? pressure[index + s.size.x] : 0;
    sum += id.z + 1 < s.size.z ? pressure[index + s.size.x * s.size.y] : 0;
    if ((int)id.z == ground) count -= 1;
    else sum += id.z > 0 ? pressure[index - s.size.x * s.size.y] : 0;
    pressure[index] = lerp(here, (sum - excess[index]) / count, 1.72);
}

// a velocity, b pressure.
[numthreads(8, 8, 4)] void ProjectCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    StructuredBuffer<float4> flow = ResourceDescriptorHeap[c.a];
    StructuredBuffer<float> pressure = ResourceDescriptorHeap[c.b];
    RWStructuredBuffer<float4> to = ResourceDescriptorHeap[c.out_a];
    uint index = At(s, id);
    float here = pressure[index];
    float3 v = flow[index].xyz;
    v.x -= (here - (id.x > 0 ? pressure[index - 1] : 0)) / s.cell;
    v.y -= (here - (id.y > 0 ? pressure[index - s.size.x] : 0)) / s.cell;
    v.z -= (here - (id.z > 0 ? pressure[index - s.size.x * s.size.y] : 0)) / s.cell;
    int ground = Ground(s);
    if ((int)id.z <= ground) v.z = 0;
    // The floor holds the gas that touches it back, which is what makes a wave roll.
    if ((int)id.z == ground) v.xy *= exp(-s.step * 20);
    if ((int)id.z < ground) v = 0;
    to[index] = float4(v, 0);
}

// The way of a drop is known without any steps: it is thrown, falls by `lift`, and air holds the small ones back. All of a
// source leave together or one after the other; neighbours fly alike, so a jet tears into strands and these into drops.
// A drop is a short streak of points along its way. out_a: what they hide, and their movement, both 65536 times as large,
// so that they can be added up.
static const uint kPoints = 48;  // of a drop, as in simulate.cpp
[numthreads(64, 1, 1)] void ThrowCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (id.x >= s.points) return;
    StructuredBuffer<Source> sources = ResourceDescriptorHeap[c.sources];
    RWStructuredBuffer<int4> to = ResourceDescriptorHeap[c.out_a];
    uint k = 0;
    while (k + 1 < s.sources && id.x >= sources[k].first_drop + sources[k].points) ++k;
    Source from = sources[k];
    uint seed = s.seed + k * 101, drop = (id.x - from.first_drop) / kPoints;
    float3 a = (Dice(int3(drop, 1, k), s.seed) + 1) / 2, b = (Dice(int3(drop, 2, k), s.seed) + 1) / 2, e = Dice(int3(drop, 3, k), s.seed);

    float height = 2 * a.x - 1, turn = 6.2831853 * a.y;
    float3 way = float3(sqrt(1 - height * height) * float2(cos(turn), sin(turn)), height), off = way * pow(a.z, 1 / 3.0), push = from.push;
    float around = 6.2831853 * b.x;
    float3 middle = 0;
    if (from.ring > 0) {
        // On a ring x of the push is outwards, and y around.
        float3 out_ = float3(cos(around), sin(around), 0), along = float3(-out_.y, out_.x, 0);
        middle = out_ * from.ring;
        off = out_ * off.x + along * off.y + float3(0, 0, off.z);
        push = out_ * push.x + along * push.y + float3(0, 0, push.z);
    }
    off.z *= from.flat_;
    float3 place = middle + off * from.radius, lump = (place + float3(0, 0, length(from.push) * (from.to - from.from) * b.y)) * from.cells + float3(0, 0, k * 7.7);
    // What leaves later is thrown a little differently, so a stream has lumps along its way.
    float3 wide = Rough(lump, seed), fine = Rough(lump * 3.1 + float3(0, 0, b.y * 4), seed + 9);
    float3 thrown = (push + from.outward * off * from.radius) * exp(from.uneven * wide.x);  // a few much farther than the rest
    thrown *= 1 - s.stretch * b.y;
    thrown += length(thrown) * (from.uneven * (0.12 * wide.zyx + 0.1 * fine) + s.spray * e * e * e);

    // Some are a hundred times as heavy as others: these fly on, and the mist stays behind.
    float small = b.z * b.z * b.z, held = s.drag * (0.25 + 5 * small) + 1e-3, flown = s.time - from.from - (from.to - from.from) * b.y;
    if (flown < 0) return;
    float left = exp(-held * flown);
    float3 own = Dice(int3(id.x, 4, k), s.seed), fall = float3(0, 0, s.lift / held), v = (thrown - fall) * left + fall, p = from.at + place + (thrown - fall) * (1 - left) / held + fall * flown;
    float thick = s.grain * (1.6 - 1.35 * b.z);
    p += own * abs(own) * thick + v / max(length(v), 1e-3) * own.y * own.z * thick * 6;
    if (p.z < s.floor_height) return;
    p = float3(p.x + 0.5, p.y + 0.5 * s.size.y * s.cell, p.z) / s.cell - 0.5;
    int3 low = (int3)floor(p);
    float3 f = p - low;
    float much = from.smoke * saturate(1 + 4 * from.uneven * wide.z) * exp(-s.fade * flown) * (1 - 0.7 * small) * 65536;
    for (uint i = 0; i < 8; ++i) {
        int3 o = int3(i & 1, i >> 1 & 1, i >> 2), at = low + o;
        if (!Inside(s, at)) continue;
        float3 w = select(o != 0, f, 1 - f);
        int4 gives = (int4)round(float4(v, 1) * (w.x * w.y * w.z * much));
        uint index = At(s, at);
        InterlockedAdd(to[index].x, gives.x);
        InterlockedAdd(to[index].y, gives.y);
        InterlockedAdd(to[index].z, gives.z);
        InterlockedAdd(to[index].w, gives.w);
    }
}

// Makes of the sums in out_a the smoke in out_b and the velocity in the buffer `first`, and empties them.
[numthreads(8, 8, 4)] void GatherCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id >= s.size)) return;
    RWStructuredBuffer<int4> sums = ResourceDescriptorHeap[c.out_a];
    RWStructuredBuffer<float4> middle = ResourceDescriptorHeap[c.out_b], flow = ResourceDescriptorHeap[c.first];
    uint index = At(s, id);
    int4 sum = sums[index];
    sums[index] = 0;
    middle[index] = float4(sum.w / 65536.0, 0, 0, 0);
    flow[index] = sum.w > 0 ? float4((float3)sum.xyz / sum.w, 0) : 0;
}

// Light that goes through the smoke from four sides of the picture: each run starts one layer further. a middle
// quantities; out_a holds what arrives in each cell from the right, the left, above and below in the picture. `first` is
// the layer and `second` the side.
[numthreads(8, 8, 1)] void ShadeCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    uint along = c.second < 2 ? 0 : s.top ? 1 : 2, u = (along + 1) % 3, v = (along + 2) % 3;
    bool from_high = c.second == 0 || c.second == 2;
    if (id.x >= s.size[u] || id.y >= s.size[v]) return;
    StructuredBuffer<float4> field = ResourceDescriptorHeap[c.a];
    RWStructuredBuffer<float4> light = ResourceDescriptorHeap[c.out_a];
    int3 at, way = 0, side = 0, other = 0;
    at[along] = from_high ? s.size[along] - 1 - c.first : c.first;
    at[u] = id.x;
    at[v] = id.y;
    way[along] = from_high ? 1 : -1;
    side[u] = 1;
    other[v] = 1;
    float sum = 0;
    for (int y = -1; y <= 1; ++y) {
        for (int x = -1; x <= 1; ++x) {
            // It spreads a little on its way, as it does in smoke.
            float w = x == 0 && y == 0 ? 1 - s.softness : s.softness / 8;
            int3 from = at + way + side * x + other * y;
            sum += w * (Inside(s, from) ? light[At(s, from)][c.second] * exp(-max(field[At(s, from)].x, 0) * s.thickness * s.cell * s.gather) : 1);
        }
    }
    light[At(s, at)][c.second] = sum;
}

// Heat and cover, the movement in the picture in pictures a second, and the light that arrives from its four sides.
struct Pixel { float heat, covers; float2 motion; float4 sides; };

// One picture: a middle quantities, b velocity, c light. `first` is its number in out_a.
[numthreads(8, 8, 1)] void DrawCS(uint3 id : SV_DispatchThreadID) {
    Settings s = Set();
    if (any(id.xy >= s.picture)) return;
    StructuredBuffer<float4> field = ResourceDescriptorHeap[c.a], flow = ResourceDescriptorHeap[c.b], light = ResourceDescriptorHeap[c.c];
    RWStructuredBuffer<Pixel> to = ResourceDescriptorHeap[c.out_a];
    uint up = s.top ? 1 : 2, deep = s.top ? 2 : 1;
    const uint steps = s.size[deep] * 2;
    const float stretch = s.cell * 0.5;
    float through_all = 0, heat_all = 0, weight_all = 0, sides_all = 0;
    float2 motion = 0;
    float4 sides = 0, least, most;
    for (uint ray = 0; ray < s.rays * s.rays; ++ray) {
        float2 uv = (id.xy + (float2(ray % s.rays, ray / s.rays) + 0.5) / s.rays) / s.picture;
        float3 p;
        p.x = uv.x * s.size.x;
        p[up] = (1 - uv.y) * s.size[up];
        float through = 1, heat = 0;
        for (uint i = 0; i < steps && through > 0.002; ++i) {
            float far = (i + 0.5) * 0.5;
            p[deep] = s.top ? s.size.z - far : far;
            float4 v = Middle(field, s, p, least, most);
            float gives = v.y * v.y * s.glow * stretch, hides = 1 - exp(-max(v.x, 0) * s.thickness * stretch);
            if (hides < 1e-5 && gives < 1e-5) continue;
            float seen = through * hides, weight = seen + through * gives, a, b;
            heat += through * gives;
            motion += weight * float2(Face(flow, s, p, 0, a, b), -Face(flow, s, p, up, a, b));
            weight_all += weight;
            sides += seen * Middle(light, s, p, least, most);
            sides_all += seen;
            through *= 1 - hides;
        }
        through_all += through;
        heat_all += 1 - exp(-heat);
    }
    float count = s.rays * s.rays;
    Pixel pixel;
    pixel.heat = heat_all / count;
    pixel.covers = 1 - through_all / count;
    pixel.motion = motion / max(weight_all, 1e-6);
    pixel.sides = sides_all > 1e-5 ? sides / sides_all : 1;
    to[(c.first * s.picture + id.y) * s.picture + id.x] = pixel;
}
