#pragma once

// The drawing layer: pipelines with the blend modes of the effect format, passes, and recording with
// resource states kept by the resources themselves, so that callers never write a barrier.

#include "gpu/device.h"

#include <optional>
#include <string_view>
#include <type_traits>

namespace uzvfx::gpu {

/// How a layer meets the picture behind it (docs/analysis/uzvfx-foundation/05-file-format.md).
enum class BlendMode : uint8_t {
    Solid,     ///< Replaces the picture; writes depth.
    Masked,    ///< As `Solid`; the pixel shader discards what is outside its mask.
    Alpha,     ///< Straight alpha: covers.
    Additive,  ///< Adds light, scaled by alpha; never darkens.
    Cover,     ///< Premultiplied alpha: one layer can add light and cover.
    Distort,   ///< Adds offsets into a distortion target, applied to the picture later.
};
inline constexpr BlendMode kBlendModes[] = {BlendMode::Solid, BlendMode::Masked, BlendMode::Alpha,
                                            BlendMode::Additive, BlendMode::Cover, BlendMode::Distort};

/// "solid", "masked", "alpha", "additive", "cover" or "distort", the spelling of the effect format.
std::string_view BlendModeName(BlendMode mode);
std::optional<BlendMode> ParseBlendMode(std::string_view name);

/// True for the modes that write depth. The others read the scene depth in the shader, which gives the
/// depth test and the soft fade at once.
bool WritesDepth(BlendMode mode);

uz::RHIBlendDesc BlendState(BlendMode mode);

struct DrawPipelineDesc {
    const char* name = "";
    uz::RHIShaderHandle vertex;
    uz::RHIShaderHandle pixel;
    BlendMode blend = BlendMode::Cover;
    Format color = Format::RGBA16Float;
    /// Format of the depth buffer for the modes that write depth; `Unknown` draws without one.
    Format depth = Format::Unknown;
    uz::RHICullMode cull = uz::RHICullMode::None;
};

uz::RHIPipelineHandle CreateDrawPipeline(Device& device, const DrawPipelineDesc& desc);
uz::RHIPipelineHandle CreateComputePipeline(Device& device, const char* name, uz::RHIShaderHandle shader);

struct Area {
    uint32_t x = 0, y = 0, width = 0, height = 0;
};

/// Where a pass draws. `clear` starts from black (depth: from the far plane).
struct Pass {
    Texture* color = nullptr;
    bool clearColor = false;
    Texture* depth = nullptr;
    bool clearDepth = false;
    std::optional<Area> area = std::nullopt;  ///< The part of the picture to draw in; without it, all.
};

/// Root constants of the core's root layout: 16 values at b0.
inline constexpr size_t kMaxConstants = 16;

/// The commands of one submission; made by `Device::Submit`.
class Commands {
public:
    Commands(Device& device, uz::IRHICommandList& list) : m_device(device), m_list(list) {}

    /// Descriptor indices for the shaders. Each one also moves the resource to the state it needs, so ask
    /// for them outside a pass.
    uint32_t Read(Buffer& buffer);
    uint32_t Read(Texture& texture);
    uint32_t Write(Buffer& buffer);
    uint32_t Write(Texture& texture);

    void Use(Buffer& buffer, State state);
    void Use(Texture& texture, State state);

    void BeginPass(const Pass& pass);
    void EndPass();
    /// Inside a pass: only this part of the picture, until the next one or the end of the pass.
    void Clip(const Area& area);

    template <class Constants>
    void Dispatch(uz::RHIPipelineHandle pipeline, const Constants& constants, uint32_t x, uint32_t y = 1, uint32_t z = 1) {
        Bind(pipeline, constants);
        m_list.Dispatch(x, y, z);
    }
    template <class Constants>
    void Draw(uz::RHIPipelineHandle pipeline, const Constants& constants, uint32_t vertices, uint32_t instances = 1) {
        Bind(pipeline, constants);
        m_list.Draw(vertices, instances);
    }
    /// One indexed draw whose arguments the GPU wrote. `Use(arguments, State::IndirectArgument)` first.
    template <class Constants>
    void DrawIndirect(uz::RHIPipelineHandle pipeline, const Constants& constants, const Buffer& indices, const Buffer& arguments) {
        Bind(pipeline, constants);
        m_list.SetIndexBuffer(indices.handle, uz::RHIIndexFormat::Uint16);
        m_list.DrawIndexedIndirect(arguments.handle, 0, 1, sizeof(uz::RHIDrawIndexedIndirectArgs));
    }

    void CopyToBuffer(Texture& texture, Buffer& buffer, uint32_t rowPitch);
    void CopyToBuffer(Buffer& from, Buffer& to);
    void CopyToTexture(uz::RHIBufferHandle from, uint64_t offset, uint32_t rowPitch, Texture& texture, uint32_t mip);

private:
    template <class Constants>
    void Bind(uz::RHIPipelineHandle pipeline, const Constants& constants) {
        static_assert(std::is_trivially_copyable_v<Constants> && sizeof(Constants) % 4 == 0);
        static_assert(sizeof(Constants) / 4 <= kMaxConstants, "the root layout holds 16 constants");
        m_list.SetPipeline(pipeline);
        m_list.SetRootConstants(0, reinterpret_cast<const uint32_t*>(&constants), sizeof(Constants) / 4, 0);
    }

    Device& m_device;
    uz::IRHICommandList& m_list;
    bool m_inPass = false;
};

}  // namespace uzvfx::gpu
