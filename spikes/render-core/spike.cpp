// Render-core spike: GPU simulation, indirect draw, blending, depth read, mesh emitter and
// read-back, off screen, over the core UzPainter vendored from UzEngine. See README.md.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "dx12_device.h"
#include "log.h"
#include "rhi.h"
#include "rhi_backend.h"
#include "shader_compiler.h"

#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"

#include <chrono>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;
using State = uz::RHIResourceState;

constexpr uint32_t kSize = 640;
constexpr uint32_t kParticles = 900;
constexpr float kDt = 1.0f / 60.0f;

struct Constants {
    uint32_t particles, args, depth, color;
    uint32_t count, step, pass, size;
    float time, dt, pad0, pad1;
};

double Ms(Clock::time_point since) {
    return std::chrono::duration<double, std::milli>(Clock::now() - since).count();
}

[[noreturn]] void Die(const std::string& what) {
    std::fprintf(stderr, "FAIL %s\n", what.c_str());
    uz::LogFlushAll();
    std::exit(1);
}

std::string ReadText(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) Die("cannot read " + path.string());
    return {std::istreambuf_iterator<char>(in), {}};
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 3) Die("usage: spike <effect.hlsl> <output folder> [--validate] [--probe-shaders <UzEngine shader root>]");
    const std::filesystem::path out = argv[2];
    bool validate = false;
    std::string probeRoot;
    for (int i = 3; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--validate")) validate = true;
        if (!std::strcmp(argv[i], "--probe-shaders") && i + 1 < argc) probeRoot = argv[++i];
    }
    std::filesystem::create_directories(out);
    uz::LogInit((out / "spike.log").string().c_str());
    uz::LogSuppressConsole();
    uz::LogSetLevel(uz::LogLevel::Info);

    auto t0 = Clock::now();
    uz::RHIDeviceDesc deviceDesc;
    deviceDesc.backend = uz::RHIBackend::DX12;
    deviceDesc.enableValidation = validate;
    auto device = uz::CreateRHIDevice(deviceDesc);
    if (!device) Die("no DX12 device");
    const double deviceMs = Ms(t0);

    uz::ShaderCompiler compiler;
    if (!compiler.Init()) Die("dxcompiler.dll not loaded");

    // Optional: do UzEngine's post-process shaders compile on their own with this core?
    if (!probeRoot.empty()) {
        const struct { const char* file; uz::ShaderStageCompile stage; } probes[] = {
            {"postprocess/bloom_threshold_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"postprocess/bloom_downsample_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"postprocess/bloom_upsample_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"postprocess/exposure_histogram_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"postprocess/exposure_average_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"postprocess/gtao_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"postprocess/tonemap_ps.hlsl", uz::ShaderStageCompile::Pixel},
            {"ibl/prefilter_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"ibl/irradiance_cs.hlsl", uz::ShaderStageCompile::Compute},
            {"ibl/brdf_lut_cs.hlsl", uz::ShaderStageCompile::Compute},
        };
        for (const auto& probe : probes) {
            const std::filesystem::path file = std::filesystem::path(probeRoot) / probe.file;
            uz::ShaderCompileDesc desc;
            desc.source = ReadText(file);
            desc.sourceName = probe.file;
            desc.stage = probe.stage;
            desc.includeDirs = {file.parent_path().string(), probeRoot};
            bool ok = false;
            std::string entry, error;
            for (const char* candidate : {"main", "CSMain", "PSMain", "cs_main", "ps_main"}) {
                desc.entryPoint = candidate;
                const auto result = compiler.Compile(desc);
                if (result.success) { ok = true; entry = candidate; break; }
                if (error.empty()) error = result.errors.substr(0, 160);
            }
            std::printf("engine-shader %-42s %s %s\n", probe.file, ok ? "PASS" : "FAIL", ok ? entry.c_str() : error.c_str());
        }
    }

    t0 = Clock::now();
    const std::string source = ReadText(argv[1]);
    auto shader = [&](const char* entry, uz::ShaderStageCompile stage, uz::RHIShaderStage rhiStage) {
        uz::ShaderCompileDesc desc;
        desc.source = source;
        desc.sourceName = "effect.hlsl";
        desc.entryPoint = entry;
        desc.stage = stage;
        const auto compiled = compiler.Compile(desc);
        if (!compiled.success) Die(std::string(entry) + ": " + compiled.errors);
        uz::RHIShaderDesc shaderDesc;
        shaderDesc.bytecode = compiled.bytecode.data();
        shaderDesc.bytecodeSize = compiled.bytecode.size();
        shaderDesc.stage = rhiStage;
        shaderDesc.debugName = entry;
        const auto handle = device->CreateShader(shaderDesc);
        if (!handle.IsValid()) Die(std::string("shader ") + entry);
        return handle;
    };
    auto cs = [&](const char* e) { return shader(e, uz::ShaderStageCompile::Compute, uz::RHIShaderStage::Compute); };
    auto vs = [&](const char* e) { return shader(e, uz::ShaderStageCompile::Vertex, uz::RHIShaderStage::Vertex); };
    auto ps = [&](const char* e) { return shader(e, uz::ShaderStageCompile::Pixel, uz::RHIShaderStage::Pixel); };
    auto compute = [&](const char* entry) {
        uz::RHIComputePipelineDesc desc;
        desc.computeShader = cs(entry);
        desc.debugName = entry;
        const auto handle = device->CreateComputePipeline(desc);
        if (!handle.IsValid()) Die(std::string("compute pipeline ") + entry);
        return handle;
    };
    enum class Mode { Opaque, Premultiplied, Screen };
    auto graphics = [&](const char* vertex, const char* pixel, Mode mode) {
        uz::RHIGraphicsPipelineDesc desc;
        desc.vertexShader = vs(vertex);
        desc.pixelShader = ps(pixel);
        desc.rasterizer.cullMode = uz::RHICullMode::None;
        desc.renderTargetFormats[0] = mode == Mode::Screen ? uz::RHIFormat::RGBA8Unorm : uz::RHIFormat::RGBA16Float;
        desc.depthStencil.depthEnable = desc.depthStencil.depthWrite = mode == Mode::Opaque;
        if (mode == Mode::Opaque) desc.depthStencilFormat = uz::RHIFormat::D32Float;
        if (mode == Mode::Premultiplied) {
            auto& blend = desc.renderTargetBlend[0];
            blend.blendEnable = true;
            blend.srcColor = blend.srcAlpha = uz::RHIBlendFactor::One;
            blend.dstColor = blend.dstAlpha = uz::RHIBlendFactor::InvSrcAlpha;
        }
        desc.debugName = pixel;
        const auto handle = device->CreateGraphicsPipeline(desc);
        if (!handle.IsValid()) Die(std::string("graphics pipeline ") + pixel);
        return handle;
    };
    const auto simulate = compute("SimulateCS"), writeArgs = compute("ArgsCS");
    const auto scene = graphics("SceneVS", "ScenePS", Mode::Opaque);
    const auto sprites = graphics("SpriteVS", "SpritePS", Mode::Premultiplied);
    const auto ring = graphics("RingVS", "RingPS", Mode::Premultiplied);
    const auto toneMap = graphics("FullVS", "ToneMapPS", Mode::Screen);
    const double shaderMs = Ms(t0);

    auto buffer = [&](uint64_t bytes, uint32_t stride, uz::RHIBufferUsage usage, uz::RHIMemoryType memory, const char* name) {
        uz::RHIBufferDesc desc;
        desc.sizeBytes = bytes; desc.stride = stride; desc.usage = usage; desc.memory = memory; desc.debugName = name;
        const auto handle = device->CreateBuffer(desc);
        if (!handle.IsValid()) Die(std::string("buffer ") + name);
        return handle;
    };
    using U = uz::RHIBufferUsage;
    using M = uz::RHIMemoryType;
    const auto particles = buffer(kParticles * 48, 48, U::StructuredBuffer | U::UnorderedAccess, M::Default, "particles");
    const auto args = buffer(20, 4, U::StructuredBuffer | U::UnorderedAccess | U::IndirectArgs, M::Default, "args");
    const auto indices = buffer(12, 2, U::IndexBuffer, M::Upload, "indices");
    const uint16_t quad[6] = {0, 1, 2, 2, 1, 3};
    std::memcpy(device->MapBuffer(indices), quad, sizeof(quad));
    device->UnmapBuffer(indices);
    const uint32_t rowPitch = (kSize * 4 + 255) & ~255u;
    const auto readback = buffer(uint64_t{rowPitch} * kSize, 0, U::CopyDst, M::Readback, "readback");

    auto texture = [&](uz::RHIFormat format, uz::RHITextureUsage usage, const char* name) {
        uz::RHITextureDesc desc;
        desc.width = desc.height = kSize; desc.format = format; desc.usage = usage; desc.debugName = name;
        const auto handle = device->CreateTexture(desc);
        if (!handle.IsValid()) Die(std::string("texture ") + name);
        return handle;
    };
    using T = uz::RHITextureUsage;
    const auto hdr = texture(uz::RHIFormat::RGBA16Float, T::RenderTarget | T::ShaderResource, "hdr");
    const auto depth = texture(uz::RHIFormat::D32Float, T::DepthStencil | T::ShaderResource, "depth");
    const auto ldr = texture(uz::RHIFormat::RGBA8Unorm, T::RenderTarget | T::CopySrc, "ldr");

    auto* list = device->CreateCommandList(uz::RHIQueueType::Graphics);
    auto* fence = device->CreateFence();
    if (!list || !fence) Die("command list or fence");
    uint64_t fenceValue = 0;

    auto submit = [&](auto&& record) {
        const auto start = Clock::now();
        list->Begin();
        record();
        list->End();
        list->Execute();
        fence->Signal(++fenceValue);
        const auto wait = fence->WaitCPU(fenceValue, Clock::now() + std::chrono::seconds(20));
        if (wait.status != uz::FenceWaitStatus::Signaled) Die("GPU wait");
        return Ms(start);
    };
    auto barrier = [&](uz::RHITextureHandle tex, State before, State after) {
        uz::RHIBarrierDesc desc{};
        desc.texture = tex; desc.stateBefore = before; desc.stateAfter = after;
        list->ResourceBarrier(&desc, 1);
    };
    auto bufferBarrier = [&](uz::RHIBufferHandle buf, State before, State after) {
        uz::RHIBarrierDesc desc{};
        desc.buffer = buf; desc.stateBefore = before; desc.stateAfter = after;
        list->ResourceBarrier(&desc, 1);
    };

    uint32_t step = 0;
    int frame = 0;
    double simMs = 0, drawMs = 0;
    for (const uint32_t until : {12u, 30u, 54u, 90u, 126u, 162u}) {
        Constants k{};
        k.count = kParticles; k.dt = kDt; k.size = kSize;
        auto push = [&] { list->SetRootConstants(0, reinterpret_cast<const uint32_t*>(&k), sizeof(k) / 4, 0); };

        for (; step < until; ++step) {
            simMs += submit([&] {
                bufferBarrier(particles, State::Common, State::UnorderedAccess);
                k.step = step; k.time = float(step) * kDt;
                k.particles = device->GetBufferUAVIndex(particles);
                list->SetPipeline(simulate);
                push();
                list->Dispatch((kParticles + 63) / 64, 1, 1);
                bufferBarrier(particles, State::UnorderedAccess, State::Common);
            });
        }

        drawMs += submit([&] {
            const uz::RHIViewport view{0, 0, float(kSize), float(kSize), 0, 1};
            const uz::RHIScissorRect rect{0, 0, int32_t(kSize), int32_t(kSize)};
            auto pass = [&](uz::RHITextureHandle target, bool clear, bool withDepth) {
                uz::RHIRenderPassDesc desc;
                desc.colorAttachmentCount = 1;
                desc.colorAttachments[0].texture = target;
                desc.colorAttachments[0].clear = clear;
                desc.hasDepth = withDepth;
                if (withDepth) { desc.depthAttachment.texture = depth; desc.depthAttachment.clear = true; }
                list->BeginRenderPass(desc);
                list->SetViewport(view);
                list->SetScissor(rect);
            };

            bufferBarrier(args, State::Common, State::UnorderedAccess);
            k.args = device->GetBufferUAVIndex(args);
            list->SetPipeline(writeArgs);
            push();
            list->Dispatch(1, 1, 1);
            bufferBarrier(args, State::UnorderedAccess, State::IndirectArgument);
            bufferBarrier(particles, State::Common, State::ShaderResource);

            k.time = float(until) * kDt;
            k.particles = device->GetBufferSRVIndex(particles);
            k.depth = device->GetTextureSRVIndex(depth);
            k.color = device->GetTextureSRVIndex(hdr);

            if (frame > 0) {
                barrier(hdr, State::ShaderResource, State::RenderTarget);
                barrier(depth, State::ShaderResource, State::DepthStencilWrite);
                barrier(ldr, State::CopySrc, State::RenderTarget);
            } else {
                barrier(hdr, State::Common, State::RenderTarget);
                barrier(ldr, State::Common, State::RenderTarget);
            }
            pass(hdr, true, true);
            list->SetPipeline(scene);
            push();
            list->Draw(6 + 32 * 4 * 6);
            list->EndRenderPass();

            barrier(depth, State::DepthStencilWrite, State::ShaderResource);
            pass(hdr, false, false);
            list->SetPipeline(ring);
            push();
            list->Draw(64 * 6);
            list->SetPipeline(sprites);
            push();
            list->SetIndexBuffer(indices, uz::RHIIndexFormat::Uint16);
            list->DrawIndexedIndirect(args, 0, 1, sizeof(uz::RHIDrawIndexedIndirectArgs));
            list->EndRenderPass();

            barrier(hdr, State::RenderTarget, State::ShaderResource);
            pass(ldr, true, false);
            list->SetPipeline(toneMap);
            push();
            list->Draw(3);
            list->EndRenderPass();

            barrier(ldr, State::RenderTarget, State::CopySrc);
            list->CopyTextureToBuffer(ldr, 0, readback, 0, rowPitch, 0);
            bufferBarrier(args, State::IndirectArgument, State::Common);
            bufferBarrier(particles, State::ShaderResource, State::Common);
        });

        std::vector<uint8_t> pixels(size_t{kSize} * kSize * 4);
        const auto* mapped = static_cast<const uint8_t*>(device->MapBuffer(readback));
        for (uint32_t y = 0; y < kSize; ++y) std::memcpy(&pixels[size_t{y} * kSize * 4], mapped + size_t{y} * rowPitch, kSize * 4);
        device->UnmapBuffer(readback);
        const std::string name = (out / ("frame_" + std::to_string(frame) + ".png")).string();
        if (!stbi_write_png(name.c_str(), kSize, kSize, 4, pixels.data(), kSize * 4)) Die("write " + name);
        ++frame;
    }

    std::printf("adapter %s\ndevice_ms %.0f\nshaders_ms %.0f\nsim_steps %u sim_ms_each %.3f\nframes %d draw_ms_each %.2f\nOK\n",
                device->GetAdapterName(), deviceMs, shaderMs, step, simMs / step, frame, drawMs / frame);
    device->DestroyCommandList(list);
    device->DestroyFence(fence);
    device->WaitIdle();
    for (const auto handle : {particles, args, indices, readback}) device->DestroyBuffer(handle);
    for (const auto handle : {hdr, depth, ldr}) device->DestroyTexture(handle);
    for (const auto handle : {simulate, writeArgs, scene, sprites, ring, toneMap}) device->DestroyPipeline(handle);
    device.reset();
    uz::LogShutdown();
    return 0;
}
