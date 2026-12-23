#include "gpu/core_log.h"

#include "log.h"

#include <spdlog/sinks/callback_sink.h>

namespace uzvfx::gpu {

CoreLog::CoreLog(const std::filesystem::path& file) {
    const std::u8string path = file.u8string();
    uz::LogInit(std::string(path.begin(), path.end()).c_str());
    uz::LogSuppressConsole();
    uz::LogSetLevel(uz::LogLevel::Info);
    uz::LogAddSink(std::make_shared<spdlog::sinks::callback_sink_mt>([this](const spdlog::details::log_msg& message) {
        if (message.level < spdlog::level::warn) return;
        const std::lock_guard lock(m_mutex);
        m_warnings.emplace_back(message.payload.data(), message.payload.size());
        if (message.level >= spdlog::level::err) m_errors.push_back(m_warnings.back());
    }));
}

CoreLog::~CoreLog() { uz::LogShutdown(); }

std::vector<std::string> CoreLog::Warnings() const {
    const std::lock_guard lock(m_mutex);
    return m_warnings;
}

std::vector<std::string> CoreLog::Errors() const {
    const std::lock_guard lock(m_mutex);
    return m_errors;
}

std::vector<std::string> CoreLog::ValidationMessages() const {
    std::vector<std::string> out = Warnings();
    std::erase_if(out, [](const std::string& line) { return !line.starts_with("D3D12 debug "); });
    return out;
}

}  // namespace uzvfx::gpu
