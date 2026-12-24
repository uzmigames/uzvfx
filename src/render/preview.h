#pragma once

// The preview: simulates an effect, draws it in the review scene, and measures it.

#include "package/package.h"
#include "package/validate.h"
#include "registry/registry.h"

#include <cstddef>
#include <filesystem>
#include <functional>
#include <vector>

namespace uzvfx::render {

inline constexpr uint32_t kSheetColumns = 4, kSheetCell = 384, kGameWidth = 1280, kGameHeight = 720;
inline constexpr uint32_t kChances = 8;

struct PreviewOptions {
    std::filesystem::path log;
    bool breakdown = false;  ///< Also draws every emitter and every layer switched off and on.
    bool cost = false;       ///< Also times the effect on the GPU, as a game shows it, and each emitter where it costs most.
    bool judge = false;      ///< Also looks at every step: is it seen, does it end, does its loop close. What is wrong is an error.
    bool validate = false;   ///< D3D12 debug layer; any message fails.
    /// If given, gets the light of each frame of the sheet as `SceneRenderer::Draw` gives it, of `kSheetCell` pixels on
    /// both sides. Frame 0 is the scene alone, and that of the sheet follow. `chance` 0 is the effect as it is; then the
    /// frames come again, `kChances` times, with other random numbers.
    std::function<void(uint32_t chance, size_t frame, const std::vector<std::byte>& light)> light = {};
};

/// Adds poster.png, sheet.png, game.png and report.json to `files`; when it fails, only the report.
/// `checked` must have passed.
Outcome Preview(const package::Package& package, const package::Validation& checked, const PreviewOptions& options, package::Files& files);

}  // namespace uzvfx::render
