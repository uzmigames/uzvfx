#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>

namespace uzvfx::gpu {

/// Writes RGBA texels of 8 bits per channel as PNG; the same texels give the same bytes.
/// Throws `std::runtime_error` when the file cannot be written.
void WritePng(const std::filesystem::path& file, uint32_t width, uint32_t height, std::span<const std::byte> rgba);

}  // namespace uzvfx::gpu
