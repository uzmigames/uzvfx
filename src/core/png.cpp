#include "core/png.h"

#include "zlib.h"

#include <cstdlib>

namespace uzvfx {

namespace {

constexpr std::string_view kSignature = "\x89PNG\r\n\x1a\n";
constexpr uint32_t kMaxSide = 8192;

uint32_t BigEndian(std::string_view bytes, size_t at) {
    uint32_t value = 0;
    for (size_t i = 0; i < 4; ++i) value = value << 8 | static_cast<unsigned char>(bytes[at + i]);
    return value;
}

void AppendBigEndian(std::string& out, uint32_t value) {
    for (int shift = 24; shift >= 0; shift -= 8) out += static_cast<char>(value >> shift);
}

void AppendChunk(std::string& out, std::string_view kind, std::string_view data) {
    AppendBigEndian(out, static_cast<uint32_t>(data.size()));
    const size_t start = out.size();
    out.append(kind).append(data);
    AppendBigEndian(out, static_cast<uint32_t>(crc32(0, reinterpret_cast<const Bytef*>(out.data() + start), static_cast<uInt>(out.size() - start))));
}

/// Undoes the filter of one row in place. `before` is the row above, or null.
void Unfilter(uint8_t filter, uint8_t* row, const uint8_t* before, size_t bytes, size_t step) {
    for (size_t i = 0; i < bytes; ++i) {
        const int left = i >= step ? row[i - step] : 0, up = before ? before[i] : 0, corner = before && i >= step ? before[i - step] : 0;
        int guess = 0;
        switch (filter) {
            case 0: return;
            case 1: guess = left; break;
            case 2: guess = up; break;
            case 3: guess = (left + up) / 2; break;
            case 4: {
                const int p = left + up - corner, a = std::abs(p - left), b = std::abs(p - up), c = std::abs(p - corner);
                guess = a <= b && a <= c ? left : b <= c ? up : corner;
                break;
            }
            default: throw PngError("has an unknown row filter");
        }
        row[i] = static_cast<uint8_t>(row[i] + guess);
    }
}

}  // namespace

Png ReadPngHeader(std::string_view file) {
    if (file.size() < 33 || !file.starts_with(kSignature) || file.substr(12, 4) != "IHDR") throw PngError("is not a PNG file");
    Png png;
    png.width = BigEndian(file, 16);
    png.height = BigEndian(file, 20);
    const int depth = file[24], type = file[25];
    if (png.width == 0 || png.height == 0 || png.width > kMaxSide || png.height > kMaxSide) throw PngError("must have 1 to 8192 pixels on each side");
    png.channels = type == 0 ? 1 : type == 2 ? 3 : type == 4 ? 2 : type == 6 ? 4 : 0;
    if (png.channels == 0) throw PngError("has a palette; only grey and RGB, with or without alpha, are accepted");
    const bool narrow = type == 0 && (depth == 1 || depth == 2 || depth == 4);
    if (depth != 8 && depth != 16 && !narrow) throw PngError("has an unknown number of bits");
    if (file[28] != 0) throw PngError("is interlaced; save it without interlacing");
    png.bits = depth == 16 ? 16 : 8;
    return png;
}

Png DecodePng(std::string_view file) {
    Png png = ReadPngHeader(file);
    const int depth = file[24];
    const bool narrow = depth < 8;
    std::string packed;
    for (size_t at = 33;;) {
        if (at + 12 > file.size()) throw PngError("ends in the middle");
        const size_t size = BigEndian(file, at);
        if (size > file.size() - at - 12) throw PngError("ends in the middle");
        const std::string_view kind = file.substr(at + 4, 4);
        if (kind == "IDAT") packed.append(file.substr(at + 8, size));
        if (kind == "IEND") break;
        at += size + 12;
    }
    const size_t row = (size_t{png.width} * png.channels * static_cast<size_t>(depth) + 7) / 8;
    const size_t step = std::max<size_t>(1, png.channels * static_cast<size_t>(depth) / 8);
    std::string lines((row + 1) * png.height, '\0');
    uLongf size = static_cast<uLongf>(lines.size());
    if (uncompress(reinterpret_cast<Bytef*>(lines.data()), &size, reinterpret_cast<const Bytef*>(packed.data()), static_cast<uLong>(packed.size())) != Z_OK ||
        size != lines.size()) {
        throw PngError("has damaged pixels");
    }
    auto* data = reinterpret_cast<uint8_t*>(lines.data());
    png.pixels.reserve(narrow ? size_t{png.width} * png.height : row * png.height);
    const uint8_t* before = nullptr;
    for (uint32_t y = 0; y < png.height; ++y) {
        uint8_t* line = data + (row + 1) * y + 1;
        Unfilter(line[-1], line, before, row, step);
        before = line;
        if (!narrow) {
            png.pixels.append(reinterpret_cast<const char*>(line), row);
            continue;
        }
        const uint32_t bits = static_cast<uint32_t>(depth), most = (1u << bits) - 1;
        for (uint32_t x = 0; x < png.width; ++x) {
            const uint32_t value = line[x * bits / 8] >> (8 - bits - x * bits % 8) & most;
            png.pixels += static_cast<char>(value * 255 / most);
        }
    }
    return png;
}

std::string EncodePng(uint32_t width, uint32_t height, uint32_t channels, std::span<const std::byte> pixels) {
    const size_t row = size_t{width} * channels;
    if (channels < 1 || channels > 4 || pixels.size() != row * height) throw std::invalid_argument("EncodePng: size mismatch");
    // Every row as the difference from the one above: good for renders and noise, and one pass.
    std::string lines((row + 1) * height, '\0');
    for (uint32_t y = 0; y < height; ++y) {
        char* line = lines.data() + (row + 1) * y;
        const std::byte* here = pixels.data() + row * y;
        *line++ = 2;
        const std::byte* above = y > 0 ? here - row : nullptr;
        for (size_t i = 0; i < row; ++i) line[i] = static_cast<char>(std::to_integer<int>(here[i]) - (above ? std::to_integer<int>(above[i]) : 0));
    }
    uLongf size = compressBound(static_cast<uLong>(lines.size()));
    std::string packed(size, '\0');
    if (compress2(reinterpret_cast<Bytef*>(packed.data()), &size, reinterpret_cast<const Bytef*>(lines.data()), static_cast<uLong>(lines.size()), 6) != Z_OK) {
        throw std::runtime_error("PNG pixels not compressed");
    }
    packed.resize(size);
    std::string header;
    AppendBigEndian(header, width);
    AppendBigEndian(header, height);
    header += '\x08';
    header += channels == 1 ? '\0' : channels == 2 ? '\x04' : channels == 3 ? '\x02' : '\x06';
    header.append(3, '\0');
    std::string file(kSignature);
    AppendChunk(file, "IHDR", header);
    AppendChunk(file, "IDAT", packed);
    AppendChunk(file, "IEND", {});
    return file;
}

}  // namespace uzvfx
