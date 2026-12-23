#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "gpu/device.h"

#include "gpu/commands.h"
#include "rhi_backend.h"

#include <windows.h>

#include <cstdio>
#include <cstring>
#include <utility>

namespace uzvfx::gpu {

namespace {

std::string DeviceLostReason(int32_t reason) {
    char text[64];
    std::snprintf(text, sizeof(text), "the GPU device was lost (0x%08X)", static_cast<uint32_t>(reason));
    return text;
}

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
    for (const uz::RHIPipelineHandle pipeline : m_pipelines) m_rhi->DestroyPipeline(pipeline);
    for (const uz::RHIShaderHandle shader : m_shaders) m_rhi->DestroyShader(shader);
    for (const Buffer& buffer : m_buffers) m_rhi->DestroyBuffer(buffer.handle);
    for (const Texture& texture : m_textures) m_rhi->DestroyTexture(texture.handle);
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
    return m_buffers.emplace_back(Buffer{handle, bytes, State::Common});
}

Buffer& Device::CreateBuffer(const char* name, std::span<const std::byte> data, uint32_t stride, BufferUsage usage) {
    Buffer& buffer = CreateBuffer(name, data.size(), stride, usage, uz::RHIMemoryType::Upload);
    void* mapped = m_rhi->MapBuffer(buffer.handle);
    if (!mapped) throw GpuError("resource", std::string("buffer '") + name + "' not mapped");
    std::memcpy(mapped, data.data(), data.size());
    m_rhi->UnmapBuffer(buffer.handle);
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
    return m_textures.emplace_back(Texture{handle, width, height, format, State::Common});
}

void Device::Submit(const std::function<void(Commands&)>& record) {
    m_list->Begin();
    Commands commands(*this, *m_list);
    record(commands);
    m_list->End();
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
    const uint32_t row = texture.width * texel;
    const uint32_t pitch = (row + 255) & ~255u;  // D3D12_TEXTURE_DATA_PITCH_ALIGNMENT
    uz::RHIBufferDesc desc;
    desc.sizeBytes = uint64_t{pitch} * texture.height;
    desc.usage = BufferUsage::CopyDst;
    desc.memory = uz::RHIMemoryType::Readback;
    desc.debugName = "read-back";
    Buffer staging{m_rhi->CreateBuffer(desc), desc.sizeBytes, State::Common};
    if (!staging.handle.IsValid()) throw GpuError("resource", "read-back buffer not created");
    Submit([&](Commands& commands) { commands.CopyToBuffer(texture, staging, pitch); });
    std::vector<std::byte> texels(size_t{row} * texture.height);
    const auto* mapped = static_cast<const std::byte*>(m_rhi->MapBuffer(staging.handle));
    if (mapped) {
        for (uint32_t y = 0; y < texture.height; ++y) std::memcpy(&texels[size_t{y} * row], mapped + size_t{y} * pitch, row);
        m_rhi->UnmapBuffer(staging.handle);
    }
    m_rhi->DestroyBuffer(staging.handle);
    if (!mapped) throw GpuError("resource", "read-back buffer not mapped");
    return texels;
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
