#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "gpu/shaders.h"

#include "core/xxhash64.h"
#include "shader_compiler.h"

#include <windows.h>

#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <optional>
#include <system_error>

namespace uzvfx::gpu {

namespace fs = std::filesystem;

namespace {

/// Beginning of a cache file; the bytecode follows.
struct EntryHeader {
    char magic[4] = {'U', 'Z', 'V', 'S'};
    uint32_t version = 1;
    uint64_t key = 0;
    uint64_t bytes = 0;
    uint64_t checksum = 0;
};
static_assert(sizeof(EntryHeader) == 32);

uint64_t Checksum(std::span<const uint8_t> data) { return Xxh64(std::as_bytes(data)); }

void AddField(std::string& text, std::string_view field) {
    text += std::to_string(field.size());
    text += ':';
    text += field;
}

const char* Profile(Stage stage) {
    switch (stage) {
        case Stage::Vertex: return "vs_6_6";
        case Stage::Pixel: return "ps_6_6";
        case Stage::Compute: return "cs_6_6";
    }
    return "";
}

/// The bytecode of an entry. Empty optional: no entry. Empty vector: a damaged one.
std::optional<std::vector<uint8_t>> ReadEntry(const fs::path& file, uint64_t key) {
    std::ifstream in(file, std::ios::binary);
    if (!in) return std::nullopt;
    EntryHeader header;
    const EntryHeader expected;
    std::vector<uint8_t> bytecode;
    if (!in.read(reinterpret_cast<char*>(&header), sizeof(header))) return bytecode;
    if (std::memcmp(header.magic, expected.magic, 4) != 0 || header.version != expected.version || header.key != key) return bytecode;
    bytecode.assign(std::istreambuf_iterator<char>(in), {});
    if (bytecode.size() != header.bytes || Checksum(bytecode) != header.checksum) bytecode.clear();
    return bytecode;
}

/// Writes beside the entry and replaces it in one step, so that another process never reads half a file.
/// A failure only means that the shader is compiled again next time.
void WriteEntry(const fs::path& file, uint64_t key, const std::vector<uint8_t>& bytecode) {
    std::error_code error;
    fs::create_directories(file.parent_path(), error);
    fs::path partial = file;
    partial += "." + std::to_string(GetCurrentProcessId());
    EntryHeader header;
    header.key = key;
    header.bytes = bytecode.size();
    header.checksum = Checksum(bytecode);
    {
        std::ofstream out(partial, std::ios::binary | std::ios::trunc);
        out.write(reinterpret_cast<const char*>(&header), sizeof(header));
        out.write(reinterpret_cast<const char*>(bytecode.data()), static_cast<std::streamsize>(bytecode.size()));
        if (!out.flush()) error = std::make_error_code(std::errc::io_error);
    }
    if (error || !MoveFileExW(partial.c_str(), file.c_str(), MOVEFILE_REPLACE_EXISTING)) fs::remove(partial, error);
}

}  // namespace

Shaders::Shaders(fs::path cache) : m_cache(std::move(cache)), m_compiler(std::make_unique<uz::ShaderCompiler>()) {
    const fs::path library = ExecutableFolder() / "dxcompiler.dll";
    if (!m_compiler->Init(library.string())) throw GpuError("shader", "DXC not loaded from " + library.string());
    m_version = m_compiler->GetVersion();
}

Shaders::~Shaders() = default;

std::vector<uint8_t> Shaders::Compile(const ShaderSource& source) {
    std::string identity;
    AddField(identity, m_version);
    AddField(identity, Profile(source.stage));
    AddField(identity, source.entry);
    AddField(identity, source.hlsl);
    const uint64_t key = Xxh64(std::as_bytes(std::span<const char>(identity)));
    char name[32];
    std::snprintf(name, sizeof(name), "%016llx.dxil", static_cast<unsigned long long>(key));
    const fs::path file = m_cache / name;
    if (!m_cache.empty()) {
        if (std::optional<std::vector<uint8_t>> entry = ReadEntry(file, key)) {
            if (!entry->empty()) {
                ++m_stats.hits;
                return std::move(*entry);
            }
            ++m_stats.corrupt;
        }
    }
    uz::ShaderCompileDesc desc;
    desc.source = source.hlsl;
    desc.sourceName = source.name;
    desc.entryPoint = source.entry;
    desc.stage = source.stage == Stage::Vertex  ? uz::ShaderStageCompile::Vertex
                 : source.stage == Stage::Pixel ? uz::ShaderStageCompile::Pixel
                                                : uz::ShaderStageCompile::Compute;
    uz::ShaderCompileResult result = m_compiler->Compile(desc);
    if (!result.success || result.bytecode.empty()) {
        throw GpuError("shader", source.name + " (" + source.entry + "): " + (result.errors.empty() ? "no bytecode" : result.errors));
    }
    ++m_stats.compiled;
    if (!m_cache.empty()) WriteEntry(file, key, result.bytecode);
    return std::move(result.bytecode);
}

uz::RHIShaderHandle Shaders::Create(Device& device, const ShaderSource& source) {
    const std::vector<uint8_t> bytecode = Compile(source);
    uz::RHIShaderDesc desc;
    desc.bytecode = bytecode.data();
    desc.bytecodeSize = bytecode.size();
    desc.stage = source.stage == Stage::Vertex  ? uz::RHIShaderStage::Vertex
                 : source.stage == Stage::Pixel ? uz::RHIShaderStage::Pixel
                                                : uz::RHIShaderStage::Compute;
    desc.debugName = source.entry.c_str();
    const uz::RHIShaderHandle shader = device.Rhi().CreateShader(desc);
    if (!shader.IsValid()) throw GpuError("resource", "shader '" + source.entry + "' not created");
    device.Own(shader);
    return shader;
}

}  // namespace uzvfx::gpu
