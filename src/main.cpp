// uzvfx: the command line of the operation registry. No operation opens a window.
// Exit status: 0 passed, 1 invalid input, 2 a check failed.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "core/files.h"
#include "registry/registry.h"

#include <windows.h>
#include <shellapi.h>

#include <algorithm>
#include <cstdio>
#include <exception>
#include <string>
#include <vector>

namespace {

using uzvfx::InputError;
using uzvfx::Operation;
using uzvfx::Parameter;

constexpr int kPassed = 0, kInvalidInput = 1, kFailed = 2;

std::string Usage(const Operation& operation) {
    std::string line = "  uzvfx " + operation.name, details;
    for (const Parameter& parameter : operation.parameters) {
        std::string form = parameter.kind == Parameter::Kind::Input ? "<" + parameter.name + ">" : "--" + parameter.name;
        if (parameter.kind == Parameter::Kind::Path) form += " <path>";
        if (parameter.kind == Parameter::Kind::Text) form += " <text>";
        line += parameter.required ? " " + form : " [" + form + "]";
        form.resize(std::max<size_t>(form.size() + 1, 18), ' ');
        details += "      " + form + parameter.help + "\n";
    }
    return line + "\n    " + operation.summary + "\n" + details;
}

std::string Usage() {
    std::string text = "uzvfx <operation> ...\n\n";
    for (const Operation& operation : uzvfx::Operations()) text += Usage(operation) + "\n";
    return text + "Every operation prints a JSON report. Exit status: 0 passed, 1 invalid input, 2 a check failed.\n";
}

uzvfx::Arguments Read(const Operation& operation, const std::vector<std::string>& given) {
    uzvfx::json::Object values;
    for (size_t i = 0; i < given.size(); ++i) {
        const bool named = given[i].starts_with("--");
        const auto parameter = std::find_if(operation.parameters.begin(), operation.parameters.end(), [&](const Parameter& p) {
            return named ? p.kind != Parameter::Kind::Input && given[i] == "--" + p.name : p.kind == Parameter::Kind::Input && !values.contains(p.name);
        });
        if (parameter == operation.parameters.end()) throw InputError("unexpected '" + given[i] + "'");
        if (values.contains(parameter->name)) throw InputError("'" + given[i] + "' is given twice");
        if (parameter->kind == Parameter::Kind::Flag) values[parameter->name] = true;
        else if (!named) values[parameter->name] = given[i];
        else if (i + 1 < given.size()) values[parameter->name] = given[++i];
        else throw InputError("'" + given[i] + "' needs a value");
    }
    for (const Parameter& parameter : operation.parameters) {
        if (parameter.required && !values.contains(parameter.name)) throw InputError("'" + parameter.name + "' is missing");
    }
    return uzvfx::Arguments(std::move(values));
}

}  // namespace

int main() {
    int count = 0;
    wchar_t** raw = CommandLineToArgvW(GetCommandLineW(), &count);
    std::vector<std::string> given;
    for (int i = 1; i < count; ++i) {
        const std::u8string text = std::filesystem::path(raw[i]).u8string();
        given.emplace_back(text.begin(), text.end());
    }
    LocalFree(raw);

    if (!given.empty() && (given[0] == "--help" || given[0] == "-h")) {
        std::fputs(Usage().c_str(), stdout);
        return kPassed;
    }
    const auto& operations = uzvfx::Operations();
    const auto operation = std::find_if(operations.begin(), operations.end(), [&](const Operation& o) { return !given.empty() && o.name == given[0]; });
    if (operation == operations.end()) {
        std::fprintf(stderr, "uzvfx: %s\n\n%s", given.empty() ? "an operation is needed" : ("unknown operation '" + given[0] + "'").c_str(), Usage().c_str());
        return kInvalidInput;
    }
    try {
        const uzvfx::Outcome outcome = uzvfx::Run(*operation, Read(*operation, {given.begin() + 1, given.end()}));
        std::fputs(uzvfx::json::WriteReadable(outcome.report).c_str(), stdout);
        return outcome.passed ? kPassed : kFailed;
    } catch (const InputError& error) {
        std::fprintf(stderr, "uzvfx %s: %s\n\n%s", operation->name.c_str(), error.what(), Usage(*operation).c_str());
        return kInvalidInput;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "uzvfx %s: %s\n", operation->name.c_str(), error.what());
        return kFailed;
    }
}
