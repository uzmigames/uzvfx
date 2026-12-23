//! UzVFX build. Zig 0.15.2, C++23, Windows x64.
//!
//!     zig build              uzvfx.exe and its runtime files in zig-out/bin
//!     zig build test         native tests
//!     zig build gate         full quality gate: warnings as errors, lint, vendored files, tests, selftest

const std = @import("std");
const builtin = @import("builtin");

comptime {
    const wanted = std.SemanticVersion{ .major = 0, .minor = 15, .patch = 2 };
    if (builtin.zig_version.order(wanted) != .eq) @compileError("UzVFX builds with Zig 0.15.2 exactly");
}

const core_root = "thirdparty/uzengine-render-core";
const core_flags = [_][]const u8{ "-std=c++23", "-DSPDLOG_COMPILED_LIB", "-DSPDLOG_WCHAR_FILENAMES" };
const own_flags = core_flags ++ [_][]const u8{ "-Wall", "-Wextra", "-Wshadow", "-Werror", "-Wno-c23-extensions" };

const core_sources = [_][]const u8{
    "engine/assertions/engine_assert.cpp",
    "engine/logging/log.cpp",
    "engine/math/mat4.cpp",
    "engine/math/quaternion.cpp",
    "engine/math/transform.cpp",
    "engine/math/vector2.cpp",
    "engine/math/vector3.cpp",
    "engine/math/vector4.cpp",
    "engine/paths/paths.cpp",
    "engine/profiling/profiler.cpp",
    "engine/rhi/dx12/dx12_buffer_creation.cpp",
    "engine/rhi/dx12/dx12_command_list.cpp",
    "engine/rhi/dx12/dx12_descriptor_allocator.cpp",
    "engine/rhi/dx12/dx12_device.cpp",
    "engine/rhi/dx12/dx12_fence.cpp",
    "engine/rhi/dx12/dx12_gpu_breadcrumbs.cpp",
    "engine/rhi/dx12/dx12_gpu_profiler.cpp",
    "engine/rhi/dx12/dx12_guids.cpp",
    "engine/rhi/dx12/dx12_pso_creation.cpp",
    "engine/rhi/dx12/dx12_swapchain.cpp",
    "engine/rhi/dx12/dx12_texture_creation.cpp",
    "engine/rhi/rhi_config.cpp",
    "engine/rhi/rhi_factory.cpp",
    "engine/rhi/vulkan/vulkan_command_list.cpp",
    "engine/rhi/vulkan/vulkan_device.cpp",
    "engine/rhi/vulkan/vulkan_fence.cpp",
    "engine/rhi/vulkan/vulkan_gpu_profiler.cpp",
    "engine/rhi/vulkan/vulkan_resources.cpp",
    "engine/rhi/vulkan/vulkan_swapchain.cpp",
    "engine/shader/shader_cache.cpp",
    "engine/shader/shader_compiler.cpp",
    "platform/windows/crash_handler.cpp",
    "platform/windows/file_system.cpp",
    "platform/windows/input.cpp",
    "platform/windows/platform_window.cpp",
    "platform/windows/stack_walker.cpp",
};
const spdlog_sources = [_][]const u8{
    "async.cpp",      "bundled_fmtlib_format.cpp", "cfg.cpp",          "color_sinks.cpp",
    "file_sinks.cpp", "spdlog.cpp",                "stdout_sinks.cpp",
};
const core_includes = [_][]const u8{
    core_root,                      core_root ++ "/engine/logging",   core_root ++ "/engine/assertions",
    core_root ++ "/engine/math",    core_root ++ "/engine/profiling", core_root ++ "/engine/rhi",
    core_root ++ "/engine/shader",  core_root ++ "/engine/paths",     core_root ++ "/platform/windows",
    core_root ++ "/engine/rhi/dx12", core_root ++ "/engine/rhi/vulkan",
    "thirdparty/spdlog/include",    "thirdparty/tracy/public",        "thirdparty/directxmath/Inc",
    "thirdparty/spirv-reflect",     "thirdparty/spirv-reflect/include", "thirdparty/vulkan-headers/include",
    "thirdparty/volk",              "thirdparty/vma/include",         "thirdparty/d3d12ma/include",
    "thirdparty/d3d12ma/src",       "thirdparty/directx-headers/include", "thirdparty/directx-headers/include/directx",
    "thirdparty/agility/build/native/include", "thirdparty/dxc/inc",  "thirdparty/stb",
};
const system_libraries = [_][]const u8{
    "d3d12", "dxgi", "dxguid", "dbghelp", "winmm", "xinput1_4", "shcore", "ole32", "shell32", "user32", "gdi32",
};
/// Loaded at run time from the folder of the executable.
const runtime_files = [_][2][]const u8{
    .{ "thirdparty/dxc/bin/x64/dxcompiler.dll", "dxcompiler.dll" },
    .{ "thirdparty/dxc/bin/x64/dxil.dll", "dxil.dll" },
    .{ "thirdparty/agility/build/native/bin/x64/D3D12Core.dll", "D3D12/D3D12Core.dll" },
    .{ "thirdparty/agility/build/native/bin/x64/d3d12SDKLayers.dll", "D3D12/d3d12SDKLayers.dll" },
};

const own_sources = [_][]const u8{
    "src/core/json.cpp",
    "src/core/xxhash64.cpp",
    "src/gpu/commands.cpp",
    "src/gpu/core_log.cpp",
    "src/gpu/device.cpp",
    "src/gpu/png.cpp",
    "src/gpu/shaders.cpp",
    "src/selftest/scene.cpp",
    "src/selftest/selftest.cpp",
};

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{
        .default_target = .{ .cpu_arch = .x86_64, .os_tag = .windows, .abi = .gnu },
    });
    const optimize = b.option(std.builtin.OptimizeMode, "optimize", "Debug, ReleaseSafe, ReleaseFast (default), ReleaseSmall") orelse .ReleaseFast;

    // The core is a static library: with its sources compiled straight into the executable, the process
    // aborts while the DX12 device is created (docs/analysis/uzvfx-foundation/12-render-base.md, F-038).
    const core_module = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    for (core_includes) |dir| core_module.addIncludePath(b.path(dir));
    core_module.addCSourceFiles(.{ .root = b.path(core_root), .files = &core_sources, .flags = &core_flags });
    core_module.addCSourceFiles(.{
        .root = b.path(core_root),
        .files = &.{"engine/rhi/dx12/dx12_d3d12ma.cpp"},
        .flags = &(core_flags ++ [_][]const u8{"-fno-sanitize=undefined"}),
    });
    core_module.addCSourceFiles(.{ .root = b.path("thirdparty/spdlog/src"), .files = &spdlog_sources, .flags = &core_flags });
    const core = b.addLibrary(.{ .linkage = .static, .name = "uzrendercore", .root_module = core_module });

    const exe = addProgram(b, "uzvfx", "src/main.cpp", core, target, optimize);
    b.installArtifact(exe);
    for (runtime_files) |file| {
        b.getInstallStep().dependOn(&b.addInstallBinFile(b.path(file[0]), file[1]).step);
    }

    const tests = addProgram(b, "uzvfx-tests", "tests/native_tests.cpp", core, target, optimize);
    // Beside the program, where the runtime DLLs are.
    const install_tests = b.addInstallArtifact(tests, .{});
    const run_tests = b.addSystemCommand(&.{ b.getInstallPath(.bin, "uzvfx-tests.exe"), "zig-out/native-tests" });
    run_tests.setCwd(b.path("."));
    run_tests.has_side_effects = true;
    run_tests.step.dependOn(&install_tests.step);
    run_tests.step.dependOn(b.getInstallStep());
    b.step("test", "Run the native tests").dependOn(&run_tests.step);

    const gate = b.step("gate", "Full quality gate");
    const lint = b.addSystemCommand(&.{ "python", "-m", "ruff", "check", "--no-cache", "tools", "tests" });
    const types = b.addSystemCommand(&.{ "python", "-m", "mypy" });
    const vendored = b.addSystemCommand(&.{ "python", "tools/vendoring/vendor.py", "check" });
    const python_tests = b.addSystemCommand(&.{ "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests" });
    for ([_]*std.Build.Step.Run{ lint, types, vendored, python_tests }) |command| {
        command.setCwd(b.path("."));
        command.has_side_effects = true;
    }
    python_tests.step.dependOn(b.getInstallStep());
    for ([_]*std.Build.Step{ &lint.step, &types.step, &vendored.step, &run_tests.step, &python_tests.step }) |step| {
        gate.dependOn(step);
    }
}

fn addProgram(
    b: *std.Build,
    name: []const u8,
    main_source: []const u8,
    core: *std.Build.Step.Compile,
    target: std.Build.ResolvedTarget,
    optimize: std.builtin.OptimizeMode,
) *std.Build.Step.Compile {
    const module = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    module.addIncludePath(b.path("src"));
    for (core_includes) |dir| module.addSystemIncludePath(b.path(dir));
    module.addCSourceFiles(.{ .files = &own_sources, .flags = &own_flags });
    module.addCSourceFiles(.{ .files = &.{main_source}, .flags = &own_flags });
    // Exports the Agility SDK version and folder, so it belongs to the executable and not to the library.
    module.addCSourceFiles(.{ .root = b.path(core_root), .files = &.{"engine/rhi/dx12/dx12_agility.cpp"}, .flags = &core_flags });
    for (system_libraries) |library| module.linkSystemLibrary(library, .{});
    module.linkLibrary(core);
    return b.addExecutable(.{ .name = name, .root_module = module });
}
