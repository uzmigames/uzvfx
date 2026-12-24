#include "view/app.h"

#include "core/files.h"

#include <chrono>
#include <cmath>

namespace uzvfx::view {

namespace fs = std::filesystem;
using namespace gpu;
using render::Camera;
using render::Look;
using render::Recorder;
using render::SceneRenderer;
using render::Shot;

namespace {

constexpr uint32_t kSketchWidth = 232, kSketchHeight = 132, kMeasured = 384;
constexpr double kWatchEvery = 0.5, kMeasureEvery = 0.4;  ///< Seconds.
constexpr int kListEvery = 4;                             ///< Of the times that it looks for changes.

template <class Result>
bool Ready(const std::future<Result>& future) {
    return future.valid() && future.wait_for(std::chrono::seconds(0)) == std::future_status::ready;
}

/// Where a figure is near what it is compared with, and not in it.
render::Vec3 Beside(const render::Box& body) { return body.IsEmpty() ? render::Vec3{-60, 0, 0} : render::Vec3{body.min.x - 45, (body.min.y + body.max.y) / 2, 0}; }

/// Rain, snow and fog are all around: what is worth a look is a part of them, with the figure in it.
constexpr float kAround = 800, kPart = 300;
bool IsAround(const render::Effect& effect, const render::Box& body) {
    return effect.loop && !body.IsEmpty() && std::min(body.max.x - body.min.x, body.max.y - body.min.y) > kAround;
}
render::Box Part(const render::Box& body) {
    const render::Vec3 middle = (body.min + body.max) * 0.5f;
    return {{middle.x - kPart, middle.y - kPart, 0}, {middle.x + kPart, middle.y + kPart, std::min(body.max.z, kPart)}};
}

float Aspect(const Texture& picture) { return static_cast<float>(picture.width) / static_cast<float>(picture.height); }

}  // namespace

App::Scene::Scene(Device& device, Shaders& shaders, std::unique_ptr<Opened> from) : opened(std::move(from)), group(device), player(opened->effect, opened->course) {
    group.Fill([&] { renderer = std::make_unique<SceneRenderer>(device, shaders, opened->effect, opened->package.files, opened->assets.pictures, opened->assets.meshes); });
}

App::App(Device& device, Shaders& shaders, float scale) : m_device(device), m_shaders(shaders) {
    SetScale(scale);
    m_gui = std::make_unique<Gui>(device, shaders);
}

App::~App() = default;

void App::Open(const fs::path& path) {
    const bool effect = IsEffect(path);
    const fs::path folder = effect ? path.parent_path() : path;
    m_wanted.clear();
    if (folder != m_folder) {
        m_folder = folder;
        m_entries.clear();
        m_listing = std::async(std::launch::async, [folder] { return List(folder, {}); });
    }
    if (effect) Choose(path);
}

void App::Choose(const fs::path& effect) {
    m_wanted = effect;
    // One at a time: when it is there, `Poll` sees that another one is wanted.
    if (!m_opening.valid()) m_opening = std::async(std::launch::async, [effect] { return view::Open(effect); });
}

std::string App::Title() const { return m_scene ? m_scene->opened->Text("name") : std::string(); }

void App::Poll() {
    if (Ready(m_listing)) {
        m_entries = m_listing.get();
        if (m_wanted.empty() && !m_entries.empty()) Choose(m_entries.front().path);
    }
    if (Ready(m_opening)) {
        std::unique_ptr<Opened> opened = m_opening.get();
        m_read = opened->time;
        if (opened->path == m_wanted) Show(std::move(opened));
        else Choose(m_wanted);
    }
    if (Ready(m_drafting)) Show(m_drafting.get());
    // The small pictures wait for everything else.
    if (!m_drafting.valid() && !m_opening.valid() && !m_listing.valid()) {
        if (const Entry* next = NextSketch()) {
            m_drafting = std::async(std::launch::async, [path = next->path] { return Draft(path, float{kSketchWidth} / kSketchHeight); });
        }
    }
}

void App::Show(std::unique_ptr<Opened> opened) {
    m_problem = opened->problem;
    if (!m_problem.empty()) return;  // what was open stays, so that a mistake while editing does not take the picture away
    const bool again = m_scene && m_scene->opened->path == opened->path;
    try {
        auto scene = std::make_unique<Scene>(m_device, m_shaders, std::move(opened));
        if (again) {
            const Player& before = m_scene->player;
            scene->player.playing = before.playing;
            scene->player.Seek(before.At());
            if (scene->opened->effect.emitters.size() == m_scene->opened->effect.emitters.size()) scene->emitters = m_scene->emitters;
        } else {
            scene->player.playing = !paused;
        }
        if (m_scene) {
            scene->player.speed = m_scene->player.speed;
            scene->player.repeat = m_scene->player.repeat;
        }
        m_scene = std::move(scene);
        m_seen.reset();
        if (!again) SetView(m_view, true);
    } catch (const GpuError& error) {
        if (error.kind() != "shader") throw;
        m_problem = error.what();
    }
}

void App::Show(Sketch sketch) {
    const Opened& opened = *sketch.opened;
    Small& small = m_sketches[opened.path];
    small = {std::make_unique<Group>(m_device), nullptr, opened.time};
    if (!sketch.recorder) return;
    Texture* picture = nullptr;
    small.group->Fill([&] { picture = &m_device.CreateTexture("sketch", kSketchWidth, kSketchHeight, Format::RGBA8Unorm, TextureUsage::RenderTarget | TextureUsage::ShaderResource); });
    Group group(m_device);
    try {
        group.Fill([&] {
            SceneRenderer renderer(m_device, m_shaders, opened.effect, opened.package.files, opened.assets.pictures, opened.assets.meshes);
            renderer.Load(*sketch.recorder);
            const Shot shot{0, sketch.camera, {}};
            m_device.Submit([&](Commands& commands) { renderer.Show(commands, shot, {.exposure = 0.3f, .figure = false}, *picture); });
        });
        small.picture = picture;
    } catch (const GpuError& error) {
        if (error.kind() != "shader") throw;  // it says so when it is opened
    }
}

const Entry* App::NextSketch() const {
    for (const Entry& entry : m_entries) {
        const auto found = m_sketches.find(entry.path);
        if (found == m_sketches.end() || found->second.time < entry.time) return &entry;
    }
    return nullptr;
}

/// Reads again what has changed on disk.
void App::Watch() {
    if (m_clock - m_watched < kWatchEvery) return;
    m_watched = m_clock;
    // While it is still being written its time changes again, and so it is read once more.
    if (!m_wanted.empty() && !m_opening.valid() && TimeOf(m_wanted) > m_read) Choose(m_wanted);
    if (++m_rounds % kListEvery == 0 && !m_folder.empty() && !m_listing.valid()) {
        m_listing = std::async(std::launch::async, [folder = m_folder, known = m_entries] { return List(folder, known); });
    }
}

void App::SetView(View view, bool at_once) {
    m_view = view;
    if (!m_scene) return;
    const render::Effect& effect = m_scene->opened->effect;
    const float aspect = m_picture ? Aspect(*m_picture) : 16.0f / 9;
    const render::Box& body = m_scene->opened->course.body;
    m_goal = view == View::Hero ? HeroView(IsAround(effect, body) ? Part(body) : body, aspect, effect.OnCreature()) : view == View::Review ? ReviewView(effect.boundsMin, effect.boundsMax, aspect) : GameView();
    if (at_once) m_orbit = m_goal;
}

void App::Seek(double seconds) {
    m_seen.reset();
    if (m_scene) m_scene->player.Seek(m_scene->player.First() + std::llround(seconds * render::Simulation::kStepsPerSecond));
}

bool App::Busy() const { return !Settled() || (m_scene && (m_scene->player.playing || (panels && !Measured()))) || !m_orbit.Near(m_goal); }

void App::Render(Texture& picture, const std::function<void(Commands&)>& then) {
    Group frame(m_device);
    frame.Fill([&] {
        Look shown = look;
        std::optional<Recorder> recorder;
        Shot shot;
        if (m_scene) {
            const Opened& opened = *m_scene->opened;
            shown.stand = IsAround(opened.effect, opened.course.body) ? Part(opened.course.body).min * 0.5f + Part(opened.course.body).max * 0.5f : Beside(opened.course.body);
            shown.stand->z = 0;
            shown.figure &= !opened.effect.OnCreature();  // that one shows how large things are
            shot = {0, m_orbit.Look(Aspect(picture)), {0, 0, kMeasured, kMeasured}, m_scene->emitters};
            recorder.emplace(opened.effect, opened.assets.sizes, shot.camera.forward);
            recorder->Take(m_scene->player.Now());
            m_scene->renderer->Load(*recorder);
            if (panels && (!m_seen || (!Measured() && m_clock - m_measuredAt > kMeasureEvery))) {
                m_seen = {m_scene->player.At(), m_scene->emitters, m_orbit};
                m_measuredAt = m_clock;
                m_measured = m_scene->renderer->Draw(kMeasured, kMeasured, {&shot, 1}).measurements.front();
            }
        }
        m_device.Submit([&](Commands& commands) {
            if (m_scene) m_scene->renderer->Show(commands, shot, shown, picture);
            then(commands);
        });
    });
}

void App::Picture(Texture& target) {
    m_picture = &target;
    SetView(m_view, true);
    m_picture = nullptr;
    Render(target, [](Commands&) {});
}

void App::Frame(Texture& target, double seconds) {
    const auto start = std::chrono::steady_clock::now();
    m_clock += seconds;
    Poll();
    Watch();
    ImGuiIO& io = ImGui::GetIO();
    io.DisplaySize = {static_cast<float>(target.width), static_cast<float>(target.height)};
    io.DeltaTime = static_cast<float>(std::max(seconds, 1e-4));
    ImGui::NewFrame();
    Keys();
    Controls();
    ImGui::Render();
    if (m_scene && !m_scrubbing) m_scene->player.Advance(seconds);
    m_orbit.Approach(m_goal, 1 - std::exp(-14 * static_cast<float>(std::min(seconds, 0.1))));

    const ImDrawData& data = *ImGui::GetDrawData();
    m_gui->Prepare(data);
    Render(*m_picture, [&](Commands& commands) { m_gui->Draw(commands, data, target); });
    m_frameTime += (std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count() - m_frameTime) * 0.1;
}

}  // namespace uzvfx::view
