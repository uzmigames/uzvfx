#pragma once

// The preview: simulates an effect, draws it in the review scene, and measures it.

#include "package/package.h"
#include "package/validate.h"
#include "registry/registry.h"

#include <filesystem>

namespace uzvfx::render {

struct PreviewOptions {
    std::filesystem::path log;
    bool breakdown = false;  ///< Also draws every emitter and every layer switched off and on.
    bool judge = false;      ///< Also looks at every step: is it seen, does it end, does its loop close. What is wrong is an error.
    bool validate = false;   ///< D3D12 debug layer; any message fails.
};

/// Adds poster.png, sheet.png, game.png and report.json to `files`; when it fails, only the report.
/// `checked` must have passed.
Outcome Preview(const package::Package& package, const package::Validation& checked, const PreviewOptions& options, package::Files& files);

}  // namespace uzvfx::render
