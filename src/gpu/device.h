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

/// A texture (one slice) and the state its last recorded use left all of it in.
struct Texture {
    uz::RHITextureHandle handle;
    uint32_t width = 0;
    uint32_t height = 0;
    Format format = Format::Unknown;
    State state = State::Common;
};

/// What a device has created. The addresses hold until all of it is released.
struct Resources {
    std::deque<Buffer> buffers;
    std::deque<Texture> textures;
    std::vector<uz::RHIShaderHandle> shaders;
    std::vector<uz::RHIPipelineHandle> pipelines;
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

    /// Resources live as long as the device, or as the `Group` that is being filled.
    Buffer& CreateBuffer(const char* name, uint64_t bytes, uint32_t stride, BufferUsage usage,
                         uz::RHIMemoryType memory = uz::RHIMemoryType::Default);
    /// An upload buffer filled with `data`.
    Buffer& CreateBuffer(const char* name, std::span<const std::byte> data, uint32_t stride, BufferUsage usage);
    Texture& CreateTexture(const char* name, uint32_t width, uint32_t height, Format format, TextureUsage usage);
    /// A texture to read in shaders, filled with `mips`: the full size first, each one half of the one
    /// before, rows without padding.
    Texture& CreateTexture(const char* name, uint32_t width, uint32_t height, Format format, std::span<const std::vector<std::byte>> mips);

    /// Shaders and pipelines created outside are released with the resources.
    void Own(uz::RHIShaderHandle shader) { m_into->shaders.push_back(shader); }
    void Own(uz::RHIPipelineHandle pipeline) { m_into->pipelines.push_back(pipeline); }

    /// Records one command list, submits it and waits for the GPU. Throws `timeout` or `device_lost`.
    void Submit(const std::function<void(Commands&)>& record);

    /// Milliseconds that the GPU needs for one command list: the shortest of several runs, because other programs use it too.
    double Time(const std::function<void(Commands&)>& record);

    /// The texels of a 4- or 8-byte texture, rows packed without padding.
    std::vector<std::byte> Read(Texture& texture);
    std::vector<std::byte> Read(Buffer& buffer);

private:
    friend class Group;
    void Release(Resources& resources);
    /// Fills a read-back buffer with `copy`, and gives its bytes to `use`.
    void ReadBack(uint64_t bytes, const std::function<void(Commands&, Buffer&)>& copy, const std::function<void(const std::byte*)>& use);

    std::unique_ptr<uz::IRHIDevice> m_rhi;
    std::string m_adapter;
    std::chrono::milliseconds m_timeout;
    uz::IRHICommandList* m_list = nullptr;
    uz::IRHIFence* m_fence = nullptr;
    uint64_t m_submitted = 0;
    bool m_lost = false;
    Resources m_own;
    Resources* m_into = &m_own;
};

/// Resources that go before the device does, all at once.
class Group {
public:
    explicit Group(Device& device) : m_device(device) {}
    /// The GPU uses none of them any more, because `Device::Submit` waits for it.
    ~Group() { m_device.Release(m_resources); }
    Group(const Group&) = delete;
    Group& operator=(const Group&) = delete;

    /// What the device creates inside `make` belongs to this group.
    void Fill(const std::function<void()>& make);

private:
    Device& m_device;
    Resources m_resources;
};

/// Bytes of one texel of the formats `Read` accepts; 0 for the others.
uint32_t TexelBytes(Format format);

/// The folder of the running executable.
std::filesystem::path ExecutableFolder();

}  // namespace uzvfx::gpu
