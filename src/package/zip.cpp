#include "package/zip.h"

#include <zlib.h>

#include <algorithm>
#include <set>

namespace uzvfx::package {

namespace {

constexpr uint32_t kLocal = 0x04034b50, kCentral = 0x02014b50, kEnd = 0x06054b50;
constexpr size_t kLocalBytes = 30, kCentralBytes = 46, kEndBytes = 22;
constexpr uint16_t kVersion = 20;       // 2.0: deflate
constexpr uint32_t kDate = 0x00210000;  // 1980-01-01 00:00, the first date of the format
constexpr uint64_t kSmall = uint64_t{1} << 20;

void Put16(std::string& out, uint32_t value) {
    out += static_cast<char>(value & 0xFF);
    out += static_cast<char>((value >> 8) & 0xFF);
}
void Put32(std::string& out, uint32_t value) {
    Put16(out, value & 0xFFFF);
    Put16(out, value >> 16);
}
uint32_t Get16(std::string_view bytes, size_t at) {
    return static_cast<uint32_t>(static_cast<unsigned char>(bytes[at])) | (static_cast<uint32_t>(static_cast<unsigned char>(bytes[at + 1])) << 8);
}
uint32_t Get32(std::string_view bytes, size_t at) { return Get16(bytes, at) | (Get16(bytes, at + 2) << 16); }

uint32_t Crc(std::string_view bytes) {
    return static_cast<uint32_t>(crc32_z(0, reinterpret_cast<const Bytef*>(bytes.data()), bytes.size()));
}

Bytef* In(std::string_view bytes) { return reinterpret_cast<Bytef*>(const_cast<char*>(bytes.data())); }

/// Raw deflate. Level, window, memory and strategy are fixed: the bytes of a package depend on them.
std::string Deflate(std::string_view bytes) {
    z_stream stream{};
    if (deflateInit2(&stream, 9, Z_DEFLATED, -15, 8, Z_DEFAULT_STRATEGY) != Z_OK) throw std::runtime_error("zlib: deflateInit2 failed");
    std::string out(deflateBound(&stream, static_cast<uLong>(bytes.size())), '\0');
    stream.next_in = In(bytes);
    stream.avail_in = static_cast<uInt>(bytes.size());
    stream.next_out = In(out);
    stream.avail_out = static_cast<uInt>(out.size());
    const int status = deflate(&stream, Z_FINISH);
    out.resize(stream.total_out);
    deflateEnd(&stream);
    if (status != Z_STREAM_END) throw std::runtime_error("zlib: deflate failed");
    return out;
}

/// Unpacks into exactly `size` bytes; false when the stream holds anything else.
bool Inflate(std::string_view packed, uint64_t size, std::string& out) {
    out.assign(size, '\0');
    char spare = 0;  // zlib needs somewhere to point to when the file is empty
    z_stream stream{};
    if (inflateInit2(&stream, -15) != Z_OK) throw std::runtime_error("zlib: inflateInit2 failed");
    stream.next_in = In(packed);
    stream.avail_in = static_cast<uInt>(packed.size());
    stream.next_out = size ? In(out) : reinterpret_cast<Bytef*>(&spare);
    stream.avail_out = static_cast<uInt>(size);
    const int status = inflate(&stream, Z_FINISH);
    const bool complete = status == Z_STREAM_END && stream.total_out == size && stream.avail_in == 0;
    inflateEnd(&stream);
    return complete;
}

[[noreturn]] void Refuse(const std::string& reason) { throw PackageError("", "not a valid archive: " + reason); }

}  // namespace

std::string NameProblem(std::string_view name) {
    if (name.empty() || name.size() > 100) return "a name has 1 to 100 characters";
    size_t depth = 0;
    for (size_t start = 0; start <= name.size();) {
        const size_t end = std::min(name.find('/', start), name.size());
        const std::string_view step = name.substr(start, end - start);
        start = end + 1;
        if (++depth > 4) return "more than 4 levels of folders";
        if (step.empty() || step.front() == '.' || step.front() == '-' || step.back() == '.') return "a step of the path is empty, or begins or ends with a wrong character";
        for (const char c : step) {
            if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.')) {
                return "only a-z, 0-9, '_', '-' and '.' are allowed";
            }
        }
        // Windows opens a device for these, with any extension.
        const std::string_view stem = step.substr(0, step.find('.'));
        static const std::set<std::string_view> kDevices = {"con", "prn", "aux", "nul"};
        const bool port = stem.size() == 4 && (stem.starts_with("com") || stem.starts_with("lpt")) && stem[3] >= '0' && stem[3] <= '9';
        if (kDevices.contains(stem) || port) return "'" + std::string(stem) + "' is a device name on Windows";
    }
    return {};
}

std::string WriteZip(const Files& files) {
    std::string out, directory;
    for (const auto& [name, bytes] : files) {
        std::string packed;
        // PNG is compressed already. Data that shrinks too much would be refused by the reader.
        bool deflated = !name.ends_with(".png");
        if (deflated) {
            packed = Deflate(bytes);
            deflated = packed.size() < bytes.size() && (bytes.size() <= kSmall || bytes.size() / packed.size() < kMaxRatio);
        }
        const std::string_view data = deflated ? std::string_view(packed) : std::string_view(bytes);
        std::string common;
        Put16(common, kVersion);
        Put16(common, 0);
        Put16(common, deflated ? 8 : 0);
        Put32(common, kDate);
        Put32(common, Crc(bytes));
        Put32(common, static_cast<uint32_t>(data.size()));
        Put32(common, static_cast<uint32_t>(bytes.size()));
        Put16(common, static_cast<uint32_t>(name.size()));
        Put16(common, 0);  // extra field
        Put32(directory, kCentral);
        Put16(directory, kVersion);
        directory += common;
        Put16(directory, 0);  // comment
        Put16(directory, 0);  // disk
        Put16(directory, 0);  // internal attributes
        Put32(directory, 0);  // external attributes
        Put32(directory, static_cast<uint32_t>(out.size()));
        directory += name;
        Put32(out, kLocal);
        out += common;
        out += name;
        out += data;
    }
    const auto start = static_cast<uint32_t>(out.size());
    out += directory;
    Put32(out, kEnd);
    Put32(out, 0);  // disks
    Put16(out, static_cast<uint32_t>(files.size()));
    Put16(out, static_cast<uint32_t>(files.size()));
    Put32(out, static_cast<uint32_t>(directory.size()));
    Put32(out, start);
    Put16(out, 0);  // comment
    return out;
}

std::vector<ZipEntry> ListZip(std::string_view archive) {
    if (archive.size() < kEndBytes || Get32(archive, archive.size() - kEndBytes) != kEnd) Refuse("no directory at its end");
    const size_t end = archive.size() - kEndBytes;
    const uint32_t count = Get16(archive, end + 10);
    const uint64_t directoryBytes = Get32(archive, end + 12), directory = Get32(archive, end + 16);
    if (Get32(archive, end + 4) != 0 || Get16(archive, end + 8) != count) Refuse("it is split in parts");
    if (Get16(archive, end + 20) != 0) Refuse("bytes after its directory");
    if (count > kMaxEntries) Refuse("more than " + std::to_string(kMaxEntries) + " files");
    if (directory + directoryBytes != end) Refuse("its directory is not where it says");

    std::vector<ZipEntry> entries;
    std::set<std::string> names;
    uint64_t at = directory, total = 0;
    for (uint32_t i = 0; i < count; ++i) {
        if (at + kCentralBytes > end || Get32(archive, at) != kCentral) Refuse("its directory is damaged");
        const uint32_t flags = Get16(archive, at + 8), method = Get16(archive, at + 10);
        const uint64_t nameBytes = Get16(archive, at + 28), more = uint64_t{Get16(archive, at + 30)} + Get16(archive, at + 32);
        if (at + kCentralBytes + nameBytes + more > end) Refuse("its directory is damaged");
        ZipEntry entry;
        entry.name = archive.substr(at + kCentralBytes, nameBytes);
        entry.deflated = method == 8;
        entry.crc = Get32(archive, at + 16);
        entry.packed = Get32(archive, at + 20);
        entry.bytes = Get32(archive, at + 24);
        entry.offset = Get32(archive, at + 42);
        at += kCentralBytes + nameBytes + more;
        // The name goes into messages and reports only after it is known to be plain text.
        if (const std::string problem = NameProblem(entry.name); !problem.empty()) Refuse("name of file " + std::to_string(i + 1) + ": " + problem);
        if (!names.insert(entry.name).second) throw PackageError(entry.name, "is in the archive twice");
        if (flags & 0x2061) throw PackageError(entry.name, "is encrypted or patched data");
        if (method != 0 && method != 8) throw PackageError(entry.name, "compression method " + std::to_string(method) + " is not supported");
        if (!entry.deflated && entry.packed != entry.bytes) throw PackageError(entry.name, "has two different sizes");
        if (entry.bytes > kMaxFileBytes) throw PackageError(entry.name, "is larger than " + std::to_string(kMaxFileBytes >> 20) + " MiB");
        if (entry.bytes > kSmall && entry.bytes / std::max<uint64_t>(entry.packed, 1) >= kMaxRatio) {
            throw PackageError(entry.name, "is compressed more than " + std::to_string(kMaxRatio) + " times");
        }
        total += entry.bytes;
        entries.push_back(std::move(entry));
    }
    if (at != end) Refuse("its directory is damaged");
    if (total > kMaxTotalBytes) Refuse("larger than " + std::to_string(kMaxTotalBytes >> 20) + " MiB when unpacked");

    // The data of two entries may not overlap: a small file could otherwise unpack into a huge one.
    std::vector<const ZipEntry*> order;
    for (const ZipEntry& entry : entries) order.push_back(&entry);
    std::sort(order.begin(), order.end(), [](const ZipEntry* a, const ZipEntry* b) { return a->offset < b->offset; });
    uint64_t free = 0;
    for (const ZipEntry* entry : order) {
        const uint64_t offset = entry->offset;
        if (offset < free || offset + kLocalBytes > directory || Get32(archive, offset) != kLocal) throw PackageError(entry->name, "is not where the directory says");
        const uint64_t nameBytes = Get16(archive, offset + 26);
        free = offset + kLocalBytes + nameBytes + Get16(archive, offset + 28) + entry->packed;
        if (free > directory) throw PackageError(entry->name, "is not where the directory says");
        if (archive.substr(offset + kLocalBytes, nameBytes) != entry->name) throw PackageError(entry->name, "has another name in its own header");
    }
    return entries;
}

Files ReadZip(std::string_view archive) {
    Files files;
    for (const ZipEntry& entry : ListZip(archive)) {
        const uint64_t start = entry.offset + kLocalBytes + Get16(archive, entry.offset + 26) + Get16(archive, entry.offset + 28);
        const std::string_view packed = archive.substr(start, entry.packed);
        std::string bytes;
        if (!entry.deflated) bytes = packed;
        else if (!Inflate(packed, entry.bytes, bytes)) throw PackageError(entry.name, "its compressed data is damaged");
        if (Crc(bytes) != entry.crc) throw PackageError(entry.name, "its checksum is wrong");
        files.emplace(entry.name, std::move(bytes));
    }
    return files;
}

}  // namespace uzvfx::package
