// uzvfx: command dispatch. No command opens a window.
// Exit status: 0 passed, 1 invalid input, 2 a check failed.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "core/json.h"
#include "selftest/selftest.h"

#include <windows.h>
#include <shellapi.h>

#include <cstdio>
#include <exception>
#include <filesystem>
#include <string>
#include <vector>

namespace {

constexpr int kPassed = 0, kInvalidInput = 1, kFailed = 2;

constexpr char kUsage[] =
    "uzvfx <command>\n"
    "\n"
    "  selftest [--out <folder>] [--validate] [--no-cache]\n"
    "      Checks the GPU device, shaders, blend modes, drawing and read-back. Prints a JSON report.\n"
    "      --out       also writes the frames of the test scene and the log there\n"
    "      --validate  with the D3D12 debug layer; any message fails the test\n"
    "      --no-cache  compiles every shader again\n"
    "\n"
    "Exit status: 0 passed, 1 invalid input, 2 a check failed.\n";

int InvalidInput(const std::string& reason) {
    std::fprintf(stderr, "uzvfx: %s\n\n%s", reason.c_str(), kUsage);
    return kInvalidInput;
}

std::string Utf8(const std::wstring& text) {
    const std::u8string utf8 = std::filesystem::path(text).u8string();
    return {utf8.begin(), utf8.end()};
}

int Selftest(const std::vector<std::wstring>& arguments) {
    uzvfx::selftest::Options options;
    for (size_t i = 0; i < arguments.size(); ++i) {
        if (arguments[i] == L"--out" && i + 1 < arguments.size()) options.out = arguments[++i];
        else if (arguments[i] == L"--validate") options.validate = true;
        else if (arguments[i] == L"--no-cache") options.cache = false;
        else return InvalidInput("selftest: unexpected '" + Utf8(arguments[i]) + "'");
    }
    const uzvfx::json::Value report = uzvfx::selftest::Run(options);
    std::printf("%s\n", uzvfx::json::WriteCanonical(report).c_str());
    const auto& root = std::get<uzvfx::json::Object>(report.data);
    return std::get<bool>(root.at("passed").data) ? kPassed : kFailed;
}

}  // namespace

int main() {
    int count = 0;
    wchar_t** raw = CommandLineToArgvW(GetCommandLineW(), &count);
    const std::vector<std::wstring> arguments(raw, raw + count);
    LocalFree(raw);
    try {
        if (arguments.size() < 2) return InvalidInput("a command is needed");
        const std::wstring& command = arguments[1];
        if (command == L"--help" || command == L"-h") {
            std::fputs(kUsage, stdout);
            return kPassed;
        }
        if (command == L"selftest") return Selftest({arguments.begin() + 2, arguments.end()});
        return InvalidInput("unknown command '" + Utf8(command) + "'");
    } catch (const std::exception& error) {
        std::fprintf(stderr, "uzvfx: %s\n", error.what());
        return kFailed;
    }
}
