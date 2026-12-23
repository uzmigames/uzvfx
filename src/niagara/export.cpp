#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "niagara/export.h"

#include "core/files.h"
#include "core/json_access.h"

#include <windows.h>

#include <array>

namespace uzvfx::niagara {

namespace fs = std::filesystem;

namespace {

constexpr wchar_t kEngineVariable[] = L"UZVFX_UNREAL";

fs::path OwnFolder() {
    std::array<wchar_t, 32768> file;
    const DWORD length = GetModuleFileNameW(nullptr, file.data(), static_cast<DWORD>(file.size()));
    return fs::path(std::wstring(file.data(), length)).parent_path();
}

/// The Python that Unreal brings, so that nobody has to install one. Its folder has the name of its version.
fs::path PythonOf(const fs::path& engine) {
    std::error_code error;
    for (const fs::directory_entry& version : fs::directory_iterator(engine / "Engine/Binaries/ThirdParty/Python3", error)) {
        const fs::path program = version.path() / "Win64/python.exe";
        if (fs::is_regular_file(program, error)) return program;
    }
    throw InputError("--engine: " + Utf8(engine) + " is not a folder of Unreal with its Python");
}

/// In quotes, as Windows takes the arguments of a program apart again.
std::wstring Quoted(const std::wstring& argument) {
    std::wstring out = L"\"";
    size_t slashes = 0;
    for (const wchar_t c : argument) {
        if (c == L'"') out.append(slashes + 1, L'\\');
        slashes = c == L'\\' ? slashes + 1 : 0;
        out += c;
    }
    return out.append(slashes, L'\\') + L"\"";
}

struct Handle {
    HANDLE value = nullptr;
    Handle() = default;
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    ~Handle() { Close(); }
    void Close() {
        if (value) CloseHandle(value);
        value = nullptr;
    }
};

/// Runs a program to its end and returns what it wrote to its standard output. Its errors go where ours go.
std::string Output(const std::vector<std::wstring>& command) {
    std::wstring line;
    for (const std::wstring& argument : command) line += (line.empty() ? L"" : L" ") + Quoted(argument);

    SECURITY_ATTRIBUTES inherited{sizeof(SECURITY_ATTRIBUTES), nullptr, TRUE};
    Handle read, write, nothing;
    if (!CreatePipe(&read.value, &write.value, &inherited, 0) || !SetHandleInformation(read.value, HANDLE_FLAG_INHERIT, 0)) throw std::runtime_error("no pipe to another program");
    nothing.value = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &inherited, OPEN_EXISTING, 0, nullptr);
    STARTUPINFOW start{};
    start.cb = sizeof(start);
    start.dwFlags = STARTF_USESTDHANDLES;
    start.hStdInput = nothing.value;
    start.hStdOutput = write.value;
    start.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION made{};
    if (!CreateProcessW(nullptr, line.data(), nullptr, nullptr, TRUE, CREATE_NO_WINDOW, nullptr, nullptr, &start, &made)) throw std::runtime_error(Utf8(command[0]) + " does not start");
    Handle process, thread;
    process.value = made.hProcess;
    thread.value = made.hThread;
    write.Close();

    std::string text;
    std::array<char, 4096> part;
    for (DWORD count = 0; ::ReadFile(read.value, part.data(), static_cast<DWORD>(part.size()), &count, nullptr) && count > 0;) text.append(part.data(), count);
    WaitForSingleObject(process.value, INFINITE);
    return text;
}

/// Runs a script of targets/niagara with the plan and the files of the package.
json::Object Run(const char* name, const Plan& plan, const package::Files& files, const Destination& destination, const std::vector<std::wstring>& more) {
    std::error_code error;
    fs::path engine = destination.engine;
    if (engine.empty()) {
        std::array<wchar_t, 32768> value;
        engine = std::wstring(value.data(), GetEnvironmentVariableW(kEngineVariable, value.data(), static_cast<DWORD>(value.size())));
    }
    if (engine.empty()) throw InputError("--engine: say where Unreal is, here or in the environment variable UZVFX_UNREAL");
    if (destination.project.extension() != ".uproject" || !fs::is_regular_file(destination.project, error)) throw InputError("--project: " + Utf8(destination.project) + " is not a .uproject");
    if (!destination.folder.starts_with("/Game/")) throw InputError("--folder: must start with /Game/");
    const fs::path python = PythonOf(engine), script = OwnFolder() / "niagara" / name;

    const fs::path folder = fs::absolute(destination.project).parent_path() / "Saved/uzvfx", file = folder / "plan.json", assets = folder / "files";
    MakeFolder(folder);
    WriteFile(file, json::WriteReadable(plan.document));
    for (const char* list : {"textures", "meshes"}) {
        for (const json::Value& asset : json::AsArray(plan.document.at(list))) {
            const std::string& own = json::AsText(json::AsObject(asset).at("file"));
            MakeFolder((assets / PathFromUtf8(own)).parent_path());
            WriteFile(assets / PathFromUtf8(own), files.at(own));
        }
    }
    // -B: no files beside the scripts. -E and -s: nothing from the user's own Python.
    std::vector<std::wstring> command = {python.wstring(), L"-B", L"-E", L"-s", script.wstring(), file.wstring(), fs::absolute(destination.project).wstring(), L"--files",
                                         assets.wstring(), L"--folder", PathFromUtf8(destination.folder).wstring(), L"--engine", engine.wstring()};
    command.insert(command.end(), more.begin(), more.end());
    const std::string answer = Output(command);
    try {
        return std::get<json::Object>(json::Parse(answer).data);
    } catch (const std::exception&) {
        throw std::runtime_error(std::string(name) + " gave no answer");
    }
}

}  // namespace

json::Object Export(const Plan& plan, const package::Files& files, const Destination& destination) { return Run("export.py", plan, files, destination, {}); }

json::Object Photograph(const Plan& plan, const package::Files& files, const Destination& destination, const json::Object& shots, const fs::path& pictures) {
    const fs::path list = pictures / "shots.json";
    WriteFile(list, json::WriteReadable(shots));
    return Run("review.py", plan, files, destination, {L"--shots", fs::absolute(list).wstring(), L"--pictures", fs::absolute(pictures).wstring()});
}

}  // namespace uzvfx::niagara
