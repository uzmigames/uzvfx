#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "gpu/device.h"

#include "gpu/commands.h"
#include "log.h"
#include "rhi_backend.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <utility>

namespace uzvfx::gpu {

namespace {

std::string DeviceLostReason(int32_t reason) {
    char text[64];
    std::snprintf(text, sizeof(text), "the GPU device was lost (0x%08X)", static_cast<uint32_t>(reason));
    return text;
}

/// Bytes from one row to the next in a buffer that is copied from or to a texture.
uint32_t Pitch(uint32_t row) { return (row + 255) & ~255u; }  // D3D12_TEXTURE_DATA_PITCH_ALIGNMENT

}  // namespace

Device::Device(const DeviceOptions& options) : m_timeout(options.timeout) {
    uz::RHIDeviceDesc desc;
    desc.backend = uz::RHIBackend::DX12;
    desc.adapterIndex = options.adapter;
    desc.enableValidation = options.validation;
    m_rhi = uz::CreateRHIDevice(desc);
    if (!m_rhi) throw GpuError("gpu_unavailable", "no DX12 device on adapter " + std::to_string(options.adapter));
    m_adapter = m_rhi->GetAdapterName();
    m_list = m_rhi->CreateCommandList(uz::RHIQueueType::Graphics);
    m_fence = m_rhi->CreateFence();
    if (!m_list || !m_fence) throw GpuError("resource", "command list or fence not created");
}

Device::~Device() {
    if (m_lost) {
        // Releasing the device waits for the GPU, which no longer answers. The process is about to end.
        static_cast<void>(m_rhi.release());
        return;
    }
    if (m_list) m_rhi->DestroyCommandList(m_list);
    if (m_fence) m_rhi->DestroyFence(m_fence);
    m_rhi->WaitIdle();
    Release(m_own);
}

void Device::Release(Resources& resources) {
    if (m_lost) return;  // as above
    for (const uz::RHIPipelineHandle pipeline : resources.pipelines) m_rhi->DestroyPipeline(pipeline);
    for (const uz::RHIShaderHandle shader : resources.shaders) m_rhi->DestroyShader(shader);
    for (const Buffer& buffer : resources.buffers) m_rhi->DestroyBuffer(buffer.handle);
    for (const Texture& texture : resources.textures) m_rhi->DestroyTexture(texture.handle);
    resources = {};
}

void Group::Fill(const std::function<void()>& make) {
    struct Back {
        Device& device;
        Resources* before;
        ~Back() { device.m_into = before; }
    } back{m_device, std::exchange(m_device.m_into, &m_resources)};
    make();
}

Buffer& Device::CreateBuffer(const char* name, uint64_t bytes, uint32_t stride, BufferUsage usage, uz::RHIMemoryType memory) {
    uz::RHIBufferDesc desc;
    desc.sizeBytes = bytes;
    desc.stride = stride;
    desc.usage = usage;
    desc.memory = memory;
    desc.debugName = name;
    const uz::RHIBufferHandle handle = m_rhi->CreateBuffer(desc);
    if (!handle.IsValid()) {
        throw GpuError("resource", std::string("buffer '") + name + "' of " + std::to_string(bytes) + " bytes not created");
    }
    return m_into->buffers.emplace_back(Buffer{handle, bytes, State::Common});
}

Buffer& Device::CreateBuffer(const char* name, std::span<const std::byte> data, uint32_t stride, BufferUsage usage) {
    Buffer& buffer = CreateBuffer(name, data.size(), stride, usage, uz::RHIMemoryType::Upload);
    void* mapped = m_rhi->MapBuffer(buffer.handle);
    if (!mapped) throw GpuError("resource", std::string("buffer '") + name + "' not mapped");
    std::memcpy(mapped, data.data(), data.size());
    m_rhi->UnmapBuffer(buffer.handle);
    buffer.state = State::ShaderResource;  // an upload buffer can be read from the start, and never changes state
    return buffer;
}

Texture& Device::CreateTexture(const char* name, uint32_t width, uint32_t height, Format format, TextureUsage usage) {
    uz::RHITextureDesc desc;
    desc.width = width;
    desc.height = height;
    desc.format = format;
    desc.usage = usage;
    desc.debugName = name;
    const uz::RHITextureHandle handle = m_rhi->CreateTexture(desc);
    if (!handle.IsValid()) {
        throw GpuError("resource", std::string("texture '") + name + "' of " + std::to_string(width) + "x" + std::to_string(height) + " not created");
    }
    return m_into->textures.emplace_back(Texture{handle, width, height, format, State::Common});
}

Texture& Device::CreateTexture(const char* name, uint32_t width, uint32_t height, Format format, std::span<const std::vector<std::byte>> mips) {
    const uint32_t texel = TexelBytes(format);
    if (texel == 0 || mips.empty()) throw std::invalid_argument("Device::CreateTexture: format or mips not supported");
    uz::RHITextureDesc desc;
    desc.width = width;
    desc.height = height;
    desc.mipLevels = static_cast<uint16_t>(mips.size());
    desc.format = format;
    desc.usage = TextureUsage::ShaderResource | TextureUsage::CopyDst;
    desc.debugName = name;
    const uz::RHITextureHandle handle = m_rhi->CreateTexture(desc);
    if (!handle.IsValid()) throw GpuError("resource", std::string("texture '") + name + "' not created");
    Texture& texture = m_into->textures.emplace_back(Texture{handle, width, height, format, State::Common});

    std::vector<uint64_t> offsets;
    uint64_t total = 0;
    for (uint32_t mip = 0; mip < mips.size(); ++mip) {
        offsets.push_back(total);
        total += uint64_t{Pitch(std::max(1u, width >> mip) * texel)} * std::max(1u, height >> mip);
        total = (total + 511) & ~uint64_t{511};  // D3D12_TEXTURE_DATA_PLACEMENT_ALIGNMENT
    }
    uz::RHIBufferDesc staging;
    staging.sizeBytes = total;
    staging.usage = BufferUsage::CopySrc;
    staging.memory = uz::RHIMemoryType::Upload;
    staging.debugName = "texture upload";
    const uz::RHIBufferHandle upload = m_rhi->CreateBuffer(staging);
    if (!upload.IsValid()) throw GpuError("resource", "upload buffer not created");
    auto* mapped = static_cast<std::byte*>(m_rhi->MapBuffer(upload));
    if (!mapped) throw GpuError("resource", "upload buffer not mapped");
    for (uint32_t mip = 0; mip < mips.size(); ++mip) {
        const uint32_t row = std::max(1u, width >> mip) * texel, rows = std::max(1u, height >> mip);
        if (mips[mip].size() != size_t{row} * rows) throw std::invalid_argument("Device::CreateTexture: a mip has another size");
        for (uint32_t y = 0; y < rows; ++y) std::memcpy(mapped + offsets[mip] + uint64_t{y} * Pitch(row), &mips[mip][size_t{y} * row], row);
    }
    m_rhi->UnmapBuffer(upload);
    Submit([&](Commands& commands) {
        for (uint32_t mip = 0; mip < mips.size(); ++mip) commands.CopyToTexture(upload, offsets[mip], Pitch(std::max(1u, width >> mip) * texel), texture, mip);
        commands.Use(texture, State::ShaderResource);
    });
    m_rhi->DestroyBuffer(upload);
    return texture;
}

void Device::Submit(const std::function<void(Commands&)>& record) {
    m_list->Begin();
    Commands commands(*this, *m_list);
    record(commands);
    m_list->End();
    uz::LogFlushAll();  // a driver may take the process down
    m_list->Execute();
    m_fence->Signal(++m_submitted);
    const uz::FenceWaitResult wait = m_fence->WaitCPU(m_submitted, std::chrono::steady_clock::now() + m_timeout);
    if (wait.status == uz::FenceWaitStatus::Signaled) return;
    m_lost = true;
    if (wait.status == uz::FenceWaitStatus::Timeout) {
        throw GpuError("timeout", "the GPU did not finish in " + std::to_string(m_timeout.count()) + " ms");
    }
    throw GpuError("device_lost", DeviceLostReason(wait.backendReason));
}

double Device::Time(const std::function<void(Commands&)>& record) {
    constexpr int kBehind = 3, kRuns = 12;  // a result comes three lists later
    double shortest = std::numeric_limits<double>::infinity();
    for (int run = 0; run < kBehind + kRuns; ++run) {
        Submit([&](Commands& commands) {
            m_rhi->GpuProfilerBeginFrame(m_list);
            m_rhi->GpuProfilerBeginTimestamp(m_list, "work");
            record(commands);
            m_rhi->GpuProfilerEndTimestamp(m_list, "work");
            m_rhi->GpuProfilerEndFrame(m_list);
        });
        m_rhi->GpuProfilerResolve();
        const auto& results = m_rhi->GpuProfilerGetResults();
        if (run >= kBehind && !results.empty()) shortest = std::min(shortest, double{results.front().ms});
    }
    if (!std::isfinite(shortest)) throw GpuError("resource", "the GPU gives no times");
    return shortest;
}

void Device::ReadBack(uint64_t bytes, const std::function<void(Commands&, Buffer&)>& copy, const std::function<void(const std::byte*)>& use) {
    uz::RHIBufferDesc desc;
    desc.sizeBytes = bytes;
    desc.usage = BufferUsage::CopyDst;
    desc.memory = uz::RHIMemoryType::Readback;
    desc.debugName = "read-back";
    Buffer staging{m_rhi->CreateBuffer(desc), desc.sizeBytes, State::Common};
    if (!staging.handle.IsValid()) throw GpuError("resource", "read-back buffer not created");
    Submit([&](Commands& commands) { copy(commands, staging); });
    const auto* mapped = static_cast<const std::byte*>(m_rhi->MapBuffer(staging.handle));
    if (mapped) {
        use(mapped);
        m_rhi->UnmapBuffer(staging.handle);
    }
    m_rhi->DestroyBuffer(staging.handle);
    if (!mapped) throw GpuError("resource", "read-back buffer not mapped");
}

uint32_t TexelBytes(Format format) {
    switch (format) {
        case Format::RGBA8Unorm: return 4;
        case Format::RGBA16Float: return 8;
        default: return 0;
    }
}

std::vector<std::byte> Device::Read(Texture& texture) {
    const uint32_t texel = TexelBytes(texture.format);
    if (texel == 0) throw std::invalid_argument("Device::Read: format not supported");
    const uint32_t row = texture.width * texel, pitch = Pitch(row);
    std::vector<std::byte> texels(size_t{row} * texture.height);
    ReadBack(uint64_t{pitch} * texture.height, [&](Commands& commands, Buffer& staging) { commands.CopyToBuffer(texture, staging, pitch); },
             [&](const std::byte* mapped) {
                 for (uint32_t y = 0; y < texture.height; ++y) std::memcpy(&texels[size_t{y} * row], mapped + size_t{y} * pitch, row);
             });
    return texels;
}

std::vector<std::byte> Device::Read(Buffer& buffer) {
    std::vector<std::byte> bytes(buffer.bytes);
    ReadBack(buffer.bytes, [&](Commands& commands, Buffer& staging) { commands.CopyToBuffer(buffer, staging); },
             [&](const std::byte* mapped) { std::memcpy(bytes.data(), mapped, bytes.size()); });
    return bytes;
}

std::filesystem::path ExecutableFolder() {
    std::wstring file(MAX_PATH, L'\0');
    for (;;) {
        const DWORD length = GetModuleFileNameW(nullptr, file.data(), static_cast<DWORD>(file.size()));
        if (length < file.size()) {
            file.resize(length);
            return std::filesystem::path(file).parent_path();
        }
        file.resize(file.size() * 2);
    }
}

}  // namespace uzvfx::gpu
