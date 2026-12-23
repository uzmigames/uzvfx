#pragma once

// Checks a JSON value against one of schemas/*.schema.json: the part of JSON Schema 2020-12 that they
// use, and four keywords of our own that say what a plain schema cannot:
//
//     "x-ref": "curve"       the string names a curve (parameter, attachment, phase, emitter, material,
//                            mesh, texture, layer); the caller checks that it exists
//     "x-components": 3      number of values that the curve or parameter must have
//     "x-least": 0           no value of that curve or parameter may be below this
//     "x-ascending": true    the items of the list may not decrease; lists are compared item by item
//
// A keyword that is not implemented is refused when the schema is loaded, so nothing goes unchecked.

#include "core/json.h"

#include <map>
#include <optional>
#include <regex>
#include <string>
#include <string_view>
#include <vector>

namespace uzvfx::package {

/// A rule that the value breaks, at a JSON Pointer such as "/emitters/0/life".
struct Problem {
    std::string path;
    std::string message;
};

/// A name that must exist somewhere else.
struct Reference {
    std::string path;
    std::string kind;
    std::string name;
    int components = 0;  ///< 0: any.
    std::optional<double> least;
};

class Schema {
public:
    /// Throws `std::logic_error` for a keyword or a `$ref` it does not know.
    explicit Schema(std::string_view text);

    struct Result {
        std::vector<Problem> problems;
        std::vector<Reference> references;
    };
    Result Check(const json::Value& value) const;

private:
    struct Visit;
    void Load(const json::Value& schema);
    const json::Object& Resolve(const json::Object& schema) const;
    std::string Title(const json::Object& schema) const;

    json::Value m_root;
    std::map<std::string, std::regex, std::less<>> m_patterns;
};

/// `path` with one more step, escaped as RFC 6901 asks.
std::string Step(const std::string& path, std::string_view key);
std::string Step(const std::string& path, size_t index);

}  // namespace uzvfx::package
