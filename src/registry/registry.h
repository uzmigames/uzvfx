#pragma once

// What uzvfx can do, each operation once: name, parameters, help and code. The command line is made from
// this list, and the MCP server of phase 3 will be too.

#include "core/json.h"

#include <functional>
#include <string>
#include <vector>

namespace uzvfx {

struct Parameter {
    enum class Kind {
        Input,  ///< A path given by position; required.
        Path,   ///< `--name <path>`
        Text,   ///< `--name <text>`
        Flag,   ///< `--name`
    };
    std::string name;
    Kind kind = Kind::Flag;
    std::string help;
    bool required = false;
};

/// The parameters given by the caller, by name: a path or a text as text, a flag as true.
class Arguments {
public:
    explicit Arguments(json::Object values) : m_values(std::move(values)) {}
    bool Has(std::string_view name) const { return m_values.contains(name); }
    /// Empty when it was not given.
    std::string Text(std::string_view name) const {
        const auto found = m_values.find(name);
        return found == m_values.end() ? std::string() : std::get<std::string>(found->second.data);
    }

private:
    json::Object m_values;
};

/// `report` always has `operation` and `passed`.
struct Outcome {
    bool passed = true;
    json::Object report;
};

struct Operation {
    std::string name;
    std::string summary;
    std::vector<Parameter> parameters;
    /// Throws `InputError` when the arguments cannot be used.
    std::function<Outcome(const Arguments&)> run;
};

const std::vector<Operation>& Operations();

/// Runs an operation and completes its report.
Outcome Run(const Operation& operation, const Arguments& arguments);

}  // namespace uzvfx
