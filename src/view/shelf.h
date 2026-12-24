#pragma once

// The effects of a folder, and one of them read from disk and made ready to draw. No GPU, and nothing shared, so any
// thread may do it.

#include "package/package.h"
#include "package/validate.h"
#include "render/course.h"

#include <filesystem>
#include <memory>
#include <string>
#include <vector>

namespace uzvfx::view {

using FileTime = std::filesystem::file_time_type;

/// An effect in the list.
struct Entry {
    std::filesystem::path path;  ///< The .uzvc, or its folder form.
    FileTime time;
    std::string name, category;
    double seconds = 0;
    bool loop = false;
};

/// A .uzvc file, or a folder with an effect in it.
bool IsEffect(const std::filesystem::path& path);
/// The newest change of any of its files.
FileTime TimeOf(const std::filesystem::path& effect);

/// The effects of a folder and of the folders in it, by category and name. Where a .uzvc and a folder have the same name,
/// the newer one. `known` saves reading again what has not changed. What cannot be read is listed under its file name.
std::vector<Entry> List(const std::filesystem::path& folder, const std::vector<Entry>& known);

struct Opened {
    std::filesystem::path path;
    FileTime time;
    package::Package package;
    package::Validation checked;
    render::Effect effect;
    render::Assets assets;
    render::Course course;
    std::string problem;  ///< Why it cannot be drawn; then only the path and the time are right.

    const std::string& Text(std::string_view field) const;  ///< Of the manifest.
};
std::unique_ptr<Opened> Open(const std::filesystem::path& effect);

/// The moment with the most particles, seen near, for a small picture.
struct Sketch {
    std::unique_ptr<Opened> opened;
    render::Camera camera;
    std::unique_ptr<render::Recorder> recorder;  ///< Null when there is nothing to draw.
};
Sketch Draft(const std::filesystem::path& effect, float aspect);

}  // namespace uzvfx::view
