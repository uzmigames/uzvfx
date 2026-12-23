#include "gpu/png.h"

#define STB_IMAGE_WRITE_STATIC
#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STBI_WRITE_NO_STDIO
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunused-function"
#include "stb_image_write.h"
#pragma clang diagnostic pop

#include <fstream>
#include <stdexcept>
#include <string>

namespace uzvfx::gpu {

void WritePng(const std::filesystem::path& file, uint32_t width, uint32_t height, std::span<const std::byte> rgba) {
    if (rgba.size() != size_t{width} * height * 4) throw std::invalid_argument("WritePng: size mismatch");
    std::string encoded;
    const auto append = [](void* context, void* data, int size) {
        static_cast<std::string*>(context)->append(static_cast<const char*>(data), static_cast<size_t>(size));
    };
    const int written = stbi_write_png_to_func(append, &encoded, static_cast<int>(width), static_cast<int>(height), 4, rgba.data(), static_cast<int>(width * 4));
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    out.write(encoded.data(), static_cast<std::streamsize>(encoded.size()));
    if (!written || !out.flush()) throw std::runtime_error("cannot write " + file.string());
}

}  // namespace uzvfx::gpu
