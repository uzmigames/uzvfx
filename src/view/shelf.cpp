#include "view/shelf.h"

#include "core/files.h"
#include "core/json_access.h"
#include "view/orbit.h"

#include <algorithm>
#include <map>

namespace uzvfx::view {

namespace fs = std::filesystem;

namespace {

constexpr int kDeepest = 4;  ///< Folders in folders.

void Find(const fs::path& folder, int depth, std::map<fs::path, fs::path>& found) {
    std::error_code none;
    for (const fs::directory_entry& entry : fs::directory_iterator(folder, fs::directory_options::skip_permission_denied, none)) {
        const fs::path& path = entry.path();
        if (IsEffect(path)) {
            fs::path& kept = found[path.parent_path() / path.stem()];
            if (kept.empty() || TimeOf(path) > TimeOf(kept)) kept = path;
        } else if (depth > 0 && entry.is_directory(none)) {
            Find(path, depth - 1, found);
        }
    }
}

Entry Describe(const fs::path& path, FileTime time) {
    Entry entry{path, time, Utf8(path.stem()), {}, 0, false};
    try {
        const package::Package package = package::Read(path);
        const json::Value manifest = json::Parse(package.files.at("manifest.json")), effect = json::Parse(package.files.at("effect.json"));
        entry.name = json::AsText(json::AsObject(manifest).at("name"));
        entry.category = package::Shelf(json::AsObject(manifest));
        entry.seconds = json::AsNumber(json::AsObject(effect).at("duration"));
        entry.loop = std::get<bool>(json::AsObject(effect).at("loop").data);
    } catch (const std::exception&) {
        entry.category = "Not readable";
    }
    return entry;
}

}  // namespace

bool IsEffect(const fs::path& path) {
    std::error_code none;
    if (fs::is_directory(path, none)) return fs::exists(path / "manifest.json", none) && fs::exists(path / "effect.json", none);
    return path.extension() == package::kExtension && fs::is_regular_file(path, none);
}

FileTime TimeOf(const fs::path& effect) {
    std::error_code none;
    FileTime newest = fs::last_write_time(effect, none);
    if (none) return {};
    if (!fs::is_directory(effect, none)) return newest;
    for (const fs::directory_entry& entry : fs::recursive_directory_iterator(effect, fs::directory_options::skip_permission_denied, none)) {
        std::error_code gone;
        const FileTime time = entry.last_write_time(gone);
        // What is written into preview/ is about the effect and not of it.
        if (!gone && !Utf8(entry.path().lexically_relative(effect)).starts_with("preview")) newest = std::max(newest, time);
    }
    return newest;
}

std::vector<Entry> List(const fs::path& folder, const std::vector<Entry>& known) {
    std::map<fs::path, fs::path> found;
    Find(folder, kDeepest, found);
    std::vector<Entry> entries;
    for (const auto& [name, path] : found) {
        const FileTime time = TimeOf(path);
        const auto same = std::find_if(known.begin(), known.end(), [&](const Entry& entry) { return entry.path == path && entry.time == time; });
        entries.push_back(same != known.end() ? *same : Describe(path, time));
    }
    std::sort(entries.begin(), entries.end(), [](const Entry& a, const Entry& b) { return std::tie(a.category, a.name, a.path) < std::tie(b.category, b.name, b.path); });
    return entries;
}

const std::string& Opened::Text(std::string_view field) const {
    static const std::string kNothing;
    const json::Value* found = checked.manifest.IsObject() ? json::Find(json::AsObject(checked.manifest), field) : nullptr;
    return found && found->IsString() ? json::AsText(*found) : kNothing;
}

std::unique_ptr<Opened> Open(const fs::path& effect) {
    auto opened = std::make_unique<Opened>();
    opened->path = effect;
    opened->time = TimeOf(effect);
    try {
        opened->package = package::Read(effect);
        opened->checked = package::Validate(opened->package.files);
        if (!opened->checked.passed()) {
            const package::Finding& first = opened->checked.errors.front();
            throw package::PackageError(first.file, first.path + ": " + first.message);
        }
        opened->effect = render::Load(opened->checked, opened->package.files);
        opened->assets = render::LoadAssets(opened->effect, opened->package.files);
        opened->course = render::RunThrough(opened->effect, opened->checked.particles, opened->assets.sizes);
        opened->problem = opened->course.problem;
    } catch (const package::PackageError& error) {
        opened->problem = error.file() + (error.file().empty() ? "" : ": ") + error.what();
    } catch (const std::exception& error) {
        opened->problem = error.what();
    }
    return opened;
}

Sketch Draft(const fs::path& effect, float aspect) {
    Sketch sketch{Open(effect), {}, {}};
    const Opened& opened = *sketch.opened;
    if (!opened.problem.empty() || opened.course.alive.empty()) return sketch;
    const render::Course& course = opened.course;
    const auto end = course.alive.begin() + std::min<int64_t>(course.last, static_cast<int64_t>(course.alive.size()));
    const auto most = std::max_element(course.alive.begin() + std::min<int64_t>(course.first, end - course.alive.begin() - 1), end);
    render::Simulation simulation(opened.effect, course.cycles);
    while (simulation.Steps() <= most - course.alive.begin()) simulation.Step();
    sketch.camera = HeroView(course.body, aspect, opened.effect.OnCreature()).Look(aspect);
    sketch.recorder = std::make_unique<render::Recorder>(opened.effect, opened.assets.sizes, sketch.camera.forward);
    sketch.recorder->Take(simulation);
    return sketch;
}

}  // namespace uzvfx::view
