#pragma once

// A `.uzvc` in memory, from the single file or from its folder form, and back.

#include "package/zip.h"

#include <filesystem>
#include <string>
#include <vector>

namespace uzvfx::package {

inline constexpr std::string_view kExtension = ".uzvc";

struct Package {
    Files files;
    /// Working files of a folder: `sources/`, and the parts of `preview/` that never enter the package.
    std::vector<std::string> leftOut;
};

/// Reads a `.uzvc` or a folder. Throws `InputError` when there is nothing to read, and `PackageError`
/// when the content breaks the rules of names and sizes.
Package Read(const std::filesystem::path& path);

/// The bytes of the single file. JSON files get their one readable form, so the way they were typed does
/// not change the result. Throws `json::ParseError` if one of them is not JSON.
std::string Pack(const Package& package);

/// Writes the files into `folder`, which must be new or empty (`InputError`).
void Unpack(const Package& package, const std::filesystem::path& folder);

/// Writes the hash of every asset into the manifest of a package folder. Returns the files whose hash
/// changed. Assets whose file does not exist are left alone.
std::vector<std::string> UpdateHashes(const std::filesystem::path& folder);

}  // namespace uzvfx::package
