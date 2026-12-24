#include "generate/generate.h"

#include "core/json_access.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace uzvfx::generate {

using namespace json;

namespace {

constexpr int64_t kLargestFrame = 1024;  ///< Pixels: of a simulation, which has 256 cells at the most.
constexpr char kSchema[] = {
#embed "../../schemas/texture.schema.json"
};

using Field = std::vector<float>;

uint32_t Hash(uint32_t x, uint32_t y, uint32_t seed) {
    uint32_t h = x * 0x9e3779b1u ^ y * 0x85ebca77u ^ seed * 0xc2b2ae3du;
    h = (h ^ h >> 15) * 0x2c1b3c6du;
    h = (h ^ h >> 12) * 0x297a2d39u;
    return h ^ h >> 15;
}

// The maths library of the system may round differently from one processor to another. Sums, products, divisions
// and square roots do not, so nothing else is used here.

float Distance(float x, float y) { return std::sqrt(x * x + y * y); }

/// x to the power of 5/12, for a number from 0 to 1.
float FiveTwelfths(float x) {
    const float cube = x * std::sqrt(std::sqrt(x));
    float root = 1;
    for (int i = 0; i < 32; ++i) root = (2 * root + cube / (root * root)) / 3;
    return root;
}

float Smooth(float t) { return t * t * t * (t * (t * 6 - 15) + 10); }
float Step(float from, float to, float x) {
    const float t = std::clamp((x - from) / std::max(to - from, 1e-6f), 0.0f, 1.0f);
    return t * t * (3 - 2 * t);
}

/// Gradient noise that repeats after `cellsX` by `cellsY`: about -1 to 1.
float Gradient(float x, float y, uint32_t cellsX, uint32_t cellsY, uint32_t seed) {
    const float left = std::floor(x), top = std::floor(y), fx = x - left, fy = y - top;
    const auto wrap = [](float at, uint32_t cells) {
        const auto whole = static_cast<int64_t>(at) % cells;
        return static_cast<uint32_t>(whole < 0 ? whole + cells : whole);
    };
    const uint32_t x0 = wrap(left, cellsX), x1 = (x0 + 1) % cellsX, y0 = wrap(top, cellsY), y1 = (y0 + 1) % cellsY;
    const auto corner = [&](uint32_t cx, uint32_t cy, float dx, float dy) {
        // One of 16 directions around the circle: enough that no grid shows.
        constexpr float kAcross[] = {1, 0.92387953f, 0.70710678f, 0.38268343f}, kDown[] = {0, 0.38268343f, 0.70710678f, 0.92387953f};
        const uint32_t hash = Hash(cx, cy, seed), step = hash >> 30, quarter = hash >> 28 & 3;
        const float ahead = kAcross[step] * dx + kDown[step] * dy, aside = kAcross[step] * dy - kDown[step] * dx;
        return (quarter & 1 ? aside : ahead) * (quarter & 2 ? -1.0f : 1.0f);
    };
    const float u = Smooth(fx), v = Smooth(fy);
    const float above = std::lerp(corner(x0, y0, fx, fy), corner(x1, y0, fx - 1, fy), u);
    const float below = std::lerp(corner(x0, y1, fx, fy - 1), corner(x1, y1, fx - 1, fy - 1), u);
    return std::lerp(above, below, v) * 1.4142135f;
}

/// Distance to the nearest of the points strewn over the cells, one in each.
float Nearest(float x, float y, uint32_t cellsX, uint32_t cellsY, uint32_t seed) {
    const auto left = static_cast<int64_t>(std::floor(x)), top = static_cast<int64_t>(std::floor(y));
    float best = 8;
    for (int64_t j = top - 1; j <= top + 1; ++j) {
        for (int64_t i = left - 1; i <= left + 1; ++i) {
            const auto cx = static_cast<uint32_t>((i % cellsX + cellsX) % cellsX), cy = static_cast<uint32_t>((j % cellsY + cellsY) % cellsY);
            const uint32_t hash = Hash(cx, cy, seed);
            const float dx = static_cast<float>(i) + static_cast<float>(hash & 0xffff) / 65536 - x, dy = static_cast<float>(j) + static_cast<float>(hash >> 16) / 65536 - y;
            best = std::min(best, dx * dx + dy * dy);
        }
    }
    return std::sqrt(best);
}

int64_t Whole(const Object& object, const char* key, int64_t standard) {
    const Value* found = Find(object, key);
    return found ? std::get<int64_t>(found->data) : standard;
}
float Number(const Object& object, const char* key, double standard) {
    const Value* found = Find(object, key);
    return static_cast<float>(found ? AsNumber(*found) : standard);
}

/// The numbers that noise and flow share.
struct Noise {
    uint32_t cellsX = 1, cellsY = 1, octaves = 1, seed = 0;
    float roughness = 0.5f, warp = 0;

    Noise(const Object& source, int64_t standardOctaves) {
        const Array& cells = AsArray(source.at("cells"));
        cellsX = static_cast<uint32_t>(std::get<int64_t>(cells[0].data));
        cellsY = static_cast<uint32_t>(std::get<int64_t>(cells[1].data));
        octaves = static_cast<uint32_t>(Whole(source, "octaves", standardOctaves));
        seed = static_cast<uint32_t>(Whole(source, "seed", 0));
        roughness = Number(source, "roughness", 0.5);
        warp = Number(source, "warp", 0);
    }

    /// Adds the octaves of `pattern(x, y, cellsX, cellsY, seed)`, for a place from 0 to 1.
    template <class Pattern>
    float At(float u, float v, Pattern&& pattern) const {
        float x = u * static_cast<float>(cellsX), y = v * static_cast<float>(cellsY);
        if (warp > 0) {
            const float dx = Gradient(x, y, cellsX, cellsY, seed + 101), dy = Gradient(x, y, cellsX, cellsY, seed + 202);
            x += dx * warp;
            y += dy * warp;
        }
        float sum = 0, strength = 1;
        for (uint32_t octave = 0; octave < octaves; ++octave) {
            const auto scale = static_cast<float>(1u << octave);
            sum += strength * pattern(x * scale, y * scale, cellsX << octave, cellsY << octave, seed + octave * 17);
            strength *= roughness;
        }
        return sum;
    }
};

template <class Value>
Field Fill(uint32_t width, uint32_t height, Value&& value) {
    Field field(size_t{width} * height);
    for (uint32_t y = 0; y < height; ++y) {
        for (uint32_t x = 0; x < width; ++x) {
            field[size_t{y} * width + x] = value((static_cast<float>(x) + 0.5f) / static_cast<float>(width), (static_cast<float>(y) + 0.5f) / static_cast<float>(height));
        }
    }
    return field;
}

Field MakeNoise(const Object& source, uint32_t width, uint32_t height) {
    const Noise noise(source, 4);
    const std::string& pattern = AsText(source.at("pattern"));
    Field field;
    if (pattern == "clouds") field = Fill(width, height, [&](float u, float v) { return noise.At(u, v, Gradient); });
    else if (pattern == "bubbles") field = Fill(width, height, [&](float u, float v) { return noise.At(u, v, Nearest); });
    else field = Fill(width, height, [&](float u, float v) { return noise.At(u, v, [](auto... at) { return 1 - std::fabs(Gradient(at...)); }); });

    const auto [low, high] = std::minmax_element(field.begin(), field.end());
    const float least = *low, range = std::max(*high - *low, 1e-6f);
    float black = 0, white = 1;
    if (const Value* levels = Find(source, "levels")) {
        black = static_cast<float>(AsNumber(AsArray(*levels)[0]));
        white = static_cast<float>(AsNumber(AsArray(*levels)[1]));
    }
    const Value* invert = Find(source, "invert");
    const bool inverted = invert && std::get<bool>(invert->data);
    for (float& value : field) {
        value = std::clamp(((value - least) / range - black) / std::max(white - black, 1e-6f), 0.0f, 1.0f);
        if (inverted) value = 1 - value;
    }
    return field;
}

/// The current that goes around the hills of a noise; both axes have one scale, so the direction is right.
Field MakeFlow(const Object& source, uint32_t width, uint32_t height) {
    const Noise noise(source, 2);
    const Field hills = Fill(width, height, [&](float u, float v) { return noise.At(u, v, Gradient); });
    const auto at = [&](uint32_t x, uint32_t y) { return hills[size_t{y % height} * width + x % width]; };
    const bool across = AsText(source.at("axis")) == "x";
    Field field(hills.size());
    float most = 1e-6f;
    for (uint32_t y = 0; y < height; ++y) {
        for (uint32_t x = 0; x < width; ++x) {
            const float slopeX = (at(x + 1, y) - at(x + width - 1, y)) * static_cast<float>(width), slopeY = (at(x, y + 1) - at(x, y + height - 1)) * static_cast<float>(height);
            field[size_t{y} * width + x] = across ? slopeY : -slopeX;
            most = std::max(most, Distance(slopeX, slopeY));
        }
    }
    for (float& value : field) value = 0.5f + 0.5f * value / most;
    return field;
}

/// Draws lines into a picture: 1 in the middle of a line, 0 at its edges.
class Pen {
public:
    Field Take() { return std::move(m_field); }

protected:
    struct Place {
        float x, y;
    };

    /// Across, the picture goes from -1 to 1. Down too, or, when `even`, as far as the same measure gives.
    Pen(const Object& source, uint32_t width, uint32_t height, bool even)
        : m_width(width), m_height(height), m_half{static_cast<float>(width) / 2, static_cast<float>(even ? width : height) / 2}, m_tall(static_cast<float>(height) / 2 / m_half.y),
          m_field(size_t{width} * height), m_state(static_cast<uint32_t>(Whole(source, "seed", 0))) {}

    float Chance() { return static_cast<float>(Hash(++m_state, 0x5bd1u, 7) >> 8) / 16777216; }
    float Tall() const { return m_tall; }

    /// The direction after so much of a whole turn: 0 is to the right, and a quarter is down.
    static Place Toward(float turn) {
        const float a = (turn - std::floor(turn + 0.5f)) * 3.14159265f, s = a * a;  // half the angle: at the most a quarter turn
        const float sine = a * (1 - s / 6 * (1 - s / 20 * (1 - s / 42 * (1 - s / 72)))), cosine = 1 - s / 2 * (1 - s / 12 * (1 - s / 30 * (1 - s / 56 * (1 - s / 90))));
        return {cosine * cosine - sine * sine, 2 * sine * cosine};
    }

    /// From `a`, `wideA` to each side, to `b`. `soft` is the share of the width that fades.
    void Draw(Place a, Place b, float wideA, float wideB, float soft = 1, float strength = 1) {
        const float least = 1.5f / std::min(m_half.x, m_half.y), most = std::max({wideA, wideB, least});  // never thinner than the pixels show
        const auto from = [](float at, float middle, float half) { return static_cast<uint32_t>(std::max(0.0f, std::floor((at + middle) * half))); };
        const auto to = [](float at, float middle, float half, uint32_t end) { return static_cast<uint32_t>(std::clamp(std::ceil((at + middle) * half), 0.0f, static_cast<float>(end))); };
        const float dx = b.x - a.x, dy = b.y - a.y, square = std::max(dx * dx + dy * dy, 1e-12f);
        for (uint32_t y = from(std::min(a.y, b.y) - most, m_tall, m_half.y); y < to(std::max(a.y, b.y) + most, m_tall, m_half.y, m_height); ++y) {
            for (uint32_t x = from(std::min(a.x, b.x) - most, 1, m_half.x); x < to(std::max(a.x, b.x) + most, 1, m_half.x, m_width); ++x) {
                const float px = (static_cast<float>(x) + 0.5f) / m_half.x - 1 - a.x, py = (static_cast<float>(y) + 0.5f) / m_half.y - m_tall - a.y;
                const float along = std::clamp((px * dx + py * dy) / square, 0.0f, 1.0f), wide = std::lerp(wideA, wideB, along);
                const float value = std::min(1.0f, (1 - Distance(px - dx * along, py - dy * along) / std::max(wide, least)) / soft) * std::min(1.0f, wide / least) * strength;
                float& pixel = m_field[size_t{y} * m_width + x];
                pixel = std::max(pixel, value);
            }
        }
    }

    /// Leaves only the light that the lines throw into the air around them: near them strong and narrow, and weak up to
    /// `far`, a share of half the width. It is the square root of the light: the weak end needs more steps than a byte has.
    /// `through`: the lines go on above and below the picture.
    void Spread(float far, bool through) {
        const Field lines = std::move(m_field);
        m_field.assign(lines.size(), 0);
        float share = 1;
        for (int scale = 8; scale >= 1; scale /= 2, share *= 0.62f) {
            const auto reach = std::max<int64_t>(1, std::llround(far * m_half.x / static_cast<float>(scale) / 2));
            Field blurred = lines;
            for (int pass = 0; pass < 3; ++pass) {
                for (uint32_t y = 0; y < m_height; ++y) Average(&blurred[size_t{y} * m_width], m_width, 1, reach, false);
                for (uint32_t x = 0; x < m_width; ++x) Average(&blurred[x], m_height, m_width, reach, through);
            }
            const float most = std::max(*std::max_element(blurred.begin(), blurred.end()), 1e-6f);
            for (size_t i = 0; i < blurred.size(); ++i) m_field[i] += blurred[i] / most * share;
        }
        const float most = std::max(*std::max_element(m_field.begin(), m_field.end()), 1e-6f);
        for (size_t i = 0; i < m_field.size(); ++i) {
            // Out before the border, or it would show.
            const float x = std::fabs((static_cast<float>(i % m_width) + 0.5f) / m_half.x - 1), y = std::fabs((static_cast<float>(i / m_width) + 0.5f) / static_cast<float>(m_height) * 2 - 1);
            m_field[i] = std::sqrt(m_field[i] / most * (1 - Step(0.7f, 1, x)) * (1 - Step(through ? 0.88f : 0.7f, 1, y)));
        }
    }

    uint32_t m_width, m_height;
    Place m_half;
    float m_tall;
    Field m_field;

private:
    /// Each of `count` numbers, `step` apart, becomes the mean of those up to `reach` away. Beyond the ends there is nothing or,
    /// with `on`, the last one goes on.
    static void Average(float* first, int64_t count, int64_t step, int64_t reach, bool on) {
        thread_local std::vector<float> before;
        before.resize(static_cast<size_t>(count));
        for (int64_t i = 0; i < count; ++i) before[static_cast<size_t>(i)] = first[i * step];
        const auto at = [&](int64_t i) { return i >= 0 && i < count ? before[static_cast<size_t>(i)] : on ? before[i < 0 ? 0 : static_cast<size_t>(count - 1)] : 0.0f; };
        double sum = 0;
        for (int64_t i = -reach; i <= reach; ++i) sum += at(i);
        for (int64_t i = 0; i < count; ++i) {
            first[i * step] = static_cast<float>(sum / static_cast<double>(2 * reach + 1));
            sum += at(i + reach + 1) - at(i - reach);
        }
    }

    uint32_t m_state;
};

/// Lines that run out from the middle, bend, and split.
class Cracks : public Pen {
public:
    Cracks(const Object& source, uint32_t width, uint32_t height) : Pen(source, width, height, false), m_branches(Number(source, "branches", 0.35)), m_bend(Number(source, "bend", 0.5)) {
        const int64_t arms = Whole(source, "arms", 9);
        const float reach = Number(source, "reach", 0.95), wide = Number(source, "width", 0.03);
        for (int64_t arm = 0; arm < arms; ++arm) {
            const float turn = (static_cast<float>(arm) + 0.7f * (Chance() - 0.5f)) / static_cast<float>(arms);
            Run({0, 0}, turn, reach * (0.6f + 0.4f * Chance()), wide * (0.6f + 0.4f * Chance()), 0);
        }
    }

private:
    static constexpr int kSteps = 12;

    /// `turn` is where it wants to go; each step strays from it, and gets thinner.
    void Run(Place from, float turn, float length, float wide, int depth) {
        for (int step = 0; step < kSteps; ++step) {
            const float before = 1 - static_cast<float>(step) / kSteps, after = 1 - static_cast<float>(step + 1) / kSteps;
            const float stray = turn + (Chance() - 0.5f) * 0.36f * m_bend, far = length / kSteps * (0.6f + 0.8f * Chance());
            const Place way = Toward(stray), to{from.x + way.x * far, from.y + way.y * far};
            Draw(from, to, wide * before, wide * after);
            if (depth < 2 && step > 0 && step + 2 < kSteps && Chance() < m_branches) {
                const float side = Chance() < 0.5f ? -1.0f : 1.0f;
                Run(to, turn + side * (0.07f + 0.1f * Chance()), length * after * (0.4f + 0.4f * Chance()), wide * after * 0.75f, depth + 1);
            }
            from = to;
        }
    }

    float m_branches, m_bend;
};

/// Lightning from the middle of the upper edge to that of the lower one or, with `arms`, out of the middle to all sides.
class Bolt : public Pen {
public:
    Bolt(const Object& source, uint32_t width, uint32_t height)
        : Pen(source, width, height, true), m_branches(Number(source, "branches", 0.35)), m_bend(Number(source, "bend", 0.5)), m_uneven(Number(source, "uneven", 0.4)), m_taper(Number(source, "taper", 0)) {
        const float wide = Number(source, "width", 0.03);
        const int64_t arms = Whole(source, "arms", 0), strands = Whole(source, "strands", 1);
        m_out = arms > 0;
        for (int64_t arm = 0; arm < arms; ++arm) {
            const Place way = Toward((static_cast<float>(arm) + 0.8f * (Chance() - 0.5f)) / static_cast<float>(arms));
            const float far = 0.6f + 0.36f * Chance(), thick = wide * (0.5f + 0.5f * Chance());
            Strike({0, 0}, {way.x * far, way.y * far}, thick, 0, 0.6f + 0.4f * Chance(), 0);
        }
        // Beside the first strand the others are thin.
        for (int64_t strand = 0; !m_out && strand < strands; ++strand) {
            const float share = strand == 0 ? 1.0f : 0.3f + 0.25f * Chance();
            Strike({0, -Tall()}, {0, Tall()}, wide * share, wide * share * 0.8f, strand == 0 ? 1.0f : 0.55f + 0.25f * Chance(), 0);
        }
        for (float& value : m_field) value *= value;
        if (const float glow = Number(source, "glow", 0); glow > 0) Spread(glow, !m_out && m_taper <= 0);
    }

private:
    static constexpr int kHalves = 8;
    static constexpr float kInside = 0.5f;

    /// Between two halves of a line, the middle strays from it, and so on in each half.
    void Strike(Place from, Place to, float wide, float end, float strength, int depth) {
        std::vector<Place> path{from, to};
        for (int half = 0; half < kHalves - depth; ++half) {
            std::vector<Place> finer{from};
            for (size_t i = 1; i < path.size(); ++i) {
                const Place a = path[i - 1], b = path[i];
                const float side = (Chance() - 0.5f) * (half == 0 ? 0.4f : 0.7f) * m_bend;
                finer.push_back({(a.x + b.x) / 2 - (b.y - a.y) * side, (a.y + b.y) / 2 + (b.x - a.x) * side});
                finer.push_back(b);
            }
            path = std::move(finer);
        }
        // The main one stays clear of the border, and a branch goes out before it.
        if (depth == 0 && !m_out) {
            float most = kInside;
            for (const Place& place : path) most = std::max(most, std::fabs(place.x));
            for (Place& place : path) place.x *= kInside / most;
        }
        // Along it some parts are bright and wide, and others nearly gone.
        constexpr size_t kPart = 8;
        const size_t steps = path.size() - 1;
        std::vector<float> bright(steps / kPart + 2);
        for (float& value : bright) value = 1 - m_uneven * Chance();
        const auto strong = [&](size_t i) {
            const float along = static_cast<float>(i) / static_cast<float>(steps), near = std::max(std::fabs(path[i].x), m_out ? std::fabs(path[i].y) : 0.0f);
            const float part = std::lerp(bright[i / kPart], bright[i / kPart + 1], static_cast<float>(i % kPart) / kPart);
            const float ends = depth > 0 || m_taper <= 0 ? 1.0f : std::clamp(std::min(along, 1 - along) / m_taper, 0.0f, 1.0f);
            return part * ends * std::clamp((0.97f - near) * 4, 0.0f, 1.0f);
        };
        const auto thick = [&](size_t i) { return std::lerp(wide, end, static_cast<float>(i) / static_cast<float>(steps)); };
        for (size_t i = 1; i <= steps; ++i) {
            const float before = strong(i - 1), after = strong(i);
            Draw(path[i - 1], path[i], thick(i - 1) * (0.4f + 0.6f * before), thick(i) * (0.4f + 0.6f * after), 1, strength * (before + after) / 2);
        }
        if (depth > 2) return;
        const float often = m_branches * (depth == 0 ? 22.0f : 7.0f) / static_cast<float>(steps);
        for (size_t i = 2; i + 4 < steps; ++i) {
            if (Chance() >= often) continue;
            // Many are short, and the long ones keep more of the direction.
            const float along = static_cast<float>(i) / static_cast<float>(steps), chance = Chance(), far = (1 - along * 0.8f) * (0.05f + 0.55f * chance * chance);
            const Place way = Toward((Chance() < 0.5f ? -1.0f : 1.0f) * (0.16f - 0.08f * chance + 0.04f * Chance()));
            const float dx = (to.x - from.x) * far, dy = (to.y - from.y) * far;
            Strike(path[i], {path[i].x + dx * way.x - dy * way.y, path[i].y + dx * way.y + dy * way.x}, thick(i) * (0.35f + 0.3f * Chance()), 0, strength * (0.5f + 0.35f * Chance()), depth + 1);
        }
    }

    float m_branches, m_bend, m_uneven, m_taper;
    bool m_out = false;
};

Field MakeChannel(const Object& source, uint32_t width, uint32_t height) {
    const std::string& kind = AsText(source.at("kind"));
    if (kind == "noise") return MakeNoise(source, width, height);
    if (kind == "flow") return MakeFlow(source, width, height);
    if (kind == "disc") {
        const float radius = Number(source, "radius", 1), softness = Number(source, "softness", 1);
        return Fill(width, height, [=](float u, float v) { return 1 - Step(radius * (1 - softness), radius, Distance(u * 2 - 1, v * 2 - 1)); });
    }
    if (kind == "ring") {
        const float radius = Number(source, "radius", 1), inner = Number(source, "width", 1), outer = Number(source, "outer_width", double{inner});
        return Fill(width, height, [=](float u, float v) {
            const float away = Distance(u * 2 - 1, v * 2 - 1) - radius;
            return 1 - Step(0, away < 0 ? inner : outer, std::fabs(away));
        });
    }
    if (kind == "cracks") return Cracks(source, width, height).Take();
    if (kind == "bolt") return Bolt(source, width, height).Take();
    // A streak: as wide as the picture at the head, and a point at the tail.
    const float head = std::clamp(Number(source, "head", 0.2), 0.01f, 0.99f);
    return Fill(width, height, [=](float u, float v) {
        const float along = v < head ? std::sqrt(std::max(0.0f, 1 - (1 - v / head) * (1 - v / head))) : 1 - (v - head) / (1 - head);
        return along <= 0 ? 0 : along * (1 - Step(0, 1, std::fabs(u * 2 - 1) / along));
    });
}

std::byte ToByte(float value) { return static_cast<std::byte>(std::lround(std::clamp(value, 0.0f, 1.0f) * 255)); }

float ToSrgb(float value) { return value <= 0.0031308f ? value * 12.92f : 1.055f * FiveTwelfths(value) - 0.055f; }

Texture MakeRamp(const Object& ramp, uint32_t width, uint32_t height) {
    const Array& stops = AsArray(ramp.at("stops"));
    const Value* way = Find(ramp, "interpolation");
    const std::string interpolation = way ? AsText(*way) : "linear";
    const auto number = [&](size_t stop, size_t i) { return static_cast<float>(AsNumber(AsArray(stops[stop])[i])); };
    Texture texture{width, height, 3, {}, true, false};
    std::vector<std::byte> row;
    for (uint32_t x = 0; x < width; ++x) {
        const float at = width > 1 ? static_cast<float>(x) / static_cast<float>(width - 1) : 0;
        size_t next = 1;
        while (next + 1 < stops.size() && number(next, 0) <= at) ++next;
        float share = std::clamp((at - number(next - 1, 0)) / (number(next, 0) - number(next - 1, 0)), 0.0f, 1.0f);
        if (interpolation == "smooth") share = share * share * (3 - 2 * share);
        if (interpolation == "step") share = share < 1 ? 0.0f : 1.0f;
        for (size_t c = 1; c <= 3; ++c) row.push_back(ToByte(ToSrgb(std::lerp(number(next - 1, c), number(next, c), share))));
    }
    for (uint32_t y = 0; y < height; ++y) texture.pixels.insert(texture.pixels.end(), row.begin(), row.end());
    return texture;
}

}  // namespace

std::vector<package::Problem> Check(const Value& source) {
    static const package::Schema schema({kSchema, sizeof(kSchema)});
    std::vector<package::Problem> problems = schema.Check(source).problems;
    if (!problems.empty()) return problems;
    const Object& root = AsObject(source);
    const Array& size = AsArray(root.at("size"));
    const Object& sheet = Section(root, "sheet");
    const int64_t frames[] = {Whole(sheet, "columns", 1), Whole(sheet, "rows", 1)};
    for (size_t axis = 0; axis < 2; ++axis) {
        if (std::get<int64_t>(size[axis].data) % frames[axis]) problems.push_back({"/size/" + std::to_string(axis), "does not divide into " + std::to_string(frames[axis]) + " frames"});
    }
    for (const auto& [slot, value] : Section(root, "channels")) {
        const Value* cells = Find(AsObject(value), "cells");
        for (size_t axis = 0; cells && axis < 2; ++axis) {
            const Object& channel = AsObject(value);
            const int64_t smallest = std::get<int64_t>(AsArray(*cells)[axis].data) << (Whole(channel, "octaves", AsText(channel.at("kind")) == "flow" ? 2 : 4) - 1);
            const int64_t pixels = std::get<int64_t>(size[axis].data) / frames[axis];
            if (smallest * 2 > pixels) {
                problems.push_back({"/channels/" + slot, "its last octave has " + std::to_string(smallest) + " cells, which is too fine for " +
                                                             std::to_string(pixels) + " pixels; use fewer cells or octaves"});
                break;
            }
        }
    }
    if (const Value* ramp = Find(root, "ramp")) {
        const Array& stops = AsArray(AsObject(*ramp).at("stops"));
        for (size_t i = 1; i < stops.size(); ++i) {
            if (AsNumber(AsArray(stops[i])[0]) <= AsNumber(AsArray(stops[i - 1])[0])) problems.push_back({"/ramp/stops/" + std::to_string(i), "its place is not after the stop before it"});
        }
        if (AsNumber(AsArray(stops.front())[0]) != 0 || AsNumber(AsArray(stops.back())[0]) != 1) problems.push_back({"/ramp/stops", "the first must be at 0 and the last at 1"});
    }
    if (const Value* simulation = Find(root, "simulation")) {
        const auto columns = static_cast<int64_t>(Whole(AsObject(*simulation), "columns", 8)), rows = static_cast<int64_t>(Whole(AsObject(*simulation), "rows", 8));
        const int64_t width = std::get<int64_t>(size[0].data), height = std::get<int64_t>(size[1].data);
        if (width % columns || height % rows || width / columns != height / rows) problems.push_back({"/size", "does not divide into " + std::to_string(columns) + "x" + std::to_string(rows) + " square frames"});
        else if (columns * rows < 2) problems.push_back({"/simulation/columns", "one frame does not move"});
        else if (width / columns > kLargestFrame) problems.push_back({"/size", "a frame of more than " + std::to_string(kLargestFrame) + " pixels shows no more than the cells have, and holds up the graphics card"});
        const Object& fire = Section(AsObject(*simulation), "fire");
        const Array& sources = AsArray(AsObject(*simulation).at("sources"));
        for (size_t i = 0; i < sources.size(); ++i) {
            const Object& given = AsObject(sources[i]);
            const std::string place = "/simulation/sources/" + std::to_string(i);
            if (const Value* to = Find(given, "to"); to && AsNumber(*to) <= Number(given, "from", 0)) problems.push_back({place + "/to", "it ends before it begins"});
            if (Number(given, "fuel", 0) > 0 && Number(fire, "rate", 0) <= 0) problems.push_back({place + "/fuel", "nothing burns without /simulation/fire/rate"});
        }
    }
    return problems;
}

Texture Make(const Value& source) {
    const Object& root = AsObject(source);
    const Array& size = AsArray(root.at("size"));
    const auto width = static_cast<uint32_t>(std::get<int64_t>(size[0].data)), height = static_cast<uint32_t>(std::get<int64_t>(size[1].data));
    if (const Value* ramp = Find(root, "ramp")) return MakeRamp(AsObject(*ramp), width, height);

    const Object& channels = Section(root, "channels");
    const Object& sheet = Section(root, "sheet");
    const auto columns = static_cast<uint32_t>(Whole(sheet, "columns", 1)), rows = static_cast<uint32_t>(Whole(sheet, "rows", 1));
    const uint32_t wide = width / columns, high = height / rows, frames = columns * rows;
    const uint32_t count = channels.contains("a") ? 4 : channels.contains("g") || channels.contains("b") ? 3 : 1;
    Texture texture{width, height, count, std::vector<std::byte>(size_t{width} * height * count), false, true};
    for (uint32_t c = 0; c < count; ++c) {
        const Value* channel = Find(channels, std::string_view("rgba").substr(c, 1));
        if (!channel) continue;
        const std::string& kind = AsText(AsObject(*channel).at("kind"));
        texture.tiling = texture.tiling && frames == 1 && (kind == "noise" || kind == "flow");
        // Each frame is a picture of its own, from another seed.
        for (uint32_t frame = 0; frame < frames; ++frame) {
            Object own = AsObject(*channel);
            if (frame > 0) own["seed"] = Value{(Whole(own, "seed", 0) + int64_t{frame} * 7919) % 2147483647};
            const Field field = MakeChannel(own, wide, high);
            const size_t corner = size_t{frame / columns} * high * width + size_t{frame % columns} * wide;
            for (size_t i = 0; i < field.size(); ++i) texture.pixels[(corner + i / wide * width + i % wide) * count + c] = ToByte(field[i]);
        }
    }
    return texture;
}

}  // namespace uzvfx::generate
