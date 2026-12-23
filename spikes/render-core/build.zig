//! Feasibility spike: can the render core that UzPainter vendored from UzEngine draw effects?
//!
//! It compiles that copy in place (nothing is copied from or written to UzPainter) and links
//! `spike.cpp`, which draws one test effect off screen. Not product code.
//!
//!     zig build -Doptimize=ReleaseFast        (in this folder)
//!     zig-out/bin/spike.exe <output folder>

const std = @import("std");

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
const core_include_dirs = [_][]const u8{
    "",                "/engine/logging", "/engine/assertions", "/engine/profiling",  "/engine/math",
    "/engine/rhi",     "/engine/shader",  "/engine/paths",      "/platform/windows", "/engine/rhi/dx12",
    "/engine/rhi/vulkan",
};
const thirdparty_include_dirs = [_][]const u8{
    "spdlog/include",                  "tracy/public",         "directxmath/Inc",
    "spirv-reflect",                   "spirv-reflect/include", "vulkan-headers/include",
    "volk",                            "vma/include",          "d3d12ma/include",
    "d3d12ma/src",                     "directx-headers/include", "directx-headers/include/directx",
    "agility/build/native/include",    "dxc/inc",              "stb",
};
const spdlog_sources = [_][]const u8{
    "async.cpp",      "bundled_fmtlib_format.cpp", "cfg.cpp",          "color_sinks.cpp",
    "file_sinks.cpp", "spdlog.cpp",                "stdout_sinks.cpp",
};
const system_libraries = [_][]const u8{
    "d3d12", "dxgi", "dxguid", "dbghelp", "winmm", "xinput1_4", "shcore", "ole32", "shell32", "user32", "gdi32",
};
const flags = [_][]const u8{ "-std=c++23", "-DSPDLOG_COMPILED_LIB", "-DSPDLOG_WCHAR_FILENAMES" };

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{
        .default_target = .{ .cpu_arch = .x86_64, .os_tag = .windows, .abi = .gnu },
    });
    const optimize = b.standardOptimizeOption(.{});
    const painter = b.option([]const u8, "painter", "UzPainter checkout to read the core from") orelse "E:/UzmiGames/UzPainter";
    const thirdparty = b.fmt("{s}/thirdparty", .{painter});
    const core = b.fmt("{s}/uzengine-render-core", .{thirdparty});

    // Static library plus executable, as UzPainter links it: the executable takes only what it uses.
    const core_mod = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    const mod = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    for ([_]*std.Build.Module{ core_mod, mod }) |m| {
        for (core_include_dirs) |dir| m.addIncludePath(.{ .cwd_relative = b.fmt("{s}{s}", .{ core, dir }) });
        for (thirdparty_include_dirs) |dir| m.addIncludePath(.{ .cwd_relative = b.fmt("{s}/{s}", .{ thirdparty, dir }) });
        for (system_libraries) |name| m.linkSystemLibrary(name, .{});
    }

    core_mod.addCSourceFiles(.{ .root = .{ .cwd_relative = core }, .files = &core_sources, .flags = &flags });
    core_mod.addCSourceFiles(.{
        .root = .{ .cwd_relative = core },
        .files = &.{"engine/rhi/dx12/dx12_d3d12ma.cpp"},
        .flags = &(flags ++ [_][]const u8{"-fno-sanitize=undefined"}),
    });
    mod.addCSourceFiles(.{ .root = .{ .cwd_relative = core }, .files = &.{"engine/rhi/dx12/dx12_agility.cpp"}, .flags = &flags });
    core_mod.addCSourceFiles(.{ .root = .{ .cwd_relative = b.fmt("{s}/spdlog/src", .{thirdparty}) }, .files = &spdlog_sources, .flags = &flags });
    mod.addCSourceFiles(.{ .files = &.{"spike.cpp"}, .flags = &flags });
    mod.linkLibrary(b.addLibrary(.{ .linkage = .static, .name = "uzrendercore", .root_module = core_mod }));

    const exe = b.addExecutable(.{ .name = "spike", .root_module = mod });
    b.installArtifact(exe);
    const runtime = [_][2][]const u8{
        .{ "dxc/bin/x64/dxcompiler.dll", "dxcompiler.dll" },
        .{ "dxc/bin/x64/dxil.dll", "dxil.dll" },
        .{ "agility/build/native/bin/x64/D3D12Core.dll", "D3D12/D3D12Core.dll" },
        .{ "agility/build/native/bin/x64/d3d12SDKLayers.dll", "D3D12/d3d12SDKLayers.dll" },
    };
    for (runtime) |file| {
        b.getInstallStep().dependOn(&b.addInstallBinFile(.{ .cwd_relative = b.fmt("{s}/{s}", .{ thirdparty, file[0] }) }, file[1]).step);
    }
}
