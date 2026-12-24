#include "gpu/screen.h"

#include "gpu/commands.h"

namespace uzvfx::gpu {

Screen::Screen(Device& device, void* window, uint32_t width, uint32_t height) : m_device(device) {
    uz::RHISwapChainDesc desc;
    desc.windowHandle = window;
    desc.width = width;
    desc.height = height;
    m_chain = device.Rhi().CreateSwapChain(desc);
    if (!m_chain) throw GpuError("resource", "the window cannot show what the GPU draws");
}

Screen::~Screen() {
    m_device.Rhi().WaitIdle();
    m_device.Rhi().DestroySwapChain(m_chain);
}

Texture& Screen::Next() {
    m_next = {m_chain->GetCurrentBackBuffer(), m_chain->GetWidth(), m_chain->GetHeight(), m_chain->GetFormat(), State::Present};
    return m_next;
}

void Screen::Show() {
    if (m_next.state != State::Present) m_device.Submit([&](Commands& commands) { commands.Use(m_next, State::Present); });
    m_chain->Present(true);
}

void Screen::Resize(uint32_t width, uint32_t height) {
    if (width == 0 || height == 0 || (width == m_chain->GetWidth() && height == m_chain->GetHeight())) return;
    m_device.Rhi().WaitIdle();
    m_chain->Resize(width, height);
}

}  // namespace uzvfx::gpu
