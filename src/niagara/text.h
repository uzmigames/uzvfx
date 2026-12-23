#pragma once

// Numbers and names as Niagara gets them.

#include "render/math.h"

#include <array>
#include <charconv>
#include <string>
#include <string_view>

namespace uzvfx::niagara {

/// The shortest text that gives the same float.
inline std::string Shortest(float value) {
    std::array<char, 32> text;
    return {text.data(), std::to_chars(text.data(), text.data() + text.size(), value == 0 ? 0.0f : value).ptr};
}

/// As people write it: 0.3 and not 0.30000001192092896.
inline double Plain(float value) {
    const std::string text = Shortest(value);
    double out = 0;
    std::from_chars(text.data(), text.data() + text.size(), out);
    return out;
}

/// As a number of HLSL, in brackets when it is negative.
inline std::string Hlsl(float value) {
    std::string text = Shortest(value);
    if (text.find_first_of(".e") == std::string::npos) text += ".0";
    return value < 0 ? "(" + text + ")" : text;
}

inline std::string Hlsl(render::Vec3 v) { return "float3(" + Hlsl(v.x) + ", " + Hlsl(v.y) + ", " + Hlsl(v.z) + ")"; }

/// "abyssal-brazier" and "hit_ground" as Unreal writes names: AbyssalBrazier, HitGround.
inline std::string UnrealName(std::string_view text) {
    std::string out;
    bool start = true;
    for (const char c : text) {
        if (c == '-' || c == '_') {
            start = true;
            continue;
        }
        out += start && c >= 'a' && c <= 'z' ? static_cast<char>(c - 'a' + 'A') : c;
        start = false;
    }
    return out;
}

}  // namespace uzvfx::niagara
