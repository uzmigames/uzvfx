#pragma once

// The GPU of one uzvfx process: a DX12 device of the vendored render core, its resources and a
// synchronous queue. Adapted from UzPainter's src/render/device.h: DX12 only, errors as exceptions,
// resources owned by the device. One thread uses it.

#include "rhi.h"

#include <chrono>
#include <cstdint>
#include <deque>
#include <filesystem>
#include <functional>
#include <memory>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace uzvfx::gpu {

using State = uz::RHIResourceState;
using Format = uz::RHIFormat;
using BufferUsage = uz::RHIBufferUsage;
using TextureUsage = uz::RHITextureUsage;

/// What went wrong on the GPU. `kind()` is the spelling used in reports: "gpu_unavailable",
/// "device_lost", "timeout", "shader" or "resource".
class GpuError : public std::runtime_error {
public:
    GpuError(std::string kind, const std::string& reason) : std::runtime_error(reason), m_kind(std::move(kind)) {}
    const std::string& kind() const { return m_kind; }

private:
    std::string m_kind;
};

/// A buffer and the state its last recorded use left it in.
struct Buffer {
    uz::RHIBufferHandle handle;
    uint64_t bytes = 0;
    State state = State::Common;
};

/// A texture (one mip, one slice) and the state its last recorded use left it in.
struct Texture {
    uz::RHITextureHandle handle;
    uint32_t width = 0;
    uint32_t height = 0;
    Format format = Format::Unknown;
    State state = State::Common;
};

struct DeviceOptions {
    uint32_t adapter = 0;     ///< Index in DXGI's high-performance order.
    bool validation = false;  ///< D3D12 debug layer (needs d3d12SDKLayers.dll beside D3D12Core.dll).
    std::chrono::milliseconds timeout{20000};  ///< Longest wait for one submission.
};

class Commands;

class Device {
public:
    explicit Device(const DeviceOptions& options);
    ~Device();
    Device(const Device&) = delete;
    Device& operator=(const Device&) = delete;

    const std::string& AdapterName() const { return m_adapter; }
    uz::IRHIDevice& Rhi() { return *m_rhi; }

    /// Resources live as long as the device.
    Buffer& CreateBuffer(const char* name, uint64_t bytes, uint32_t stride, BufferUsage usage,
                         uz::RHIMemoryType memory = uz::RHIMemoryType::Default);
    /// An upload buffer filled with `data`.
    Buffer& CreateBuffer(const char* name, std::span<const std::byte> data, uint32_t stride, BufferUsage usage);
    Texture& CreateTexture(const char* name, uint32_t width, uint32_t height, Format format, TextureUsage usage);

    /// Shaders and pipelines created outside are released with the device.
    void Own(uz::RHIShaderHandle shader) { m_shaders.push_back(shader); }
    void Own(uz::RHIPipelineHandle pipeline) { m_pipelines.push_back(pipeline); }

    /// Records one command list, submits it and waits for the GPU. Throws `timeout` or `device_lost`.
    void Submit(const std::function<void(Commands&)>& record);

    /// The texels of a 4- or 8-byte texture, rows packed without padding.
    std::vector<std::byte> Read(Texture& texture);

private:
    std::unique_ptr<uz::IRHIDevice> m_rhi;
    std::string m_adapter;
    std::chrono::milliseconds m_timeout;
    uz::IRHICommandList* m_list = nullptr;
    uz::IRHIFence* m_fence = nullptr;
    uint64_t m_submitted = 0;
    bool m_lost = false;
    std::deque<Buffer> m_buffers;
    std::deque<Texture> m_textures;
    std::vector<uz::RHIShaderHandle> m_shaders;
    std::vector<uz::RHIPipelineHandle> m_pipelines;
};

/// Bytes of one texel of the formats `Read` accepts; 0 for the others.
uint32_t TexelBytes(Format format);

/// The folder of the running executable.
std::filesystem::path ExecutableFolder();

}  // namespace uzvfx::gpu
