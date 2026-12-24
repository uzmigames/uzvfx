#include "gpu/commands.h"

namespace uzvfx::gpu {

std::string_view BlendModeName(BlendMode mode) {
    switch (mode) {
        case BlendMode::Solid: return "solid";
        case BlendMode::Masked: return "masked";
        case BlendMode::Alpha: return "alpha";
        case BlendMode::Additive: return "additive";
        case BlendMode::Cover: return "cover";
        case BlendMode::Distort: return "distort";
    }
    return "";
}

std::optional<BlendMode> ParseBlendMode(std::string_view name) {
    for (const BlendMode mode : kBlendModes) {
        if (BlendModeName(mode) == name) return mode;
    }
    return std::nullopt;
}

bool WritesDepth(BlendMode mode) { return mode == BlendMode::Solid || mode == BlendMode::Masked; }

uz::RHIBlendDesc BlendState(BlendMode mode) {
    using Factor = uz::RHIBlendFactor;
    uz::RHIBlendDesc blend;
    blend.blendEnable = !WritesDepth(mode);
    switch (mode) {
        case BlendMode::Solid:
        case BlendMode::Masked: break;
        case BlendMode::Alpha:
            blend.srcColor = Factor::SrcAlpha;
            blend.dstColor = Factor::InvSrcAlpha;
            blend.srcAlpha = Factor::One;
            blend.dstAlpha = Factor::InvSrcAlpha;
            break;
        case BlendMode::Additive:
            blend.srcColor = Factor::SrcAlpha;
            blend.dstColor = Factor::One;
            blend.srcAlpha = Factor::Zero;
            blend.dstAlpha = Factor::One;
            break;
        case BlendMode::Cover:
            blend.srcColor = blend.srcAlpha = Factor::One;
            blend.dstColor = blend.dstAlpha = Factor::InvSrcAlpha;
            break;
        case BlendMode::Distort:
            blend.srcColor = blend.srcAlpha = Factor::One;
            blend.dstColor = blend.dstAlpha = Factor::One;
            break;
    }
    return blend;
}

uz::RHIPipelineHandle CreateDrawPipeline(Device& device, const DrawPipelineDesc& desc) {
    uz::RHIGraphicsPipelineDesc native;
    native.vertexShader = desc.vertex;
    native.pixelShader = desc.pixel;
    native.rasterizer.cullMode = desc.cull;
    native.renderTargetFormats[0] = desc.color;
    native.renderTargetBlend[0] = BlendState(desc.blend);
    const bool depth = WritesDepth(desc.blend) && desc.depth != Format::Unknown;
    native.depthStencil.depthEnable = native.depthStencil.depthWrite = depth;
    if (depth) native.depthStencilFormat = desc.depth;
    native.debugName = desc.name;
    const uz::RHIPipelineHandle pipeline = device.Rhi().CreateGraphicsPipeline(native);
    if (!pipeline.IsValid()) throw GpuError("resource", std::string("draw pipeline '") + desc.name + "' not created");
    device.Own(pipeline);
    return pipeline;
}

uz::RHIPipelineHandle CreateComputePipeline(Device& device, const char* name, uz::RHIShaderHandle shader) {
    uz::RHIComputePipelineDesc native;
    native.computeShader = shader;
    native.debugName = name;
    const uz::RHIPipelineHandle pipeline = device.Rhi().CreateComputePipeline(native);
    if (!pipeline.IsValid()) throw GpuError("resource", std::string("compute pipeline '") + name + "' not created");
    device.Own(pipeline);
    return pipeline;
}

void Commands::Use(Buffer& buffer, State state) {
    if (buffer.state == state && state != State::UnorderedAccess) return;
    if (m_inPass) throw std::logic_error("a buffer changed state inside a pass");
    uz::RHIBarrierDesc barrier{};
    barrier.buffer = buffer.handle;
    barrier.stateBefore = buffer.state;
    barrier.stateAfter = state;
    m_list.ResourceBarrier(&barrier, 1);
    buffer.state = state;
}

void Commands::Use(Texture& texture, State state) {
    if (texture.state == state && state != State::UnorderedAccess) return;
    if (m_inPass) throw std::logic_error("a texture changed state inside a pass");
    uz::RHIBarrierDesc barrier{};
    barrier.texture = texture.handle;
    barrier.stateBefore = texture.state;
    barrier.stateAfter = state;
    m_list.ResourceBarrier(&barrier, 1);
    texture.state = state;
}

uint32_t Commands::Read(Buffer& buffer) {
    Use(buffer, State::ShaderResource);
    return m_device.Rhi().GetBufferSRVIndex(buffer.handle);
}

uint32_t Commands::Read(Texture& texture) {
    Use(texture, State::ShaderResource);
    return m_device.Rhi().GetTextureSRVIndex(texture.handle);
}

uint32_t Commands::Write(Buffer& buffer) {
    Use(buffer, State::UnorderedAccess);
    return m_device.Rhi().GetBufferUAVIndex(buffer.handle);
}

uint32_t Commands::Write(Texture& texture) {
    Use(texture, State::UnorderedAccess);
    return m_device.Rhi().GetTextureUAVIndex(texture.handle);
}

void Commands::BeginPass(const Pass& pass) {
    uz::RHIRenderPassDesc native;
    native.colorAttachmentCount = 1;
    native.colorAttachments[0].texture = pass.color->handle;
    native.colorAttachments[0].clear = pass.clearColor;
    Use(*pass.color, State::RenderTarget);
    if (pass.depth) {
        Use(*pass.depth, State::DepthStencilWrite);
        native.hasDepth = true;
        native.depthAttachment.texture = pass.depth->handle;
        native.depthAttachment.clear = pass.clearDepth;
    }
    m_list.BeginRenderPass(native);
    const Area area = pass.area.value_or(Area{0, 0, pass.color->width, pass.color->height});
    m_list.SetViewport({static_cast<float>(area.x), static_cast<float>(area.y), static_cast<float>(area.width), static_cast<float>(area.height), 0, 1});
    m_list.SetScissor({static_cast<int32_t>(area.x), static_cast<int32_t>(area.y), static_cast<int32_t>(area.x + area.width), static_cast<int32_t>(area.y + area.height)});
    m_inPass = true;
}

void Commands::Clip(const Area& area) {
    m_list.SetScissor({static_cast<int32_t>(area.x), static_cast<int32_t>(area.y), static_cast<int32_t>(area.x + area.width), static_cast<int32_t>(area.y + area.height)});
}

void Commands::EndPass() {
    m_list.EndRenderPass();
    m_inPass = false;
}

void Commands::CopyToBuffer(Texture& texture, Buffer& buffer, uint32_t rowPitch) {
    Use(texture, State::CopySrc);
    m_list.CopyTextureToBuffer(texture.handle, 0, buffer.handle, 0, rowPitch, 0);
}

void Commands::CopyToBuffer(Buffer& from, Buffer& to) {
    Use(from, State::CopySrc);
    m_list.CopyBuffer(from.handle, 0, to.handle, 0, from.bytes);
}

void Commands::CopyToTexture(uz::RHIBufferHandle from, uint64_t offset, uint32_t rowPitch, Texture& texture, uint32_t mip) {
    Use(texture, State::CopyDst);
    m_list.CopyBufferToTexture(from, offset, rowPitch, texture.handle, mip, 0);
}

}  // namespace uzvfx::gpu
