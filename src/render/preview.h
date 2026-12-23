#pragma once

// `uzvfx preview`: simulates an effect, draws it in the review scene, and measures it.

#include "package/package.h"
#include "package/validate.h"
#include "registry/registry.h"

#include <filesystem>

namespace uzvfx::render {

struct PreviewOptions {
    std::filesystem::path out;  ///< Folder for the pictures, the report and the log.
    bool breakdown = false;     ///< Also draws every emitter and every layer switched off and on.
    bool validate = false;      ///< D3D12 debug layer; any message fails.
};

/// `checked` must have passed.
Outcome Preview(const package::Package& package, const package::Validation& checked, const PreviewOptions& options);

}  // namespace uzvfx::render
