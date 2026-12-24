// uzvfx-view: a window to look at effects while they move. `uzvfx` itself never opens one.
//
//     uzvfx-view [effect or folder]
//     uzvfx-view [effect or folder] --screenshot <file.png> [--size 1600x900] [--time <seconds>] [--set night|day|review]
//                [--camera near|review|game] [--panels] [--validate]
//
// With --screenshot there is no window. Exit status: 0 done, 1 invalid input, 2 it could not be drawn.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "core/files.h"
#include "core/png.h"
#include "gpu/core_log.h"
#include "gpu/screen.h"
#include "view/app.h"

#include <imgui_impl_win32.h>

#include <windows.h>
#include <dwmapi.h>
#include <shellapi.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <optional>

extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND window, UINT message, WPARAM w, LPARAM l);

namespace {

namespace fs = std::filesystem;
using namespace uzvfx;
using render::Look;
using view::App;

struct Options {
    fs::path input, screenshot;
    uint32_t width = 1600, height = 900;
    double time = 0;
    Look::Set set = Look::Set::Night;
    App::View camera = App::View::Hero;
    bool panels = false, validate = false;
};

template <class T, size_t kCount>
T OneOf(const std::array<std::pair<const char*, T>, kCount>& choices, const std::string& name, const std::string& value) {
    for (const auto& [text, meaning] : choices) {
        if (value == text) return meaning;
    }
    throw InputError("'" + value + "' is no value of " + name);
}

Options Read(const std::vector<std::string>& given) {
    Options options;
    for (size_t i = 0; i < given.size(); ++i) {
        const std::string& name = given[i];
        const auto value = [&]() -> const std::string& {
            if (++i == given.size()) throw InputError("'" + name + "' needs a value");
            return given[i];
        };
        if (name == "--screenshot") options.screenshot = PathFromUtf8(value());
        else if (name == "--size") {
            if (std::sscanf(value().c_str(), "%ux%u", &options.width, &options.height) != 2 || std::min(options.width, options.height) < 64 || std::max(options.width, options.height) > 7680) throw InputError("--size is given as 1600x900");
        } else if (name == "--time") options.time = std::atof(value().c_str());
        else if (name == "--set") options.set = OneOf(std::array{std::pair{"night", Look::Set::Night}, std::pair{"day", Look::Set::Day}, std::pair{"review", Look::Set::Review}}, name, value());
        else if (name == "--camera") options.camera = OneOf(std::array{std::pair{"near", App::View::Hero}, std::pair{"review", App::View::Review}, std::pair{"game", App::View::Game}}, name, value());
        else if (name == "--panels") options.panels = true;
        else if (name == "--validate") options.validate = true;
        else if (name.starts_with("--") || !options.input.empty()) throw InputError("unexpected '" + name + "'");
        else options.input = PathFromUtf8(name);
    }
    if (options.input.empty()) options.input = gpu::ExecutableFolder().parent_path() / "library";
    else if (!fs::exists(options.input)) throw InputError("'" + Utf8(options.input) + "' does not exist");
    options.input = fs::absolute(options.input).lexically_normal();
    if (!options.input.has_filename()) options.input = options.input.parent_path();
    return options;
}

/// Dear ImGui with the letters of Windows.
struct Interface {
    Interface() {
        ImGui::CreateContext();
        ImGuiIO& io = ImGui::GetIO();
        io.IniFilename = nullptr;
        constexpr char kLetters[] = "C:/Windows/Fonts/segoeui.ttf";
        if (fs::exists(kLetters)) io.Fonts->AddFontFromFileTTF(kLetters);
    }
    ~Interface() { ImGui::DestroyContext(); }
};

int Screenshot(const Options& options) {
    if (!options.screenshot.has_filename()) throw InputError("--screenshot needs the name of a file");
    if (options.screenshot.has_parent_path()) MakeFolder(options.screenshot.parent_path());
    gpu::CoreLog log(fs::path(options.screenshot).replace_extension("log"));
    std::vector<std::byte> rgba;
    std::string problem;
    {
        const Interface letters;
        gpu::Device device({.validation = options.validate});
        gpu::Shaders shaders(gpu::ExecutableFolder() / "shader-cache");
        gpu::Texture& target = device.CreateTexture("window", options.width, options.height, gpu::Format::RGBA8Unorm,
                                                    gpu::TextureUsage::RenderTarget | gpu::TextureUsage::ShaderResource | gpu::TextureUsage::CopySrc);
        App app(device, shaders, 1);
        app.paused = true;
        app.panels = options.panels;
        app.look.set = options.set;
        app.Open(options.input);
        do {
            app.Frame(target, 1.0 / 60);
            Sleep(1);
        } while (options.panels ? !app.Settled() : !app.IsOpen() && app.Problem().empty() && !app.Settled());
        problem = app.Problem();
        if (!app.IsOpen() && problem.empty()) problem = "no effect in " + Utf8(options.input);
        app.SetView(options.camera, true);
        app.Seek(options.time);
        if (options.panels) app.Frame(target, 1.0 / 60);
        else if (app.IsOpen()) app.Picture(target);
        rgba = device.Read(target);
    }
    std::vector<std::byte> rgb;
    rgb.reserve(rgba.size() / 4 * 3);
    for (size_t i = 0; i < rgba.size(); ++i) {
        if (i % 4 != 3) rgb.push_back(rgba[i]);
    }
    WriteFile(options.screenshot, EncodePng(options.width, options.height, 3, rgb));
    const std::vector<std::string> messages = log.ValidationMessages();
    for (const std::string& message : messages) std::fprintf(stderr, "%s\n", message.c_str());
    if (!problem.empty()) std::fprintf(stderr, "%s\n", problem.c_str());
    return problem.empty() && messages.empty() ? 0 : 2;
}

/// The window, and what draws in it.
struct Shell {
    HWND window = nullptr;
    App* app = nullptr;
    gpu::Screen* screen = nullptr;
    std::chrono::steady_clock::time_point last = std::chrono::steady_clock::now();
    int awake = 0;  ///< Pictures to draw after the last touch, because a panel needs some to settle.
    std::string title;
    WINDOWPLACEMENT before{};  ///< Its place, while it fills the display.
    std::exception_ptr failure;  ///< An exception may not leave a function that Windows calls.

    void Draw() {
        const auto now = std::chrono::steady_clock::now();
        const double seconds = std::min(std::chrono::duration<double>(now - last).count(), 0.1);
        last = now;
        ImGui_ImplWin32_NewFrame();
        app->Frame(screen->Next(), seconds);
        screen->Show();
        if (const std::string name = app->Title(); name != title) {
            title = name;
            SetWindowTextW(window, (PathFromUtf8(name).wstring() + L" - UzVFX").c_str());
        }
    }
    void FillDisplay(bool fill) {
        const bool filled = before.length != 0;
        if (fill == filled) return;
        const LONG_PTR style = GetWindowLongPtrW(window, GWL_STYLE);
        if (fill) {
            before.length = sizeof(before);
            GetWindowPlacement(window, &before);
            MONITORINFO monitor{};
            monitor.cbSize = sizeof(monitor);
            GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &monitor);
            const RECT& all = monitor.rcMonitor;
            SetWindowLongPtrW(window, GWL_STYLE, style & ~LONG_PTR{WS_OVERLAPPEDWINDOW});
            SetWindowPos(window, HWND_TOP, all.left, all.top, all.right - all.left, all.bottom - all.top, SWP_FRAMECHANGED);
        } else {
            SetWindowLongPtrW(window, GWL_STYLE, style | WS_OVERLAPPEDWINDOW);
            SetWindowPlacement(window, &before);
            SetWindowPos(window, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
            before = {};
        }
    }
    /// For what Windows asks for while it runs a loop of its own, such as when a border is dragged.
    void Try(const std::function<void()>& action) {
        if (failure) return;
        try {
            action();
        } catch (...) {
            failure = std::current_exception();
            PostQuitMessage(2);
        }
    }
};

LRESULT CALLBACK Procedure(HWND window, UINT message, WPARAM w, LPARAM l) {
    auto* shell = reinterpret_cast<Shell*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (shell) {
        shell->awake = 4;
        if (ImGui_ImplWin32_WndProcHandler(window, message, w, l)) return 1;
    }
    switch (message) {
        case WM_KEYDOWN:
            if (shell && (w == VK_F11 || (w == VK_ESCAPE && shell->before.length))) shell->FillDisplay(w == VK_F11 && !shell->before.length);
            return 0;
        case WM_SIZE:
            if (shell && w != SIZE_MINIMIZED) {
                shell->Try([&] {
                    shell->screen->Resize(LOWORD(l), HIWORD(l));
                    shell->Draw();
                });
            }
            return 0;
        case WM_ENTERSIZEMOVE: SetTimer(window, 1, 15, nullptr); return 0;
        case WM_EXITSIZEMOVE: KillTimer(window, 1); return 0;
        case WM_TIMER:
            if (shell) shell->Try([&] { shell->Draw(); });
            return 0;
        case WM_DPICHANGED: {
            const auto& area = *reinterpret_cast<const RECT*>(l);
            if (shell) shell->app->SetScale(static_cast<float>(HIWORD(w)) / USER_DEFAULT_SCREEN_DPI);
            SetWindowPos(window, nullptr, area.left, area.top, area.right - area.left, area.bottom - area.top, SWP_NOZORDER | SWP_NOACTIVATE);
            return 0;
        }
        case WM_DROPFILES: {
            const auto drop = reinterpret_cast<HDROP>(w);
            std::wstring path(DragQueryFileW(drop, 0, nullptr, 0), L'\0');
            DragQueryFileW(drop, 0, path.data(), static_cast<UINT>(path.size()) + 1);
            DragFinish(drop);
            if (shell) shell->Try([&] { shell->app->Open(path); });
            return 0;
        }
        case WM_GETMINMAXINFO: reinterpret_cast<MINMAXINFO*>(l)->ptMinTrackSize = {960, 560}; return 0;
        case WM_ERASEBKGND: return 1;
        case WM_PAINT: ValidateRect(window, nullptr); return 0;
        case WM_SYSCOMMAND:
            if ((w & 0xfff0) == SC_KEYMENU) return 0;  // Alt must not stop the picture
            break;
        case WM_DESTROY: PostQuitMessage(0); return 0;
        default: break;
    }
    return DefWindowProcW(window, message, w, l);
}

HWND MakeWindow() {
    ImGui_ImplWin32_EnableDpiAwareness();
    WNDCLASSEXW type{};
    type.cbSize = sizeof(type);
    type.lpfnWndProc = Procedure;
    type.hInstance = GetModuleHandleW(nullptr);
    type.hCursor = LoadCursorW(nullptr, reinterpret_cast<LPCWSTR>(IDC_ARROW));
    type.lpszClassName = L"UzVfxView";
    type.hIcon = LoadIconW(type.hInstance, MAKEINTRESOURCEW(1));  // of window.rc
    RegisterClassExW(&type);
    // On the display where the pointer is.
    POINT pointer{};
    GetCursorPos(&pointer);
    MONITORINFO monitor{};
    monitor.cbSize = sizeof(monitor);
    GetMonitorInfoW(MonitorFromPoint(pointer, MONITOR_DEFAULTTOPRIMARY), &monitor);
    const RECT& area = monitor.rcWork;
    const int width = (area.right - area.left) * 85 / 100, height = (area.bottom - area.top) * 88 / 100;
    const HWND window = CreateWindowExW(0, type.lpszClassName, L"UzVFX", WS_OVERLAPPEDWINDOW, area.left + (area.right - area.left - width) / 2, area.top + (area.bottom - area.top - height) / 2, width,
                                        height, nullptr, nullptr, type.hInstance, nullptr);
    if (!window) throw std::runtime_error("the window could not be made");
    const BOOL dark = TRUE;
    DwmSetWindowAttribute(window, 20 /* DWMWA_USE_IMMERSIVE_DARK_MODE */, &dark, sizeof(dark));
    return window;
}

int Window(const Options& options) {
    const HWND window = MakeWindow();
    int status = 0;
    Shell shell;
    {
        const gpu::CoreLog log(gpu::ExecutableFolder() / "uzvfx-view.log");
        const Interface letters;
        ImGui_ImplWin32_Init(window);
        gpu::Device device({.validation = options.validate});
        gpu::Shaders shaders(gpu::ExecutableFolder() / "shader-cache");
        RECT inside{};
        GetClientRect(window, &inside);
        gpu::Screen screen(device, window, static_cast<uint32_t>(std::max(1L, inside.right)), static_cast<uint32_t>(std::max(1L, inside.bottom)));
        App app(device, shaders, static_cast<float>(GetDpiForWindow(window)) / USER_DEFAULT_SCREEN_DPI);
        app.look.set = options.set;
        app.SetView(options.camera, true);
        app.Open(options.input);
        shell.window = window;
        shell.app = &app;
        shell.screen = &screen;
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&shell));
        DragAcceptFiles(window, TRUE);
        shell.Draw();
        ShowWindow(window, SW_SHOW);
        SetForegroundWindow(window);
        for (bool open = true; open;) {
            for (MSG message; PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE);) {
                if (message.message == WM_QUIT) {
                    status = static_cast<int>(message.wParam);
                    open = false;
                    break;
                }
                TranslateMessage(&message);
                DispatchMessageW(&message);
            }
            if (!open) break;
            const bool asleep = IsIconic(window) || (!app.Busy() && shell.awake <= 0);
            // At rest it still looks now and then whether the file has changed.
            if (asleep) MsgWaitForMultipleObjects(0, nullptr, FALSE, 250, QS_ALLINPUT);
            if (IsIconic(window)) continue;
            --shell.awake;
            shell.Draw();
        }
        if (IsWindow(window)) SetWindowLongPtrW(window, GWLP_USERDATA, 0);
        ImGui_ImplWin32_Shutdown();
    }
    if (shell.failure) std::rethrow_exception(shell.failure);
    return status;
}

}  // namespace

int main() {
    int count = 0;
    wchar_t** raw = CommandLineToArgvW(GetCommandLineW(), &count);
    std::vector<std::string> given;
    for (int i = 1; i < count; ++i) given.push_back(Utf8(raw[i]));
    LocalFree(raw);
    bool window = true;
    const auto fail = [&](const char* reason, int status) {
        std::fprintf(stderr, "uzvfx-view: %s\n", reason);
        if (window) MessageBoxW(nullptr, PathFromUtf8(reason).c_str(), L"UzVFX", MB_ICONERROR);
        return status;
    };
    try {
        window = std::find(given.begin(), given.end(), "--screenshot") == given.end();
        const Options options = Read(given);
        return window ? Window(options) : Screenshot(options);
    } catch (const InputError& error) {
        return fail(error.what(), 1);
    } catch (const std::exception& error) {
        return fail(error.what(), 2);
    }
}
