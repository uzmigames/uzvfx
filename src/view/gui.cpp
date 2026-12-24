#include "view/gui.h"

#include <algorithm>
#include <cstring>

namespace uzvfx::view {

using namespace gpu;

namespace {

constexpr char kSource[] = {
#embed "../../shaders/view/gui.hlsl"
};

/// `Constants` of gui.hlsl.
struct Constants {
    uint32_t vertices = 0, indices = 0, picture = 0, firstIndex = 0;
    float originX = 0, originY = 0, scaleX = 0, scaleY = 0;
    uint32_t firstVertex = 0;
};

Texture& Of(ImTextureID id) { return *reinterpret_cast<Texture*>(static_cast<uintptr_t>(id)); }

}  // namespace

Gui::Gui(Device& device, Shaders& shaders) : m_device(device) {
    const std::string_view source(kSource, sizeof(kSource));
    DrawPipelineDesc desc;
    desc.name = "gui";
    desc.vertex = shaders.Create(device, {"gui.hlsl", source, "GuiVS", Stage::Vertex});
    desc.pixel = shaders.Create(device, {"gui.hlsl", source, "GuiPS", Stage::Pixel});
    desc.blend = BlendMode::Alpha;
    desc.color = Format::RGBA8Unorm;
    m_pipeline = CreateDrawPipeline(device, desc);
    ImGuiIO& io = ImGui::GetIO();
    io.BackendRendererName = "uzvfx";
    io.BackendFlags |= ImGuiBackendFlags_RendererHasVtxOffset | ImGuiBackendFlags_RendererHasTextures;
}

Gui::~Gui() {
    for (ImTextureData* texture : ImGui::GetPlatformIO().Textures) {
        if (!m_letters.contains(texture->UniqueID)) continue;
        texture->SetTexID(ImTextureID_Invalid);
        texture->SetStatus(ImTextureStatus_Destroyed);
    }
    ImGui::GetIO().BackendRendererName = nullptr;
    ImGui::GetIO().BackendFlags &= ~(ImGuiBackendFlags_RendererHasVtxOffset | ImGuiBackendFlags_RendererHasTextures);
}

void Gui::Prepare(const ImDrawData& data) {
    if (!data.Textures) return;
    for (ImTextureData* texture : *data.Textures) {
        if (texture->Status == ImTextureStatus_WantDestroy) {
            m_letters.erase(texture->UniqueID);
            texture->SetTexID(ImTextureID_Invalid);
            texture->SetStatus(ImTextureStatus_Destroyed);
        } else if (texture->Status != ImTextureStatus_OK) {
            // A new letter is rare, so the whole picture is made again.
            const std::span bytes(static_cast<const std::byte*>(texture->GetPixels()), static_cast<size_t>(texture->GetSizeInBytes()));
            const std::vector<std::byte> mip(bytes.begin(), bytes.end());
            auto group = std::make_unique<Group>(m_device);
            group->Fill([&] {
                Texture& made = m_device.CreateTexture("letters", static_cast<uint32_t>(texture->Width), static_cast<uint32_t>(texture->Height), Format::RGBA8Unorm, {&mip, 1});
                texture->SetTexID(Shown(made).GetTexID());
            });
            m_letters[texture->UniqueID] = std::move(group);
            texture->SetStatus(ImTextureStatus_OK);
        }
    }
}

void Gui::Draw(Commands& commands, const ImDrawData& data, Texture& target) {
    if (data.TotalIdxCount == 0) return;
    std::vector<ImDrawVert> vertices;
    std::vector<uint32_t> indices;
    for (const ImDrawList* list : data.CmdLists) {
        vertices.insert(vertices.end(), list->VtxBuffer.begin(), list->VtxBuffer.end());
        indices.insert(indices.end(), list->IdxBuffer.begin(), list->IdxBuffer.end());
        for (const ImDrawCmd& command : list->CmdBuffer) commands.Read(Of(command.GetTexID()));
    }
    Constants constants;
    constants.vertices = commands.Read(m_device.CreateBuffer("gui vertices", std::as_bytes(std::span(vertices)), sizeof(ImDrawVert), BufferUsage::StructuredBuffer));
    constants.indices = commands.Read(m_device.CreateBuffer("gui indices", std::as_bytes(std::span(indices)), sizeof(uint32_t), BufferUsage::StructuredBuffer));
    constants.originX = data.DisplayPos.x;
    constants.originY = data.DisplayPos.y;
    constants.scaleX = 2 / data.DisplaySize.x;
    constants.scaleY = -2 / data.DisplaySize.y;
    commands.BeginPass({.color = &target, .clearColor = true});
    uint32_t firstVertex = 0, firstIndex = 0;
    for (const ImDrawList* list : data.CmdLists) {
        for (const ImDrawCmd& command : list->CmdBuffer) {
            const auto inside = [](float at, float from, uint32_t most) { return static_cast<uint32_t>(std::clamp(at - from, 0.0f, static_cast<float>(most))); };
            const uint32_t left = inside(command.ClipRect.x, data.DisplayPos.x, target.width), right = inside(command.ClipRect.z, data.DisplayPos.x, target.width);
            const uint32_t top = inside(command.ClipRect.y, data.DisplayPos.y, target.height), bottom = inside(command.ClipRect.w, data.DisplayPos.y, target.height);
            if (command.UserCallback || right <= left || bottom <= top) continue;
            commands.Clip({left, top, right - left, bottom - top});
            constants.picture = commands.Read(Of(command.GetTexID()));
            constants.firstIndex = firstIndex + command.IdxOffset;
            constants.firstVertex = firstVertex + command.VtxOffset;
            commands.Draw(m_pipeline, constants, command.ElemCount);
        }
        firstVertex += static_cast<uint32_t>(list->VtxBuffer.Size);
        firstIndex += static_cast<uint32_t>(list->IdxBuffer.Size);
    }
    commands.EndPass();
}

}  // namespace uzvfx::view
