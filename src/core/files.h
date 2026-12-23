#pragma once

// Whole files in memory, and the error for input that cannot be used.

#include <cstdint>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <string_view>

namespace uzvfx {

/// What the caller gave cannot be used: a path that does not exist, a wrong extension, a folder in the way.
/// The command line answers with exit status 1.
class InputError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

std::string Utf8(const std::filesystem::path& path);
std::filesystem::path PathFromUtf8(std::string_view text);

/// Creates the folder for the results, if it is not there. Throws `InputError` when it cannot.
void MakeFolder(const std::filesystem::path& folder);

/// The bytes of a file. Throws `InputError` when it cannot be read or is larger than `limit`.
std::string ReadFile(const std::filesystem::path& file, uint64_t limit);

/// Writes beside `file` and puts it in place in one step. Throws `std::runtime_error`.
void WriteFile(const std::filesystem::path& file, std::string_view bytes);

}  // namespace uzvfx
