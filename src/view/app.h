#pragma once

// The window's content: the list of effects, the one that is open, and the controls around it. It draws into any texture,
// so a test can look at it without a window.

#include "gpu/shaders.h"
#include "render/renderer.h"
#include "view/gui.h"
#include "view/orbit.h"
#include "view/player.h"
#include "view/shelf.h"

#include <functional>
#include <future>
#include <map>
#include <memory>
#include <optional>
#include <string>

namespace uzvfx::view {

class App {
public:
    enum class View : uint8_t { Hero, Review, Game };

    /// The context of Dear ImGui must exist, and outlive this.
    App(gpu::Device& device, gpu::Shaders& shaders, float scale);
    ~App();
    App(const App&) = delete;
    App& operator=(const App&) = delete;

    /// An effect, or a folder with effects. Reads it in the background.
    void Open(const std::filesystem::path& path);
    void SetScale(float scale);
    /// The whole window. `seconds` have gone by since the last one.
    void Frame(gpu::Texture& target, double seconds);
    /// Only the effect, over all of `target`.
    void Picture(gpu::Texture& target);
    /// Something moves, or is still being read: there is a reason to draw again without a touch of the user.
    bool Busy() const;
    /// Everything that was asked for has been read and drawn once. The small pictures too.
    bool Settled() const { return !m_opening.valid() && !m_listing.valid() && !m_drafting.valid() && NextSketch() == nullptr; }

    void SetView(View view, bool at_once);
    void Seek(double seconds);
    render::Look look;
    bool panels = true;
    bool paused = false;  ///< Opens effects standing still.
    const std::string& Problem() const { return m_problem; }
    bool IsOpen() const { return m_scene != nullptr; }
    /// Of the effect that is open, for the title of the window.
    std::string Title() const;

private:
    /// An open effect. The order matters: the renderer goes before the resources that it draws with.
    struct Scene {
        Scene(gpu::Device& device, gpu::Shaders& shaders, std::unique_ptr<Opened> from);
        std::unique_ptr<Opened> opened;
        gpu::Group group;
        std::unique_ptr<render::SceneRenderer> renderer;
        Player player;
        uint32_t emitters = ~0u;
    };
    struct Small {
        std::unique_ptr<gpu::Group> group;
        gpu::Texture* picture = nullptr;  ///< Null when the effect cannot be drawn.
        FileTime time;
    };

    /// Reads an effect of the list.
    void Choose(const std::filesystem::path& effect);
    void Poll();
    void Show(std::unique_ptr<Opened> opened);
    void Show(Sketch sketch);
    const Entry* NextSketch() const;
    void Watch();
    void Render(gpu::Texture& picture, const std::function<void(gpu::Commands&)>& then);

    // app_ui.cpp
    void Keys();
    void Controls();
    void ListOfEffects(ImVec2 at, ImVec2 size);
    bool Row(const Entry& entry);
    void Stage(ImVec2 at, ImVec2 size);
    void Time(ImVec2 at, ImVec2 size);
    void Track(ImVec2 at, ImVec2 size);
    void Settings(ImVec2 at, ImVec2 size);
    void Emitters();
    void Parameters();
    void Picturing();
    void Views();
    void Counted();
    /// Reads the effect again after a parameter has changed in memory.
    void Reload();
    void Neighbour(int step);
    float Px(float size) const { return size * m_scale; }

    gpu::Device& m_device;
    gpu::Shaders& m_shaders;
    float m_scale = 1;
    std::unique_ptr<Gui> m_gui;

    std::filesystem::path m_folder;
    std::vector<Entry> m_entries;
    std::map<std::filesystem::path, Small> m_sketches;
    std::string m_search;
    std::future<std::vector<Entry>> m_listing;
    std::future<std::unique_ptr<Opened>> m_opening;
    std::future<Sketch> m_drafting;
    std::filesystem::path m_wanted;  ///< What is open or being opened.
    FileTime m_read;                 ///< When what was read last had been changed, also if it could not be opened.
    double m_watched = 0;
    int m_rounds = 0;

    std::unique_ptr<Scene> m_scene;
    std::string m_problem;
    Orbit m_orbit, m_goal;
    View m_view = View::Hero;
    std::unique_ptr<gpu::Group> m_pictureGroup;
    gpu::Texture* m_picture = nullptr;
    bool m_scrubbing = false;
    bool m_resumes = false;  ///< Plays again when the scrubbing ends.
    double m_frameTime = 0;  ///< Milliseconds that the last picture took, both processors together.
    render::Measurement m_measured;
    /// What was in the picture that was measured.
    struct Seen {
        int64_t step = -1;
        uint32_t emitters = 0;
        Orbit orbit;
    };
    bool Measured() const { return m_seen && m_seen->step == m_scene->player.At() && m_seen->emitters == m_scene->emitters && m_seen->orbit.Near(m_orbit); }
    std::optional<Seen> m_seen;
    double m_measuredAt = 0, m_clock = 0;
};

}  // namespace uzvfx::view
