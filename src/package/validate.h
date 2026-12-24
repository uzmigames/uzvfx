#pragma once

// Every rule of the format (docs/analysis/uzvfx-foundation/05-file-format.md): first the schemas, then
// what a schema cannot say, such as names that must exist, stages in order and files that match.

#include "core/json.h"
#include "package/zip.h"

#include <string>
#include <vector>

namespace uzvfx::package {

/// A rule that is broken: the file, the place in it as a JSON Pointer ("" for the file as a whole), and why.
struct Finding {
    std::string file;
    std::string path;
    std::string message;
};

struct Validation {
    std::vector<Finding> errors;
    /// Allowed, but often a mistake or expensive.
    std::vector<Finding> warnings;
    /// The parsed documents; null when they could not be read.
    json::Value manifest;
    json::Value effect;
    /// Most particles alive at once, estimated from spawn and life. 0 with errors.
    int64_t particles = 0;

    bool passed() const { return errors.empty(); }
};

Validation Validate(const Files& files);

/// Where an effect belongs: its category and, for a spell, its element: "Spells/Lightning".
std::string Shelf(const json::Object& manifest);

}  // namespace uzvfx::package
