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
    "thirdparty/spdlog/include",    "thirdparty/tracy/public",
    "thirdparty/spirv-reflect",     "thirdparty/spirv-reflect/include", "thirdparty/vulkan-headers/include",
    "thirdparty/volk",              "thirdparty/vma/include",         "thirdparty/d3d12ma/include",
    "thirdparty/d3d12ma/src",       "thirdparty/directx-headers/include", "thirdparty/directx-headers/include/directx",
    "thirdparty/agility/build/native/include", "thirdparty/dxc/inc",  "thirdparty/zlib",
    "thirdparty/imgui",
};
/// Always with -I: Zig looks into MinGW before the -isystem folders, and MinGW has a smaller directxmath.h.
const math_include = "thirdparty/directxmath/Inc";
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

const niagara_files = [_][]const u8{
    "assets.py",  "catalogue/ue-5.9.json", "export.py", "host.py", "job.py",
    "masters.py", "niagara.py",            "plan.py",   "review.py", "scene.py", "systems.py",
};

const zlib_sources = [_][]const u8{
    "adler32.c",  "compress.c", "crc32.c",   "deflate.c", "inffast.c", "inflate.c",
    "inftrees.c", "trees.c",    "uncompr.c", "zutil.c",
};

const imgui_sources = [_][]const u8{
    "imgui.cpp", "imgui_draw.cpp", "imgui_impl_win32.cpp", "imgui_tables.cpp", "imgui_widgets.cpp",
};
/// Of the program with a window. The command line has none of it.
const view_sources = [_][]const u8{
    "src/gpu/screen.cpp",
    "src/view/app.cpp",
    "src/view/app_ui.cpp",
    "src/view/gui.cpp",
    "src/view/orbit.cpp",
    "src/view/player.cpp",
    "src/view/shelf.cpp",
};

const own_sources = [_][]const u8{
    "src/core/files.cpp",
    "src/core/json.cpp",
    "src/core/png.cpp",
    "src/core/sha256.cpp",
    "src/core/xxhash64.cpp",
    "src/generate/generate.cpp",
    "src/generate/simulate.cpp",
    "src/gpu/commands.cpp",
    "src/gpu/core_log.cpp",
    "src/gpu/device.cpp",
    "src/gpu/shaders.cpp",
    "src/niagara/export.cpp",
    "src/niagara/materials.cpp",
    "src/niagara/plan.cpp",
    "src/niagara/review.cpp",
    "src/package/package.cpp",
    "src/package/schema.cpp",
    "src/package/validate.cpp",
    "src/package/zip.cpp",
    "src/registry/registry.cpp",
    "src/render/assets.cpp",
    "src/render/course.cpp",
    "src/render/effect.cpp",
    "src/render/preview.cpp",
    "src/render/renderer.cpp",
    "src/render/simulation.cpp",
    "src/render/snapshot.cpp",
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
    core_module.addIncludePath(b.path(math_include));
    for (core_includes) |dir| core_module.addIncludePath(b.path(dir));
    core_module.addCSourceFiles(.{ .root = b.path(core_root), .files = &core_sources, .flags = &core_flags });
    core_module.addCSourceFiles(.{
        .root = b.path(core_root),
        .files = &.{"engine/rhi/dx12/dx12_d3d12ma.cpp"},
        .flags = &(core_flags ++ [_][]const u8{"-fno-sanitize=undefined"}),
    });
    core_module.addCSourceFiles(.{ .root = b.path("thirdparty/spdlog/src"), .files = &spdlog_sources, .flags = &core_flags });
    core_module.addCSourceFiles(.{ .root = b.path("thirdparty/zlib"), .files = &zlib_sources, .flags = &.{"-std=c11"} });
    const core = b.addLibrary(.{ .linkage = .static, .name = "uzrendercore", .root_module = core_module });

    // Our own code once, for the program and for its tests.
    const own_module = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    addIncludes(b, own_module);
    addOwnSources(b, own_module, &own_sources);
    const own = b.addLibrary(.{ .linkage = .static, .name = "uzvfxcore", .root_module = own_module });

    const view_module = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    addIncludes(b, view_module);
    addOwnSources(b, view_module, &view_sources);
    // The gamepad of the backend would ask for another system library.
    view_module.addCSourceFiles(.{ .root = b.path("thirdparty/imgui"), .files = &imgui_sources, .flags = &.{ "-std=c++23", "-DIMGUI_IMPL_WIN32_DISABLE_GAMEPAD" } });
    const view = b.addLibrary(.{ .linkage = .static, .name = "uzvfxview", .root_module = view_module });

    const exe = addProgram(b, "uzvfx", "src/main.cpp", &.{ own, core }, target, optimize);
    b.installArtifact(exe);
    const viewer = addProgram(b, "uzvfx-view", "src/view/main.cpp", &.{ view, own, core }, target, optimize);
    // No console beside the window.
    viewer.subsystem = .Windows;
    viewer.root_module.addWin32ResourceFile(.{ .file = b.path("src/view/window.rc") });
    for ([_][]const u8{ "dwmapi", "imm32" }) |library| viewer.root_module.linkSystemLibrary(library, .{});
    b.installArtifact(viewer);
    for (runtime_files) |file| {
        b.getInstallStep().dependOn(&b.addInstallBinFile(b.path(file[0]), file[1]).step);
    }

    // What `uzvfx export` runs inside Unreal and around it.
    for (niagara_files) |file| {
        b.getInstallStep().dependOn(&b.addInstallBinFile(b.path(b.fmt("targets/niagara/{s}", .{file})), b.fmt("niagara/{s}", .{file})).step);
    }

    const tests = addProgram(b, "uzvfx-tests", "tests/native_tests.cpp", &.{ view, own, core }, target, optimize);
    // Beside the program, where the runtime DLLs are.
    const install_tests = b.addInstallArtifact(tests, .{});
    const run_tests = b.addSystemCommand(&.{ b.getInstallPath(.bin, "uzvfx-tests.exe"), "zig-out/native-tests" });
    run_tests.setCwd(b.path("."));
    run_tests.has_side_effects = true;
    run_tests.step.dependOn(&install_tests.step);
    run_tests.step.dependOn(b.getInstallStep());
    b.step("test", "Run the native tests").dependOn(&run_tests.step);

    const gate = b.step("gate", "Full quality gate");
    const lint = b.addSystemCommand(&.{ "python", "-m", "ruff", "check", "--no-cache", "tools", "tests", "targets", "library" });
    const types = b.addSystemCommand(&.{ "python", "-m", "mypy" });
    const vendored = b.addSystemCommand(&.{ "python", "tools/vendoring/vendor.py", "check" });
    for ([_]*std.Build.Step.Run{ lint, types, vendored }) |command| {
        command.setCwd(b.path("."));
        command.has_side_effects = true;
        gate.dependOn(&command.step);
    }
    gate.dependOn(&run_tests.step);
    // One process per file, side by side, each with its own folder for files.
    for ([_][]const u8{ "tests", "targets/niagara/tests" }) |tests_path| {
        var folder = b.build_root.handle.openDir(tests_path, .{ .iterate = true }) catch @panic("a folder of tests is missing");
        defer folder.close();
        var files = folder.iterate();
        while (files.next() catch @panic("a folder of tests cannot be read")) |file| {
            if (!std.mem.startsWith(u8, file.name, "test_") or !std.mem.endsWith(u8, file.name, ".py")) continue;
            const run = b.addSystemCommand(&.{ "python", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider" });
            run.addArgs(&.{ b.fmt("--basetemp=zig-out/pytest/{s}", .{std.fs.path.stem(file.name)}), b.fmt("{s}/{s}", .{ tests_path, file.name }) });
            run.setCwd(b.path("."));
            run.has_side_effects = true;
            run.step.dependOn(b.getInstallStep());
            gate.dependOn(&run.step);
        }
    }
}

/// Our sources, each with what it needs to be built again when something that it takes in changes.
fn addOwnSources(b: *std.Build, module: *std.Build.Module, files: []const []const u8) void {
    // Zig 0.15.2 knows the headers of the sources that it compiled for this library, but not of those that it took from
    // its cache: a change to a header would then leave old objects in it. With this it looks at each source again.
    const mark = b.addWriteFiles().add("headers.cpp", b.fmt("// {x}\n", .{hashOfHeaders(b)}));
    module.addCSourceFile(.{ .file = mark, .flags = &own_flags });
    for (files) |file| {
        // It does not know at all what comes in with `#embed`.
        var hash = std.hash.Wyhash.init(0);
        var embeds = false;
        var rest: []const u8 = read(b, file);
        while (std.mem.indexOf(u8, rest, "#embed \"")) |at| {
            rest = rest[at + "#embed \"".len ..];
            const name = rest[0..std.mem.indexOfScalar(u8, rest, '"').?];
            hash.update(read(b, b.pathJoin(&.{ std.fs.path.dirname(file).?, name })));
            embeds = true;
        }
        const flags = if (embeds) b.dupeStrings(&(own_flags ++ [_][]const u8{b.fmt("-DUZVFX_EMBEDS=0x{x}", .{hash.final()})})) else &own_flags;
        module.addCSourceFile(.{ .file = b.path(file), .flags = flags });
    }
}

fn hashOfHeaders(b: *std.Build) u64 {
    var sum: u64 = 0;
    for ([_][]const u8{ "src", core_root }) |root| {
        var folder = b.build_root.handle.openDir(root, .{ .iterate = true }) catch |err| std.debug.panic("{s}: {t}", .{ root, err });
        defer folder.close();
        var files = folder.walk(b.allocator) catch @panic("out of memory");
        defer files.deinit();
        while (files.next() catch |err| std.debug.panic("{s}: {t}", .{ root, err })) |entry| {
            if (entry.kind != .file or !std.mem.endsWith(u8, entry.basename, ".h")) continue;
            sum +%= std.hash.Wyhash.hash(std.hash.Wyhash.hash(0, entry.path), read(b, b.pathJoin(&.{ root, entry.path })));
        }
    }
    return sum;
}

fn read(b: *std.Build, path: []const u8) []const u8 {
    return b.build_root.handle.readFileAlloc(b.allocator, path, 1 << 24) catch |err| std.debug.panic("{s}: {t}", .{ path, err });
}

fn addIncludes(b: *std.Build, module: *std.Build.Module) void {
    module.addIncludePath(b.path("src"));
    module.addIncludePath(b.path(math_include));
    for (core_includes) |dir| module.addSystemIncludePath(b.path(dir));
}

fn addProgram(
    b: *std.Build,
    name: []const u8,
    main_source: []const u8,
    libraries: []const *std.Build.Step.Compile,
    target: std.Build.ResolvedTarget,
    optimize: std.builtin.OptimizeMode,
) *std.Build.Step.Compile {
    const module = b.createModule(.{ .target = target, .optimize = optimize, .link_libc = true, .link_libcpp = true });
    addIncludes(b, module);
    addOwnSources(b, module, &.{main_source});
    // Exports the Agility SDK version and folder, so it belongs to the executable and not to the library.
    module.addCSourceFiles(.{ .root = b.path(core_root), .files = &.{"engine/rhi/dx12/dx12_agility.cpp"}, .flags = &core_flags });
    for (system_libraries) |library| module.linkSystemLibrary(library, .{});
    for (libraries) |library| module.linkLibrary(library);
    return b.addExecutable(.{ .name = name, .root_module = module });
}
