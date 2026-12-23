#include "package/package.h"

#include "core/files.h"
#include "core/json.h"
#include "core/sha256.h"

#include <algorithm>

namespace uzvfx::package {

namespace fs = std::filesystem;

namespace {

/// Files that people and `uzvfx preview` leave in the folder of an effect, and that the package does not need.
bool IsWorkingFile(std::string_view name) {
    return name.starts_with("sources/") || name == "preview/game.png" || name == "preview/breakdown.png" || name == "preview/preview.log";
}

Package ReadFolder(const fs::path& folder) {
    Package package;
    uint64_t total = 0;
    for (const fs::directory_entry& entry : fs::recursive_directory_iterator(folder)) {
        const std::string name = Utf8(entry.path().lexically_relative(folder));
        if (entry.is_symlink()) throw PackageError(name, "is a link");
        if (entry.is_directory()) continue;
        if (IsWorkingFile(name)) {
            package.leftOut.push_back(name);
            continue;
        }
        if (const std::string problem = NameProblem(name); !problem.empty()) throw PackageError(name, problem);
        if (entry.file_size() > kMaxFileBytes) throw PackageError(name, "is larger than " + std::to_string(kMaxFileBytes >> 20) + " MiB");
        total += entry.file_size();
        if (total > kMaxTotalBytes) throw PackageError("", "larger than " + std::to_string(kMaxTotalBytes >> 20) + " MiB");
        if (package.files.size() == kMaxEntries) throw PackageError("", "more than " + std::to_string(kMaxEntries) + " files");
        package.files.emplace(name, ReadFile(entry.path(), kMaxFileBytes));
    }
    std::sort(package.leftOut.begin(), package.leftOut.end());
    return package;
}

}  // namespace

Package Read(const fs::path& path) {
    std::error_code error;
    if (fs::is_directory(path, error)) return ReadFolder(path);
    if (path.extension() != kExtension) throw InputError(Utf8(path) + ": neither a folder nor a .uzvc file");
    return {ReadZip(ReadFile(path, kMaxTotalBytes + (uint64_t{1} << 20))), {}};
}

std::string Pack(const Package& package) {
    Files files = package.files;
    for (auto& [name, bytes] : files) {
        if (name.ends_with(".json")) bytes = json::WriteReadable(json::Parse(bytes));
    }
    return WriteZip(files);
}

void Unpack(const Package& package, const fs::path& folder) {
    std::error_code error;
    if (fs::exists(folder, error) && !(fs::is_directory(folder, error) && fs::is_empty(folder, error))) {
        throw InputError(Utf8(folder) + ": already exists and is not an empty folder");
    }
    for (const auto& [name, bytes] : package.files) {
        const fs::path file = folder / PathFromUtf8(name);
        fs::create_directories(file.parent_path());
        WriteFile(file, bytes);
    }
}

std::vector<std::string> UpdateHashes(const fs::path& folder) {
    const fs::path file = folder / "manifest.json";
    json::Value manifest = json::Parse(ReadFile(file, kMaxFileBytes));
    std::vector<std::string> changed;
    auto* root = std::get_if<json::Object>(&manifest.data);
    const auto assets = root ? root->find("assets") : json::Object::iterator{};
    if (!root || assets == root->end() || !assets->second.IsArray()) throw InputError("manifest.json: it has no list of assets");
    for (json::Value& item : std::get<json::Array>(assets->second.data)) {
        auto* asset = std::get_if<json::Object>(&item.data);
        if (!asset || !asset->contains("file") || !asset->at("file").IsString()) continue;
        const std::string& name = std::get<std::string>(asset->at("file").data);
        std::error_code error;
        if (!NameProblem(name).empty() || !fs::is_regular_file(folder / PathFromUtf8(name), error)) continue;
        const json::Value hash = Sha256Hex(ReadFile(folder / PathFromUtf8(name), kMaxFileBytes));
        if ((*asset)["sha256"] == hash) continue;
        (*asset)["sha256"] = hash;
        changed.push_back(name);
    }
    if (!changed.empty()) WriteFile(file, json::WriteReadable(manifest));
    return changed;
}

}  // namespace uzvfx::package
