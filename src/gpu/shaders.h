#pragma once

// HLSL to DXIL through the core's DXC, with a cache on disk. A shader is one text without `#include`:
// callers join the parts they need, so the text is the whole identity of the shader. The cache entry
// (header, checksum, atomic replace) follows UzPainter's src/render/kernel_cache.cpp.

#include "gpu/device.h"

#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace uz {
class ShaderCompiler;
}

namespace uzvfx::gpu {

enum class Stage : uint8_t { Vertex, Pixel, Compute };

struct ShaderSource {
    std::string name;  ///< For error messages.
    std::string_view hlsl;
    std::string entry;
    Stage stage = Stage::Compute;
};

class Shaders {
public:
    struct Stats {
        uint32_t hits = 0;
        uint32_t compiled = 0;
        uint32_t corrupt = 0;  ///< Entries found damaged; compiled again and replaced.
    };

    /// `cache` is a folder for the compiled shaders, made on first use; empty turns the cache off.
    explicit Shaders(std::filesystem::path cache);
    ~Shaders();

    /// The DXIL of a shader. Throws `shader` with the compiler's messages.
    std::vector<uint8_t> Compile(const ShaderSource& source);
    /// A shader of the device, released with it.
    uz::RHIShaderHandle Create(Device& device, const ShaderSource& source);

    const Stats& GetStats() const { return m_stats; }

private:
    std::filesystem::path m_cache;
    std::unique_ptr<uz::ShaderCompiler> m_compiler;
    std::string m_version;
    Stats m_stats;
};

}  // namespace uzvfx::gpu
