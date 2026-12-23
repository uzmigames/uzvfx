#pragma once

// PNG pictures, over the vendored zlib.

#include <cstddef>
#include <cstdint>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>

namespace uzvfx {

/// The bytes are not a PNG that uzvfx can read.
class PngError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

struct Png {
    uint32_t width = 0;
    uint32_t height = 0;
    uint32_t channels = 0;  ///< 1 grey, 2 grey and alpha, 3 RGB, 4 RGBA.
    uint32_t bits = 0;      ///< Per channel: 8 or 16. Fewer bits are widened to 8.
    /// Rows without padding; 16-bit numbers have the high byte first, as in the file.
    std::string pixels;
};

/// The size and form of a picture, without its pixels. Throws `PngError`.
Png ReadPngHeader(std::string_view file);

/// Grey and RGB, with or without alpha. Throws `PngError` for a palette, interlacing or damage.
Png DecodePng(std::string_view file);

/// The bytes of a PNG file of 8 bits per channel. The same pixels give the same bytes.
std::string EncodePng(uint32_t width, uint32_t height, uint32_t channels, std::span<const std::byte> pixels);

}  // namespace uzvfx
