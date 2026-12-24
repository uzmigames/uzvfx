// The panels of the window. The colours are those of UzCatalog, so that both look like one set of tools.

#include "view/app.h"

#include "core/json_access.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>

namespace uzvfx::view {

using render::Look;
using render::Simulation;

namespace {

constexpr ImU32 Rgb(uint32_t color, uint32_t alpha = 255) { return IM_COL32(color >> 16 & 255, color >> 8 & 255, color & 255, alpha); }
constexpr ImU32 kText = Rgb(0xe5e4e0), kDim = Rgb(0x999a9d), kBack = Rgb(0x252628), kPanel = Rgb(0x2d2e31), kLine = Rgb(0x434448), kRaised = Rgb(0x36373a), kHover = Rgb(0x47484c);
constexpr ImU32 kAccent = Rgb(0xd6c9a6), kOnAccent = Rgb(0x26241e), kWrong = Rgb(0xe0846a), kWarning = Rgb(0xd9b36a);
constexpr ImGuiWindowFlags kFixed = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoBringToFrontOnFocus;
constexpr double kStep = 1.0 / Simulation::kStepsPerSecond;

/// A window that stands where it is told to.
bool Panel(const char* name, ImVec2 at, ImVec2 size, ImU32 color, ImVec2 padding, ImGuiWindowFlags flags = 0) {
    ImGui::SetNextWindowPos(at);
    ImGui::SetNextWindowSize(size);
    ImGui::PushStyleColor(ImGuiCol_WindowBg, color);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, padding);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowMinSize, ImVec2(1, 1));
    const bool open = ImGui::Begin(name, nullptr, kFixed | flags);
    ImGui::PopStyleVar(2);
    ImGui::PopStyleColor();
    return open;
}

/// A button that stays lit while it is `on`.
bool Choice(const char* label, bool on, ImVec2 size = {}) {
    if (on) {
        for (const ImGuiCol color : {ImGuiCol_Button, ImGuiCol_ButtonHovered, ImGuiCol_ButtonActive}) ImGui::PushStyleColor(color, kAccent);
        ImGui::PushStyleColor(ImGuiCol_Text, kOnAccent);
    }
    const bool pressed = ImGui::Button(label, size);
    if (on) ImGui::PopStyleColor(4);
    return pressed;
}

enum class Icon : uint8_t { Start, Back, Play, Pause, Forward };

bool IconButton(const char* id, Icon icon, float side, const char* help) {
    const ImVec2 at = ImGui::GetCursorScreenPos();
    const bool pressed = ImGui::Button(id, {side, side});
    ImGui::SetItemTooltip("%s", help);
    ImDrawList& list = *ImGui::GetWindowDrawList();
    const ImVec2 middle{at.x + side / 2, at.y + side / 2};
    const float r = side * 0.2f;
    const auto bar = [&](float x) { list.AddRectFilled({middle.x + x * r - r * 0.22f, middle.y - r}, {middle.x + x * r + r * 0.22f, middle.y + r}, kText); };
    const auto arrow = [&](float x, float to) { list.AddTriangleFilled({middle.x + x * r + to * r, middle.y}, {middle.x + x * r - to * r * 0.7f, middle.y - r}, {middle.x + x * r - to * r * 0.7f, middle.y + r}, kText); };
    switch (icon) {
        case Icon::Start: bar(-0.8f); arrow(0.3f, -1); break;
        case Icon::Back: arrow(-0.3f, -1); bar(0.9f); break;
        case Icon::Play: arrow(0, 1.2f); break;
        case Icon::Pause: bar(-0.5f); bar(0.5f); break;
        case Icon::Forward: arrow(0.3f, 1); bar(-0.9f); break;
    }
    return pressed;
}

bool Section(const char* title) {
    ImGui::Dummy({1, ImGui::GetStyle().ItemSpacing.y});
    const ImVec2 at = ImGui::GetCursorScreenPos();
    ImGui::GetWindowDrawList()->AddLine(at, {at.x + ImGui::GetContentRegionAvail().x, at.y}, kLine);
    ImGui::PushStyleColor(ImGuiCol_Header, kPanel);
    ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, 0);
    const bool open = ImGui::CollapsingHeader(title, ImGuiTreeNodeFlags_DefaultOpen);
    ImGui::PopStyleVar();
    ImGui::PopStyleColor();
    return open;
}

bool Holds(const std::string& text, const std::string& part) {
    const auto same = [](char a, char b) { return std::tolower(static_cast<unsigned char>(a)) == std::tolower(static_cast<unsigned char>(b)); };
    return std::search(text.begin(), text.end(), part.begin(), part.end(), same) != text.end();
}

/// The text with its end cut off where the space ends.
void Fitting(ImDrawList& list, ImVec2 at, float width, ImU32 color, const std::string& text) {
    list.PushClipRect(at, {at.x + width, at.y + ImGui::GetFontSize() * 1.4f}, true);
    list.AddText(at, color, text.c_str());
    list.PopClipRect();
}

/// What a number means at the left, and the number at the right.
void Number(const char* name, const char* format, double value) {
    char text[48];
    std::snprintf(text, sizeof(text), format, value);
    ImGui::TextDisabled("%s", name);
    ImGui::SameLine(ImGui::GetContentRegionMax().x - ImGui::CalcTextSize(text).x);
    ImGui::TextUnformatted(text);
}

int InputOfText(ImGuiInputTextCallbackData* data) {
    if (data->EventFlag != ImGuiInputTextFlags_CallbackResize) return 0;
    std::string& text = *static_cast<std::string*>(data->UserData);
    text.resize(static_cast<size_t>(data->BufTextLen));
    data->Buf = text.data();
    return 0;
}

}  // namespace

void App::SetScale(float scale) {
    m_scale = scale;
    ImGuiStyle& style = ImGui::GetStyle();
    style = {};
    const auto color = [&](std::initializer_list<ImGuiCol> places, ImU32 value) {
        for (const ImGuiCol place : places) style.Colors[place] = ImGui::ColorConvertU32ToFloat4(value);
    };
    color({ImGuiCol_Text}, kText);
    color({ImGuiCol_TextDisabled}, kDim);
    color({ImGuiCol_WindowBg, ImGuiCol_PopupBg}, kPanel);
    color({ImGuiCol_ChildBg, ImGuiCol_ScrollbarBg}, 0);
    color({ImGuiCol_Border, ImGuiCol_Separator}, kLine);
    color({ImGuiCol_FrameBg, ImGuiCol_CheckboxSelectedBg, ImGuiCol_Button, ImGuiCol_Header}, kRaised);
    color({ImGuiCol_FrameBgHovered, ImGuiCol_FrameBgActive, ImGuiCol_ButtonHovered, ImGuiCol_ButtonActive, ImGuiCol_HeaderHovered, ImGuiCol_HeaderActive}, kHover);
    color({ImGuiCol_CheckMark, ImGuiCol_SliderGrab, ImGuiCol_SliderGrabActive, ImGuiCol_NavCursor}, kAccent);
    color({ImGuiCol_TextSelectedBg}, Rgb(0xd6c9a6, 90));
    color({ImGuiCol_ScrollbarGrab}, Rgb(0x54555a));
    color({ImGuiCol_ScrollbarGrabHovered, ImGuiCol_ScrollbarGrabActive}, Rgb(0x77787d));
    style.WindowPadding = {8, 8};
    style.FramePadding = {7, 4};
    style.ItemSpacing = {6, 5};
    style.FrameRounding = style.PopupRounding = style.GrabRounding = 4;
    style.ScrollbarSize = style.ScrollbarRounding = 8;
    style.GrabMinSize = 10;
    style.WindowBorderSize = style.ChildBorderSize = 0;
    style.FrameBorderSize = 1;
    style.FontSizeBase = 16;
    style.ScaleAllSizes(scale);
    style.FontScaleDpi = scale;
}

void App::Keys() {
    if (ImGui::GetIO().WantTextInput) return;
    const auto pressed = [](ImGuiKey key, bool again = false) { return ImGui::IsKeyPressed(key, again); };
    if (pressed(ImGuiKey_H)) panels = !panels;
    if (pressed(ImGuiKey_O)) look.overdraw = !look.overdraw;
    if (pressed(ImGuiKey_L)) look.lines = !look.lines;
    if (pressed(ImGuiKey_G)) look.figure = !look.figure;
    if (pressed(ImGuiKey_N)) look.set = static_cast<Look::Set>((static_cast<int>(look.set) + 1) % 3);
    if (pressed(ImGuiKey_1)) SetView(View::Hero, false);
    if (pressed(ImGuiKey_2)) SetView(View::Review, false);
    if (pressed(ImGuiKey_3)) SetView(View::Game, false);
    if (pressed(ImGuiKey_F)) SetView(m_view, false);
    if (pressed(ImGuiKey_UpArrow, true)) Neighbour(-1);
    if (pressed(ImGuiKey_DownArrow, true)) Neighbour(1);
    if (!m_scene) return;
    Player& player = m_scene->player;
    if (pressed(ImGuiKey_Space)) player.playing = !player.playing;
    if (pressed(ImGuiKey_Home)) player.Restart();
    if (pressed(ImGuiKey_E)) player.EndLoop();
    for (const auto& [key, step] : {std::pair{ImGuiKey_LeftArrow, -1}, std::pair{ImGuiKey_RightArrow, 1}}) {
        if (!pressed(key, true)) continue;
        player.playing = false;
        player.StepBy(step);
    }
}

void App::Neighbour(int step) {
    std::vector<const Entry*> shown;
    for (const Entry& entry : m_entries) {
        if (Holds(entry.name, m_search) || Holds(entry.category, m_search)) shown.push_back(&entry);
    }
    if (shown.empty()) return;
    const auto now = std::find_if(shown.begin(), shown.end(), [&](const Entry* entry) { return entry->path == m_wanted; });
    const auto count = static_cast<int64_t>(shown.size());
    const int64_t next = now == shown.end() ? 0 : (now - shown.begin() + step + count) % count;
    Choose(shown[static_cast<size_t>(next)]->path);
}

void App::Controls() {
    const ImVec2 size = ImGui::GetIO().DisplaySize;
    const float left = panels ? Px(268) : 0, right = panels ? Px(306) : 0, below = panels ? Px(138) : 0;
    const ImVec2 middle{std::max(16.0f, size.x - left - right), std::max(16.0f, size.y - below)};
    Stage({left, 0}, middle);
    if (!panels) return;
    ListOfEffects({0, 0}, {left, size.y});
    Time({left, size.y - below}, {middle.x, below});
    Settings({size.x - right, 0}, {right, size.y});
}

bool App::Row(const Entry& entry) {
    const float width = ImGui::GetContentRegionAvail().x, high = Px(52);
    const ImVec2 at = ImGui::GetCursorScreenPos();
    const bool pressed = ImGui::InvisibleButton(reinterpret_cast<const char*>(entry.path.u8string().c_str()), {width, high});
    const bool open = entry.path == m_wanted;
    if (!ImGui::IsItemVisible()) return pressed;
    ImDrawList& list = *ImGui::GetWindowDrawList();
    const ImVec2 end{at.x + width, at.y + high};
    if (open || ImGui::IsItemHovered()) list.AddRectFilled(at, end, open ? kHover : kRaised, Px(4));
    if (open) list.AddRectFilled(at, {at.x + Px(3), end.y}, kAccent, Px(2));
    const ImVec2 from{at.x + Px(8), at.y + Px(4)}, to{from.x + Px(78), from.y + Px(44)};
    list.AddRectFilled(from, to, kBack, Px(3));
    const auto small = m_sketches.find(entry.path);
    if (small != m_sketches.end() && small->second.picture) list.AddImageRounded(Shown(*small->second.picture), from, to, {0, 0}, {1, 1}, IM_COL32_WHITE, Px(3));
    const float text = to.x + Px(10), room = end.x - text - Px(4);
    Fitting(list, {text, at.y + Px(7)}, room, kText, entry.name);
    char detail[64];
    std::snprintf(detail, sizeof(detail), "%.1f s%s", entry.seconds, entry.loop ? ", loop" : "");
    Fitting(list, {text, at.y + Px(27)}, room, kDim, detail);
    return pressed;
}

void App::ListOfEffects(ImVec2 at, ImVec2 size) {
    if (Panel("effects", at, size, kPanel, {Px(8), Px(8)})) {
        ImGui::SetNextItemWidth(-1);
        m_search.reserve(64);
        ImGui::InputTextWithHint("##search", "Search", m_search.data(), m_search.capacity() + 1, ImGuiInputTextFlags_CallbackResize, InputOfText, &m_search);
        if (ImGui::BeginChild("rows")) {
            std::string category;
            size_t shown = 0;
            std::filesystem::path chosen;
            for (const Entry& entry : m_entries) {
                if (!Holds(entry.name, m_search) && !Holds(entry.category, m_search)) continue;
                if (shown++ == 0 || entry.category != category) {
                    category = entry.category;
                    ImGui::Dummy({1, Px(4)});
                    ImGui::TextDisabled("%s", category.c_str());
                }
                if (Row(entry)) chosen = entry.path;
            }
            if (shown == 0) {
                ImGui::PushTextWrapPos(0);
                ImGui::TextDisabled("%s", m_listing.valid() ? "Reading the folder" : m_entries.empty() ? "No effects here. Drop a .uzvc file or a folder on the window." : "Nothing with this name.");
                ImGui::PopTextWrapPos();
            }
            if (!chosen.empty()) Choose(chosen);
        }
        ImGui::EndChild();
    }
    ImGui::End();
}

void App::Stage(ImVec2 at, ImVec2 size) {
    const auto width = static_cast<uint32_t>(size.x), height = static_cast<uint32_t>(size.y);
    if (!m_picture || m_picture->width != width || m_picture->height != height) {
        const bool first = !m_picture;
        m_pictureGroup = std::make_unique<gpu::Group>(m_device);
        m_pictureGroup->Fill([&] { m_picture = &m_device.CreateTexture("stage", width, height, gpu::Format::RGBA8Unorm, gpu::TextureUsage::RenderTarget | gpu::TextureUsage::ShaderResource); });
        if (first) SetView(m_view, true);
    }
    if (Panel("stage", at, size, kBack, {0, 0}, ImGuiWindowFlags_NoScrollWithMouse)) {
        if (m_scene) ImGui::GetWindowDrawList()->AddImage(Shown(*m_picture), at, {at.x + size.x, at.y + size.y});
        ImGui::InvisibleButton("look", size, ImGuiButtonFlags_MouseButtonLeft | ImGuiButtonFlags_MouseButtonRight | ImGuiButtonFlags_MouseButtonMiddle);
        const ImGuiIO& io = ImGui::GetIO();
        if (ImGui::IsItemActive() && (io.MouseDelta.x != 0 || io.MouseDelta.y != 0)) {
            const float across = io.MouseDelta.x / size.y, down = io.MouseDelta.y / size.y;
            for (Orbit* orbit : {&m_orbit, &m_goal}) {
                if (ImGui::IsMouseDown(ImGuiMouseButton_Left) && !io.KeyShift) orbit->Turn(across, down);
                else orbit->Move(across, down);
            }
        }
        if (ImGui::IsItemHovered()) {
            if (io.MouseWheel != 0) m_goal.Closer(io.MouseWheel);
            if (ImGui::IsMouseDoubleClicked(ImGuiMouseButton_Left)) SetView(m_view, false);
        }

        ImDrawList& list = *ImGui::GetWindowDrawList();
        const float edge = Px(16);
        if (m_scene && panels) {
            const Opened& opened = *m_scene->opened;
            list.AddText(nullptr, ImGui::GetFontSize() * 1.5f, {at.x + edge, at.y + Px(12)}, kText, opened.Text("name").c_str());
            list.AddText({at.x + edge, at.y + Px(38)}, kDim, opened.checked.manifest.IsObject() ? package::Shelf(json::AsObject(opened.checked.manifest)).c_str() : "");
        }
        const char* hint = m_scene ? (panels ? "Drag: turn    Right button: move    Wheel: nearer    Space: play    H: hide panels    F11: whole display" : "") : m_opening.valid() || m_listing.valid() ? "Reading" : "Drop a .uzvc file or a folder here";
        const ImVec2 wide = ImGui::CalcTextSize(hint);
        list.AddText(m_scene ? ImVec2{at.x + edge, at.y + size.y - wide.y - Px(10)} : ImVec2{at.x + (size.x - wide.x) / 2, at.y + size.y / 2}, m_scene ? Rgb(0x999a9d, 170) : kDim, hint);
        if (!m_problem.empty()) {
            const float room = std::min(size.x - 2 * edge, Px(720));
            const ImVec2 text = ImGui::CalcTextSize(m_problem.c_str(), nullptr, false, room - 2 * edge);
            const ImVec2 corner{at.x + (size.x - room) / 2, at.y + Px(70)};
            list.AddRectFilled(corner, {corner.x + room, corner.y + text.y + 2 * edge}, Rgb(0x2d2e31, 240), Px(6));
            list.AddRect(corner, {corner.x + room, corner.y + text.y + 2 * edge}, kWrong, Px(6));
            list.AddText(nullptr, 0, {corner.x + edge, corner.y + edge}, kText, m_problem.c_str(), nullptr, room - 2 * edge);
        }
    }
    ImGui::End();
}

void App::Time(ImVec2 at, ImVec2 size) {
    if (Panel("time", at, size, kPanel, {Px(12), Px(8)}) && m_scene) {
        Player& player = m_scene->player;
        const float side = Px(28);
        if (IconButton("##start", Icon::Start, side, "From the start (Home)")) player.Restart();
        ImGui::SameLine();
        if (IconButton("##back", Icon::Back, side, "One step back (Left)")) player.playing = false, player.StepBy(-1);
        ImGui::SameLine();
        if (IconButton("##play", player.playing ? Icon::Pause : Icon::Play, side, "Play or stop (Space)")) player.playing = !player.playing;
        ImGui::SameLine();
        if (IconButton("##forward", Icon::Forward, side, "One step on (Right)")) player.playing = false, player.StepBy(1);
        ImGui::SameLine(0, Px(14));
        for (const auto& [name, speed] : {std::pair{"1/10", 0.1}, std::pair{"1/4", 0.25}, std::pair{"1/2", 0.5}, std::pair{"1x", 1.0}}) {
            if (Choice(name, player.speed == speed, {Px(44), side})) player.speed = speed;
            ImGui::SameLine(0, Px(3));
        }
        ImGui::SameLine(0, Px(14));
        ImGui::SetCursorPosY(ImGui::GetCursorPosY() + (side - ImGui::GetFrameHeight()) / 2);
        ImGui::Checkbox("Repeat", &player.repeat);
        if (player.HasEnd()) {
            ImGui::SameLine(0, Px(14));
            ImGui::BeginDisabled(!player.Looping());
            if (ImGui::Button("End the loop")) player.EndLoop();
            ImGui::EndDisabled();
            ImGui::SetItemTooltip("The loop ends as in the game, and its last phases follow (E)");
        }
        char text[80];
        const int64_t step = player.At() - player.First();
        std::snprintf(text, sizeof(text), "%.2f s of %.2f    step %lld", static_cast<double>(step) * kStep, static_cast<double>(player.Last() - player.First()) * kStep, static_cast<long long>(step));
        ImGui::SameLine(ImGui::GetContentRegionMax().x - ImGui::CalcTextSize(text).x);
        ImGui::TextDisabled("%s", text);
        const ImVec2 from{at.x + Px(12), at.y + Px(46)};
        Track(from, {size.x - Px(24), at.y + size.y - Px(10) - from.y});
    }
    ImGui::End();
}

/// How many particles there are at each moment, with the phases and the events. A click goes there.
void App::Track(ImVec2 at, ImVec2 size) {
    Player& player = m_scene->player;
    const Opened& opened = *m_scene->opened;
    const render::Course& course = opened.course;
    const int64_t first = player.First(), steps = std::max<int64_t>(1, player.Last() - first);
    const auto across = [&](double step) { return at.x + size.x * static_cast<float>(std::clamp((step - static_cast<double>(first)) / static_cast<double>(steps), 0.0, 1.0)); };

    ImGui::SetCursorScreenPos(at);
    ImGui::InvisibleButton("track", size);
    if (ImGui::IsItemActivated()) {
        m_resumes = player.playing;
        m_scrubbing = true;
    }
    if (ImGui::IsItemActive()) {
        const int64_t wanted = first + std::llround(std::clamp((ImGui::GetIO().MousePos.x - at.x) / size.x, 0.0f, 1.0f) * static_cast<float>(steps));
        if (wanted != player.At()) player.Seek(wanted);
    } else if (m_scrubbing) {
        m_scrubbing = false;
        player.playing = m_resumes;
    }

    ImDrawList& list = *ImGui::GetWindowDrawList();
    const float names = ImGui::GetFontSize() * 1.35f, floor = at.y + size.y, top = at.y + names;
    list.AddRectFilled(at, {at.x + size.x, floor}, kBack, Px(4));
    const float mouse = ImGui::GetIO().MousePos.x;
    std::string under;  // the phases where the pointer is
    float free = at.x;  // where the next name may begin: phases may lie over one another
    for (size_t i = 0; i < opened.effect.phases.size(); ++i) {
        const render::Phase& phase = opened.effect.phases[i];
        double start = static_cast<double>(first) + phase.start * Simulation::kStepsPerSecond;
        if (!phase.event.empty()) {
            const auto event = course.events.find(phase.event);
            if (event == course.events.end()) continue;
            start = json::AsNumber(event->second);
        }
        const float from = across(start), to = across(start + phase.duration * Simulation::kStepsPerSecond);
        list.AddRectFilled({from, at.y}, {to, floor}, i % 2 ? Rgb(0xd6c9a6, 14) : Rgb(0xd6c9a6, 26));
        list.AddLine({from, at.y}, {from, floor}, phase.event.empty() ? kLine : kAccent);
        const float name = std::max(from + Px(5), free);
        list.AddText({name, at.y + Px(2)}, phase.event.empty() ? kDim : kAccent, phase.id.c_str());
        free = name + ImGui::CalcTextSize(phase.id.c_str()).x + Px(10);
        if (mouse >= from && mouse < to) under += (under.empty() ? "\n" : ", ") + phase.id;
    }
    const auto most = static_cast<float>(std::max<size_t>(1, course.most));
    const auto pixels = static_cast<int>(size.x);
    for (int x = 0; x < pixels; ++x) {
        const auto step = static_cast<size_t>(first + steps * x / pixels);
        if (step >= course.alive.size()) break;
        const float high = (floor - top) * static_cast<float>(course.alive[step]) / most;
        list.AddLine({at.x + static_cast<float>(x) + 0.5f, floor}, {at.x + static_cast<float>(x) + 0.5f, floor - high}, Rgb(0xd6c9a6, 84));
    }
    const float now = across(static_cast<double>(player.At()));
    list.AddLine({now, at.y}, {now, floor}, kText, Px(2));
    list.AddCircleFilled({now, at.y + Px(3)}, Px(4), kText);
    if (ImGui::IsItemHovered() && !ImGui::IsItemActive()) {
        const auto step = static_cast<int64_t>(static_cast<float>(steps) * (ImGui::GetIO().MousePos.x - at.x) / size.x);
        const auto place = static_cast<size_t>(first + step);
        ImGui::SetTooltip("%.2f s, %u particles%s", static_cast<double>(step) * kStep, place < course.alive.size() ? course.alive[place] : 0u, under.c_str());
    }
}

void App::Settings(ImVec2 at, ImVec2 size) {
    // The scroll bar is of the panel itself, so it needs one without the flag that hides it.
    if (Panel("settings", at, size, kPanel, {Px(10), Px(4)})) {
        if (ImGui::BeginChild("all")) {
            if (Section("Picture")) Picturing();
            if (Section("Camera")) Views();
            if (m_scene) {
                if (Section("Emitters")) Emitters();
                if (Section("Parameters")) Parameters();
                if (Section("Numbers")) Counted();
            }
        }
        ImGui::EndChild();
    }
    ImGui::End();
}

void App::Picturing() {
    const float third = (ImGui::GetContentRegionAvail().x - 2 * Px(4)) / 3;
    for (const auto& [name, set] : {std::pair{"Night", Look::Set::Night}, std::pair{"Day", Look::Set::Day}, std::pair{"Review", Look::Set::Review}}) {
        if (Choice(name, look.set == set, {third, 0})) look.set = set;
        if (set != Look::Set::Review) ImGui::SameLine(0, Px(4));
    }
    const float label = Px(76);
    const auto slider = [&](const char* name, float& value, float least, float most, float normal, const char* format) {
        ImGui::AlignTextToFramePadding();
        ImGui::TextDisabled("%s", name);
        ImGui::SameLine(label);
        char number[16];
        std::snprintf(number, sizeof(number), format, static_cast<double>(value));
        const float right = ImGui::GetContentRegionMax().x;
        ImGui::SetNextItemWidth(right - label - Px(42));
        ImGui::PushID(name);
        ImGui::SliderFloat("##value", &value, least, most, "");  // the knob would hide the number
        if (ImGui::IsItemHovered() && ImGui::IsMouseDoubleClicked(ImGuiMouseButton_Left)) value = normal;
        ImGui::PopID();
        ImGui::SameLine(right - ImGui::CalcTextSize(number).x);
        ImGui::TextUnformatted(number);
    };
    slider("Exposure", look.exposure, -4, 4, 0, "%+.1f");
    slider("Glow", look.glow, 0, 3, 1, "%.2f");
    const bool set = look.set != Look::Set::Review;
    ImGui::BeginDisabled(!set);
    ImGui::Checkbox("Figure", &look.figure);
    ImGui::SameLine(Px(130));
    ImGui::Checkbox("Reflections", &look.reflections);
    ImGui::Checkbox("Lines", &look.lines);
    ImGui::SetItemTooltip("One line for each metre of the floor (L)");
    ImGui::EndDisabled();
    ImGui::SameLine(Px(130));
    ImGui::Checkbox("Overdraw", &look.overdraw);
    ImGui::SetItemTooltip("How many times each pixel is painted: what an effect costs the video card (O)");
}

void App::Views() {
    const float third = (ImGui::GetContentRegionAvail().x - 2 * Px(4)) / 3;
    for (const auto& [name, view, help] : {std::tuple{"Near", View::Hero, "Low and near, to see the shape (1)"}, std::tuple{"Review", View::Review, "That of the pictures of `uzvfx preview` (2)"},
                                           std::tuple{"Game", View::Game, "From the distance of the game (3)"}}) {
        if (Choice(name, m_view == view, {third, 0})) SetView(view, false);
        ImGui::SetItemTooltip("%s", help);
        if (view != View::Game) ImGui::SameLine(0, Px(4));
    }
}

void App::Emitters() {
    const std::vector<render::Emitter>& emitters = m_scene->opened->effect.emitters;
    const std::vector<render::EmitterState>& states = m_scene->player.Now().Emitters();
    const uint32_t all = emitters.size() >= 32 ? ~0u : (1u << emitters.size()) - 1;
    uint32_t& shown = m_scene->emitters;
    for (size_t i = 0; i < emitters.size(); ++i) {
        const uint32_t bit = 1u << i;
        ImGui::PushID(static_cast<int>(i));
        bool on = shown & bit;
        if (ImGui::Checkbox("##on", &on)) shown ^= bit;
        ImGui::SameLine();
        const float number = Px(38), button = Px(46), name = ImGui::GetContentRegionAvail().x - number - button - Px(4);
        const ImVec2 at = ImGui::GetCursorScreenPos();
        Fitting(*ImGui::GetWindowDrawList(), {at.x, at.y + ImGui::GetStyle().FramePadding.y}, name, on ? kText : kDim, emitters[i].id);
        char count[16];
        std::snprintf(count, sizeof(count), "%zu", states[i].particles.size());
        ImGui::GetWindowDrawList()->AddText({at.x + name + number - ImGui::CalcTextSize(count).x - Px(6), at.y + ImGui::GetStyle().FramePadding.y}, kDim, count);
        ImGui::SetCursorScreenPos({at.x + name + number, at.y});
        const bool alone = (shown & all) == bit;
        if (Choice("Only", alone, {button, 0})) shown = alone ? ~0u : bit;
        ImGui::PopID();
    }
}

/// The game can set them, so they are tried here. The file does not change.
void App::Parameters() {
    json::Value& effect = m_scene->opened->checked.effect;
    json::Object& root = std::get<json::Object>(effect.data);
    const auto found = root.find("parameters");
    if (found == root.end() || json::AsObject(found->second).empty()) {
        ImGui::TextDisabled("This effect has none.");
        return;
    }
    bool changed = false;
    size_t place = 0;
    for (auto& [id, value] : std::get<json::Object>(found->second.data)) {
        const size_t mine = place++;  // the effect keeps them in the same order
        json::Object& parameter = std::get<json::Object>(value.data);
        const std::string& type = json::AsText(parameter.at("type"));
        json::Value& now = parameter.at("default");
        ImGui::PushID(id.c_str());
        ImGui::TextDisabled("%s", id.c_str());
        if (const json::Value* description = json::Find(parameter, "description")) ImGui::SetItemTooltip("%s", json::AsText(*description).c_str());
        ImGui::SetNextItemWidth(-1);
        if (type == "float") {
            // A curve moves it by itself, until someone takes hold of it.
            const bool moves = parameter.contains("preview");
            auto number = moves ? m_scene->opened->effect.Given(mine, m_scene->player.Now().Clock())[0] : static_cast<float>(json::AsNumber(now));
            if (ImGui::SliderFloat("##value", &number, static_cast<float>(json::AsNumber(parameter.at("min"))), static_cast<float>(json::AsNumber(parameter.at("max"))), "%.3g")) {
                now = double{number};
                parameter.erase("preview");
                changed = true;
            }
        } else {
            float numbers[3];
            for (size_t i = 0; i < 3; ++i) numbers[i] = static_cast<float>(json::AsNumber(json::AsArray(now)[i]));
            const bool color = type == "color";
            if (color ? ImGui::ColorEdit3("##value", numbers, ImGuiColorEditFlags_Float | ImGuiColorEditFlags_HDR) : ImGui::DragFloat3("##value", numbers, 1)) {
                now = json::Array{double{numbers[0]}, double{numbers[1]}, double{numbers[2]}};
                changed = true;
            }
        }
        ImGui::PopID();
    }
    if (ImGui::Button("As in the file", {ImGui::GetContentRegionAvail().x, 0})) {
        effect = json::Parse(m_scene->opened->package.files.at("effect.json"));
        changed = true;
    }
    if (changed) Reload();
}

void App::Reload() {
    m_scene->opened->effect = render::Load(m_scene->opened->checked, m_scene->opened->package.files);
    m_seen.reset();
}

void App::Counted() {
    const Opened& opened = *m_scene->opened;
    Number("Particles now", "%.0f", static_cast<double>(m_scene->player.Now().Alive()));
    Number("Particles at most", "%.0f", static_cast<double>(opened.course.most));
    Number("Covers of the picture", "%.1f %%", m_measured.coverage * 100);
    Number("Light added", "%.2f", m_measured.light);
    Number("Brightest", "%.1f", m_measured.peak);
    Number("Overdraw, mean", "%.1f", m_measured.overdraw);
    Number("Overdraw, most", "%.0f", m_measured.mostOverdraw);
    Number("Time for a picture", "%.1f ms", m_frameTime);
    ImGui::PushTextWrapPos(0);
    std::map<std::string, std::string> warnings;  // each once, with all the places that it is about
    for (const package::Finding& warning : opened.checked.warnings) warnings[warning.message] += warning.path.empty() ? "" : warning.path + "\n";
    for (const auto& [message, places] : warnings) {
        ImGui::PushStyleColor(ImGuiCol_Text, kWarning);
        ImGui::TextUnformatted(message.c_str());
        ImGui::PopStyleColor();
        if (!places.empty()) ImGui::SetItemTooltip("%s", places.c_str());
    }
    ImGui::PopTextWrapPos();
}

}  // namespace uzvfx::view
