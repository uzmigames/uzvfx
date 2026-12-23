#pragma once

// The log of the render core for one uzvfx process: a file chosen by the caller, nothing on the
// console (stdout belongs to the reports), and the warnings kept in memory so that an error can say why.

#include <filesystem>
#include <mutex>
#include <string>
#include <vector>

namespace uzvfx::gpu {

class CoreLog {
public:
    /// Starts the log in `file`. One at a time per process; it must outlive the device.
    explicit CoreLog(const std::filesystem::path& file);
    /// Writes everything to the file and closes it.
    ~CoreLog();
    CoreLog(const CoreLog&) = delete;
    CoreLog& operator=(const CoreLog&) = delete;

    /// Warnings and errors since the start, oldest first.
    std::vector<std::string> Warnings() const;
    /// Only the errors.
    std::vector<std::string> Errors() const;
    /// The warnings that came from the D3D12 debug layer.
    std::vector<std::string> ValidationMessages() const;

private:
    mutable std::mutex m_mutex;
    std::vector<std::string> m_warnings, m_errors;
};

}  // namespace uzvfx::gpu
