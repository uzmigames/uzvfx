#include "registry/registry.h"

#include "core/files.h"
#include "core/json_access.h"
#include "core/png.h"
#include "core/sha256.h"
#include "generate/generate.h"
#include "generate/simulate.h"
#include "gpu/core_log.h"
#include "gpu/device.h"
#include "niagara/export.h"
#include "niagara/review.h"
#include "package/package.h"
#include "package/validate.h"
#include "render/preview.h"
#include "selftest/selftest.h"

#include <optional>
#include <set>

namespace uzvfx {

namespace fs = std::filesystem;
using json::Array;
using json::Object;
using json::Value;
using package::Finding;
using package::Package;
using package::Validation;

namespace {

constexpr uint64_t kMaxSourceBytes = 1 << 20;

int64_t Count(size_t value) { return static_cast<int64_t>(value); }

Array ToJson(const std::vector<Finding>& findings) {
    Array out;
    for (const Finding& finding : findings) out.emplace_back(Object{{"file", finding.file}, {"path", finding.path}, {"message", finding.message}});
    return out;
}

Array ToJson(const std::vector<std::string>& items) { return Array(items.begin(), items.end()); }

/// A package that was read and checked. One that breaks the rules of the archive is an outcome too.
struct Checked {
    Package package;
    Validation validation;
    Outcome outcome;
};

Checked ReadAndCheck(const fs::path& input) {
    Checked checked;
    try {
        checked.package = package::Read(input);
        checked.validation = package::Validate(checked.package.files);
    } catch (const package::PackageError& error) {
        checked.validation.errors.push_back({error.file(), "", error.what()});
    }
    checked.outcome.passed = checked.validation.passed();
    checked.outcome.report["errors"] = ToJson(checked.validation.errors);
    checked.outcome.report["warnings"] = ToJson(checked.validation.warnings);
    return checked;
}

Outcome Validate(const Arguments& arguments) { return ReadAndCheck(PathFromUtf8(arguments.Text("input"))).outcome; }

Outcome Pack(const Arguments& arguments) {
    const fs::path input = PathFromUtf8(arguments.Text("input")), out = PathFromUtf8(arguments.Text("out"));
    if (out.extension() != package::kExtension) throw InputError("--out: the file must end in .uzvc");
    std::error_code error;
    if (!fs::is_directory(input, error)) throw InputError(Utf8(input) + ": not a folder");
    std::vector<std::string> updated;
    if (arguments.Has("update-hashes")) {
        try {
            updated = package::UpdateHashes(input);
        } catch (const json::ParseError&) {
            // The check below reports it with its place.
        }
    }
    Checked checked = ReadAndCheck(input);
    Object& report = checked.outcome.report;
    if (arguments.Has("update-hashes")) report["updated_hashes"] = ToJson(updated);
    if (!checked.outcome.passed) return std::move(checked.outcome);
    const std::string bytes = package::Pack(checked.package);
    // What is written must be readable: the same limits hold for the archive.
    package::ListZip(bytes);
    WriteFile(out, bytes);
    report["file"] = Utf8(out);
    report["bytes"] = Count(bytes.size());
    report["sha256"] = Sha256Hex(bytes);
    report["files"] = Count(checked.package.files.size());
    report["left_out"] = ToJson(checked.package.leftOut);
    return std::move(checked.outcome);
}

Outcome Unpack(const Arguments& arguments) {
    const fs::path input = PathFromUtf8(arguments.Text("input")), out = PathFromUtf8(arguments.Text("out"));
    std::error_code error;
    if (fs::is_directory(input, error)) throw InputError(Utf8(input) + ": already a folder");
    Checked checked = ReadAndCheck(input);
    if (!checked.outcome.passed) return std::move(checked.outcome);
    package::Unpack(checked.package, out);
    checked.outcome.report["folder"] = Utf8(out);
    checked.outcome.report["files"] = Count(checked.package.files.size());
    return std::move(checked.outcome);
}

Array Names(const Object& root, const char* section) {
    Array names;
    const auto found = root.find(section);
    if (found == root.end()) return names;
    for (const auto& [name, value] : std::get<Object>(found->second.data)) names.emplace_back(name);
    return names;
}

Outcome Inspect(const Arguments& arguments) {
    const fs::path input = PathFromUtf8(arguments.Text("input"));
    Checked checked = ReadAndCheck(input);
    Object& report = checked.outcome.report;
    if (!checked.outcome.passed) return std::move(checked.outcome);

    const Object& manifest = std::get<Object>(checked.validation.manifest.data);
    for (const char* field : {"id", "name", "category", "tags", "importance"}) report[field] = manifest.at(field);
    if (const Value* group = Find(manifest, "group")) report["group"] = *group;
    const Object& effect = std::get<Object>(checked.validation.effect.data);
    Array emitters;
    int64_t passes = 0;
    for (const Value& item : std::get<Array>(effect.at("emitters").data)) {
        const Object& emitter = std::get<Object>(item.data);
        Array kinds;
        for (const Value& renderer : std::get<Array>(emitter.at("render").data)) kinds.push_back(std::get<Object>(renderer.data).at("kind"));
        passes += Count(kinds.size());
        emitters.emplace_back(Object{{"id", emitter.at("id")}, {"phase", emitter.at("phase")}, {"importance", emitter.at("importance")}, {"render", std::move(kinds)}});
    }
    Array phases;
    for (const Value& phase : std::get<Array>(effect.at("phases").data)) phases.push_back(std::get<Object>(phase.data).at("id"));
    report["effect"] = Object{{"duration", effect.at("duration")},
                              {"loop", effect.at("loop")},
                              {"phases", std::move(phases)},
                              {"emitters", std::move(emitters)},
                              {"render_passes", passes},
                              {"materials", Names(effect, "materials")},
                              {"parameters", Names(effect, "parameters")},
                              {"attachments", Names(effect, "attachments")},
                              {"particles_at_most", checked.validation.particles}};

    Array files;
    int64_t total = 0;
    std::error_code error;
    if (fs::is_directory(input, error)) {
        for (const auto& [name, bytes] : checked.package.files) {
            files.emplace_back(Object{{"file", name}, {"bytes", Count(bytes.size())}});
            total += Count(bytes.size());
        }
    } else {
        const std::string archive = ReadFile(input, package::kMaxTotalBytes * 2);
        for (const package::ZipEntry& entry : package::ListZip(archive)) {
            files.emplace_back(Object{{"file", entry.name}, {"bytes", Count(entry.bytes)}, {"packed_bytes", Count(entry.packed)}});
            total += Count(entry.bytes);
        }
        report["packed_bytes"] = Count(archive.size());
        report["sha256"] = Sha256Hex(archive);
    }
    report["files"] = std::move(files);
    report["bytes"] = total;
    return std::move(checked.outcome);
}

Outcome Generate(const Arguments& arguments) {
    const fs::path input = PathFromUtf8(arguments.Text("input")), out = PathFromUtf8(arguments.Text("out"));
    if (out.extension() != ".png") throw InputError("--out: the file must end in .png");
    const std::string text = ReadFile(input, kMaxSourceBytes);
    std::vector<Finding> errors;
    Value source;
    try {
        source = json::Parse(text);
        for (const package::Problem& problem : generate::Check(source)) errors.push_back({Utf8(input), problem.path, problem.message});
    } catch (const json::ParseError& error) {
        errors.push_back({Utf8(input), "", "not valid JSON at byte " + std::to_string(error.offset()) + ": " + error.what()});
    }
    Outcome outcome;
    outcome.passed = errors.empty();
    outcome.report["errors"] = ToJson(errors);
    if (!outcome.passed) return outcome;
    if (generate::IsSimulation(source)) {
        const gpu::CoreLog log(gpu::ExecutableFolder() / "generate.log");
        gpu::Device device({});
        gpu::Shaders shaders(gpu::ExecutableFolder() / "shader-cache");
        const generate::Sheet sheet = generate::Simulate(device, shaders, source);
        const fs::path light = fs::path(out).replace_filename(out.stem().wstring() + L"_light.png");
        WriteFile(out, EncodePng(sheet.width, sheet.height, 4, sheet.body));
        WriteFile(light, EncodePng(sheet.width, sheet.height, 3, sheet.light));
        outcome.report["file"] = Utf8(out);
        outcome.report["light"] = Utf8(light);
        outcome.report["columns"] = int64_t{sheet.columns};
        outcome.report["rows"] = int64_t{sheet.rows};
        outcome.report["frames"] = int64_t{sheet.columns} * sheet.rows;
        outcome.report["loop"] = sheet.loop;
        outcome.report["color_space"] = "linear";
        return outcome;
    }
    const generate::Texture texture = generate::Make(source);
    const std::string bytes = EncodePng(texture.width, texture.height, texture.channels, texture.pixels);
    WriteFile(out, bytes);
    outcome.report["file"] = Utf8(out);
    outcome.report["bytes"] = Count(bytes.size());
    outcome.report["sha256"] = Sha256Hex(bytes);
    // What the manifest of the effect must say of it.
    outcome.report["color_space"] = texture.srgb ? "srgb" : "linear";
    outcome.report["tiling"] = texture.tiling;
    return outcome;
}

/// Of an earlier run: if this one fails, they must not look like its result.
void ForgetPictures(const fs::path& out) {
    std::error_code ignored;
    for (const char* name : {"poster.png", "sheet.png", "game.png", "breakdown.png", "unreal_sheet.png", "unreal_game.png", "unreal_row.png"}) fs::remove(out / name, ignored);
}

Outcome Preview(const Arguments& arguments) {
    Checked checked = ReadAndCheck(PathFromUtf8(arguments.Text("input")));
    if (!checked.outcome.passed) return std::move(checked.outcome);
    const fs::path out = PathFromUtf8(arguments.Text("out"));
    MakeFolder(out);
    ForgetPictures(out);
    package::Files files;
    Outcome outcome = render::Preview(checked.package, checked.validation, {.log = out / "preview.log", .breakdown = arguments.Has("breakdown"), .cost = arguments.Has("cost"), .validate = arguments.Has("validate")}, files);
    for (const auto& [name, bytes] : files) WriteFile(out / name, bytes);
    return outcome;
}

/// "Abyssal Brazier" from "abyssal-brazier".
std::string Words(std::string text) {
    bool start = true;
    for (char& c : text) {
        if (start && c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
        if (c == '-') c = ' ';
        start = c == ' ';
    }
    return text;
}

Outcome Publish(const Arguments& arguments) {
    const fs::path to = PathFromUtf8(arguments.Text("to"));
    std::error_code error;
    if (!fs::is_directory(to, error)) throw InputError("--to: " + Utf8(to) + " is not a folder");
    Checked checked = ReadAndCheck(PathFromUtf8(arguments.Text("input")));
    if (!checked.outcome.passed) return std::move(checked.outcome);

    // New pictures, because those in the package may be of an earlier state of the effect.
    package::Files pictures;
    const Outcome drawn = render::Preview(checked.package, checked.validation, {.log = gpu::ExecutableFolder() / "publish.log"}, pictures);
    Object& report = checked.outcome.report;
    for (const char* key : {"errors", "warnings"}) report[key] = drawn.report.at(key);
    checked.outcome.passed = drawn.passed;
    if (!drawn.passed) return std::move(checked.outcome);
    for (const char* name : {"poster.png", "sheet.png", "report.json"}) checked.package.files["preview/" + std::string(name)] = pictures.at(name);
    const std::string bytes = package::Pack(checked.package);
    package::ListZip(bytes);

    const Object& manifest = std::get<Object>(checked.validation.manifest.data);
    const std::string id = std::get<std::string>(manifest.at("id").data), name = id.substr(id.find('/') + 1);
    const fs::path folder = to / package::Shelf(manifest) / Words(name);
    MakeFolder(folder);
    // The package last: the catalogue lists what has one.
    WriteFile(folder / "preview.png", pictures.at("poster.png"));
    WriteFile(folder / "sheet.png", pictures.at("sheet.png"));
    WriteFile(folder / (name + std::string(package::kExtension)), bytes);
    report["folder"] = Utf8(folder);
    report["files"] = Array{"preview.png", "sheet.png", name + std::string(package::kExtension)};
    report["bytes"] = Count(bytes.size());
    report["sha256"] = Sha256Hex(bytes);
    return std::move(checked.outcome);
}

void WantNiagara(const Arguments& arguments) {
    if (arguments.Text("target") != "niagara") throw InputError("--target: 'niagara' is the only one so far");
}

/// What the target makes of the features that the effect uses.
void Describe(Object& report, const niagara::Plan& plan) {
    Array full, approximated, missing;
    for (const std::string& feature : plan.features) {
        const niagara::Capability& capability = niagara::Capabilities().at(feature);
        if (capability.support == niagara::Support::Full) full.emplace_back(feature);
        else (capability.support == niagara::Support::Approximate ? approximated : missing).emplace_back(Object{{"feature", feature}, {"note", capability.note}});
    }
    report["supported"] = std::move(full);
    report["approximated"] = std::move(approximated);
    report["missing"] = std::move(missing);
    Array masters;
    for (const Value& master : json::AsArray(plan.document.at("masters"))) masters.emplace_back(json::AsObject(master).at("name"));
    report["masters"] = std::move(masters);
}

/// The plan of the effect, or none and the reason in the outcome.
std::optional<niagara::Plan> PlanOf(Checked& checked, bool standIns = false) {
    if (!checked.outcome.passed) return {};
    try {
        niagara::Plan plan = niagara::MakePlan(checked.package.files, checked.validation, standIns);
        Describe(checked.outcome.report, plan);
        return plan;
    } catch (const package::PackageError& error) {
        checked.outcome.passed = false;
        checked.outcome.report["errors"] = Array{Object{{"file", error.file()}, {"path", ""}, {"message", error.what()}}};
        return {};
    }
}

Outcome Check(const Arguments& arguments) {
    WantNiagara(arguments);
    Checked checked = ReadAndCheck(PathFromUtf8(arguments.Text("input")));
    const std::optional<niagara::Plan> plan = PlanOf(checked, arguments.Has("stand-ins"));
    if (plan && arguments.Has("plan")) WriteFile(PathFromUtf8(arguments.Text("plan")), json::WriteReadable(plan->document));
    return std::move(checked.outcome);
}

niagara::Destination DestinationOf(const Arguments& arguments) {
    return {.engine = PathFromUtf8(arguments.Text("engine")), .project = PathFromUtf8(arguments.Text("project")), .folder = arguments.Has("folder") ? arguments.Text("folder") : "/Game/VFX"};
}

Outcome Export(const Arguments& arguments) {
    WantNiagara(arguments);
    Checked checked = ReadAndCheck(PathFromUtf8(arguments.Text("input")));
    const std::optional<niagara::Plan> plan = PlanOf(checked, arguments.Has("stand-ins"));
    if (!plan) return std::move(checked.outcome);
    Object& report = checked.outcome.report;
    const Object answer = niagara::Export(*plan, checked.package.files, DestinationOf(arguments));
    checked.outcome.passed = std::get<bool>(answer.at("passed").data);
    for (const char* key : {"systems", "over", "new_masters", "masters_in_project"}) {
        if (const Value* found = json::Find(answer, key)) report[key] = *found;
    }
    Array errors;
    for (const Value& problem : std::get<Array>(answer.at("problems").data)) errors.emplace_back(Object{{"file", arguments.Text("project")}, {"path", ""}, {"message", problem}});
    report["errors"] = std::move(errors);
    return std::move(checked.outcome);
}

Outcome Review(const Arguments& arguments) {
    const bool engine = arguments.Has("target");
    if (engine) WantNiagara(arguments);
    if (engine && !arguments.Has("project")) throw InputError("--project: the one that has the exported effect");
    Checked checked = ReadAndCheck(PathFromUtf8(arguments.Text("input")));
    const std::optional<niagara::Plan> plan = engine ? PlanOf(checked, true) : std::nullopt;
    if (!checked.outcome.passed) return std::move(checked.outcome);
    const fs::path out = PathFromUtf8(arguments.Text("out"));
    MakeFolder(out);
    ForgetPictures(out);
    package::Files files;
    niagara::Ours ours;
    render::PreviewOptions options{.log = out / "preview.log", .judge = true};
    if (engine) options.light = [&](uint32_t chance, size_t frame, const std::vector<std::byte>& light) { ours.Take(chance, frame, light); };
    Outcome outcome = render::Preview(checked.package, checked.validation, options, files);
    // What is broken in our own pictures is not worth the minute that Unreal takes.
    if (engine && outcome.passed) {
        niagara::Review(render::Load(checked.validation, checked.package.files), *plan, checked.package.files, DestinationOf(arguments), ours, outcome.report, files);
        outcome.passed = std::get<Array>(outcome.report.at("errors").data).empty();
        Object report = outcome.report;
        for (const char* key : {"adapter", "shaders", "times_ms"}) report.erase(key);
        files["report.json"] = json::WriteReadable(std::move(report));
    }
    for (const auto& [name, bytes] : files) WriteFile(out / name, bytes);
    return outcome;
}

Outcome Selftest(const Arguments& arguments) {
    selftest::Options options;
    options.out = PathFromUtf8(arguments.Text("out"));
    options.validate = arguments.Has("validate");
    options.cache = !arguments.Has("no-cache");
    return selftest::Run(options);
}

}  // namespace

const std::vector<Operation>& Operations() {
    using Kind = Parameter::Kind;
    static const Parameter kInput = {"input", Kind::Input, "a .uzvc file, or its folder form", true};
    static const Parameter kStandIns = {"stand-ins", Kind::Flag, "also what only the preview shows, such as the body that carries the effect; the review in an engine needs it"};
    static const std::vector<Operation> kOperations = {
        {"validate", "Checks every rule of the format, and names the field that breaks one.", {kInput}, Validate},
        {"pack",
         "Checks a folder and writes the single file. The same content gives the same bytes.",
         {{"input", Kind::Input, "the folder", true},
          {"out", Kind::Path, "the .uzvc file to write; replaced if it exists", true},
          {"update-hashes", Kind::Flag, "first writes the hash of every asset into the folder's manifest.json"}},
         Pack},
        {"unpack",
         "Checks a single file and writes its folder form.",
         {{"input", Kind::Input, "the .uzvc file", true}, {"out", Kind::Path, "a folder that is new or empty", true}},
         Unpack},
        {"inspect", "Describes an effect: identity, emitters, parameters, files and sizes.", {kInput}, Inspect},
        {"generate",
         "Makes a texture from its source: noise that repeats, masks, colour ramps and flow maps.",
         {{"input", Kind::Input, "a JSON file (schemas/texture.schema.json)", true}, {"out", Kind::Path, "the .png file to write; replaced if it exists", true}},
         Generate},
        {"preview",
         "Draws an effect in the review scene, and measures coverage, brightness, bounds and overdraw.",
         {kInput,
          {"out", Kind::Path, "a folder for poster.png, sheet.png, game.png and report.json", true},
          {"breakdown", Kind::Flag, "also breakdown.png: every emitter alone and missing, every layer missing"},
          {"cost", Kind::Flag, "also the milliseconds of the GPU at 1920 x 1080 from the camera of a game, and of each emitter"},
          {"validate", Kind::Flag, "with the D3D12 debug layer; any message fails"}},
         Preview},
        {"review",
         "Judges how an effect moves: it is seen, it ends, its loop closes, and it stays inside its bounds. With --target also inside an engine.",
         {kInput,
          {"out", Kind::Path, "a folder for the pictures and report.json", true},
          {"target", Kind::Text, "niagara: also the exported effect in Unreal, in the same scene"},
          {"project", Kind::Path, "the .uproject that it was exported to; not open in an editor"},
          {"folder", Kind::Text, "of the content; /Game/VFX by default"},
          {"engine", Kind::Path, "the folder of Unreal 5.9; else the environment variable UZVFX_UNREAL"}},
         Review},
        {"publish",
         "Draws an effect and puts it into a catalogue: <category>/<name>/, or Spells/<element>/<name>/, with the .uzvc, preview.png and sheet.png.",
         {kInput, {"to", Kind::Path, "the folder of the catalogue, which must exist; what the effect has there is replaced", true}},
         Publish},
        {"check",
         "Tells what an engine makes of an effect: supported, approximated or missing. Opens no engine.",
         {kInput, {"target", Kind::Text, "niagara", true}, {"plan", Kind::Path, "a file for the plan that the exporter would build"}, kStandIns},
         Check},
        {"export",
         "Builds an effect inside an engine, reads it back and compares. If anything is wrong, what was there stays.",
         {kInput,
          {"target", Kind::Text, "niagara", true},
          {"project", Kind::Path, "a .uproject with the plugins ToolsetRegistry and NiagaraToolsets; not open in an editor", true},
          {"folder", Kind::Text, "of the content; /Game/VFX by default"},
          kStandIns,
          {"engine", Kind::Path, "the folder of Unreal 5.9; else the environment variable UZVFX_UNREAL"}},
         Export},
        {"selftest",
         "Checks the GPU device, shaders, blend modes, drawing and read-back.",
         {{"out", Kind::Path, "a folder for the frames of the test scene and the log"},
          {"validate", Kind::Flag, "with the D3D12 debug layer; any message fails the test"},
          {"no-cache", Kind::Flag, "compiles every shader again"}},
         Selftest},
    };
    return kOperations;
}

Outcome Run(const Operation& operation, const Arguments& arguments) {
    Outcome outcome = operation.run(arguments);
    outcome.report["operation"] = operation.name;
    outcome.report["passed"] = outcome.passed;
    return outcome;
}

}  // namespace uzvfx
