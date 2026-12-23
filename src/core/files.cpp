#include "core/files.h"

#include <fstream>

namespace uzvfx {

namespace fs = std::filesystem;

std::string Utf8(const fs::path& path) {
    const std::u8string text = path.generic_u8string();
    return {text.begin(), text.end()};
}

fs::path PathFromUtf8(std::string_view text) { return fs::path(std::u8string(text.begin(), text.end())); }

void MakeFolder(const fs::path& folder) {
    std::error_code error;
    fs::create_directories(folder, error);
    if (!fs::is_directory(folder, error)) throw InputError(Utf8(folder) + ": not a folder, and none can be created there");
}

std::string ReadFile(const fs::path& file, uint64_t limit) {
    std::error_code error;
    const uint64_t size = fs::file_size(file, error);
    if (error || !fs::is_regular_file(file, error)) throw InputError(Utf8(file) + ": not a readable file");
    if (size > limit) throw InputError(Utf8(file) + ": larger than " + std::to_string(limit) + " bytes");
    std::string bytes(size, '\0');
    std::ifstream in(file, std::ios::binary);
    if (!in.read(bytes.data(), static_cast<std::streamsize>(size))) throw InputError(Utf8(file) + ": not a readable file");
    return bytes;
}

void WriteFile(const fs::path& file, std::string_view bytes) {
    fs::path partial = file;
    partial += ".partial";
    std::error_code error;
    {
        std::ofstream out(partial, std::ios::binary | std::ios::trunc);
        out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        if (!out.flush()) error = std::make_error_code(std::errc::io_error);
    }
    if (!error) fs::rename(partial, file, error);
    if (!error) return;
    const std::string reason = error.message();
    fs::remove(partial, error);
    throw std::runtime_error(Utf8(file) + ": not written: " + reason);
}

}  // namespace uzvfx
