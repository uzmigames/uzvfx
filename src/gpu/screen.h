#pragma once

// What the device shows in a window. Only the program with a window uses it.

#include "gpu/device.h"

namespace uzvfx::gpu {

class Screen {
public:
    /// `window` is an HWND. Must go before the device.
    Screen(Device& device, void* window, uint32_t width, uint32_t height);
    ~Screen();
    Screen(const Screen&) = delete;
    Screen& operator=(const Screen&) = delete;

    /// The picture to draw next.
    Texture& Next();
    /// Shows it. Waits for the display.
    void Show();
    void Resize(uint32_t width, uint32_t height);

private:
    Device& m_device;
    uz::IRHISwapChain* m_chain = nullptr;
    Texture m_next;
};

}  // namespace uzvfx::gpu
