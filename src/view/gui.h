#pragma once

// Draws Dear ImGui with our own drawing layer, so that the window has one device and one way to draw.

#include "gpu/commands.h"
#include "gpu/shaders.h"

#include <imgui.h>

#include <map>
#include <memory>

namespace uzvfx::view {

/// A picture of the device as Dear ImGui names it. It must live until the frame is drawn.
inline ImTextureRef Shown(gpu::Texture& texture) { return ImTextureRef(static_cast<ImTextureID>(reinterpret_cast<uintptr_t>(&texture))); }

class Gui {
public:
    /// The context of Dear ImGui must exist, and outlive this.
    Gui(gpu::Device& device, gpu::Shaders& shaders);
    ~Gui();
    Gui(const Gui&) = delete;
    Gui& operator=(const Gui&) = delete;

    /// Brings the letters up to date. Submits on its own, so before the commands of the frame.
    void Prepare(const ImDrawData& data);
    /// All of `target`. Its buffers belong to the group that the device fills now.
    void Draw(gpu::Commands& commands, const ImDrawData& data, gpu::Texture& target);

private:
    gpu::Device& m_device;
    uz::RHIPipelineHandle m_pipeline;
    std::map<int, std::unique_ptr<gpu::Group>> m_letters;
};

}  // namespace uzvfx::view
