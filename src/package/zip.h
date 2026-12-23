#pragma once

// ZIP in memory. Writing gives the same bytes for the same entries: sorted names, no dates, and the
// vendored zlib at a fixed level. Reading trusts nothing: every size and position of the archive is
// checked before a byte is unpacked (docs/analysis/uzvfx-foundation/05-file-format.md, rule 4).

#include <cstdint>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace uzvfx::package {

/// The archive, or a file in it, is malformed or beyond the limits.
class PackageError : public std::runtime_error {
public:
    PackageError(std::string file, const std::string& message) : std::runtime_error(message), m_file(std::move(file)) {}
    /// The entry with the problem; empty when it is the archive itself.
    const std::string& file() const { return m_file; }

private:
    std::string m_file;
};

using Files = std::map<std::string, std::string>;

inline constexpr size_t kMaxEntries = 256;
inline constexpr uint64_t kMaxFileBytes = uint64_t{256} << 20;
inline constexpr uint64_t kMaxTotalBytes = uint64_t{512} << 20;
/// An entry over 1 MiB may not be more than this many times larger than its packed form.
inline constexpr uint64_t kMaxRatio = 250;

struct ZipEntry {
    std::string name;
    bool deflated = false;
    uint32_t crc = 0;
    uint64_t packed = 0;
    uint64_t bytes = 0;
    uint64_t offset = 0;
};

std::string WriteZip(const Files& files);

/// The entries of an archive, in its own order. Throws `PackageError` for anything outside the rules.
std::vector<ZipEntry> ListZip(std::string_view archive);
Files ReadZip(std::string_view archive);

/// Empty when `name` can be a file of a package on any system; otherwise what is wrong with it.
std::string NameProblem(std::string_view name);

}  // namespace uzvfx::package
