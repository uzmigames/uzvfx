#pragma once

#include "core/json.h"

#include <filesystem>

namespace uzvfx::selftest {

struct Options {
    std::filesystem::path out;  ///< Folder for the frames of the scene; empty writes none.
    bool validate = false;      ///< D3D12 debug layer; any message fails the test.
    bool cache = true;          ///< Shader cache beside the executable.
};

/// Checks the device, the shader compiler, the blend modes, a complete scene and the read-back.
/// The report has `passed`, one entry per check, the hash of every frame and the times.
json::Value Run(const Options& options);

}  // namespace uzvfx::selftest
