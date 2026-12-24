#include "render/assets.h"

#include "core/json_access.h"
#include "core/png.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <optional>
#include <set>

namespace uzvfx::render {

using namespace json;
using package::PackageError;

namespace {

constexpr size_t kMaxVertices = 2'000'000;

float FromSrgb(float value) { return value <= 0.04045f ? value / 12.92f : std::pow((value + 0.055f) / 1.055f, 2.4f); }

/// 4x4, column by column, as glTF writes it.
struct Matrix {
    std::array<double, 16> m{1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1};

    Matrix operator*(const Matrix& other) const {
        Matrix out;
        for (size_t column = 0; column < 4; ++column) {
            for (size_t row = 0; row < 4; ++row) {
                double sum = 0;
                for (size_t k = 0; k < 4; ++k) sum += m[k * 4 + row] * other.m[column * 4 + k];
                out.m[column * 4 + row] = sum;
            }
        }
        return out;
    }
    std::array<double, 3> Apply(const std::array<double, 3>& v, double w) const {
        std::array<double, 3> out;
        for (size_t row = 0; row < 3; ++row) out[row] = m[row] * v[0] + m[4 + row] * v[1] + m[8 + row] * v[2] + m[12 + row] * w;
        return out;
    }
    /// Of the 3x3 part; negative when it mirrors.
    double Determinant() const {
        return m[0] * (m[5] * m[10] - m[6] * m[9]) - m[4] * (m[1] * m[10] - m[2] * m[9]) + m[8] * (m[1] * m[6] - m[2] * m[5]);
    }
    /// How a normal turns: the inverse of the transpose, without its scale.
    Matrix ForNormals() const {
        const auto at = [&](size_t row, size_t column) { return m[(column % 3) * 4 + row % 3]; };
        Matrix out;
        const double sign = Determinant() < 0 ? -1 : 1;
        for (size_t row = 0; row < 3; ++row) {
            for (size_t column = 0; column < 3; ++column) {
                out.m[column * 4 + row] = sign * (at(row + 1, column + 1) * at(row + 2, column + 2) - at(row + 1, column + 2) * at(row + 2, column + 1));
            }
        }
        return out;
    }
};

/// The parts of GLB 2.0 that a mesh needs: nodes, triangles, positions, normals, one set of coordinates and indices.
class Glb {
public:
    explicit Glb(std::string_view file) {
        const auto word = [&](size_t at) {
            uint32_t value = 0;
            if (at + 4 > file.size()) throw std::runtime_error("ends in the middle");
            std::memcpy(&value, file.data() + at, 4);
            return value;
        };
        std::string_view text;
        for (size_t at = 12; at + 8 <= file.size();) {
            const size_t size = word(at);
            const uint32_t kind = word(at + 4);
            if (size > file.size() - at - 8) throw std::runtime_error("ends in the middle");
            if (kind == 0x4e4f534a && text.empty()) text = file.substr(at + 8, size);
            if (kind == 0x004e4942 && m_binary.empty()) m_binary = file.substr(at + 8, size);
            at += 8 + size;
        }
        m_root = Parse(text);
        if (const Value* required = Find(AsObject(m_root), "extensionsRequired"); required && !AsArray(*required).empty()) {
            throw std::runtime_error("needs the extension " + AsText(AsArray(*required)[0]) + ", which is not read; export it without compression");
        }
    }

    Triangles Load() {
        const Value* scenes = Find(AsObject(m_root), "scenes");
        if (scenes) {
            const Value* first = Find(AsObject(m_root), "scene");
            for (const Value& node : AsArray(AsObject(AsArray(*scenes).at(first ? Index(*first) : 0)).at("nodes"))) Visit(Index(node), {}, 0);
        }
        if (m_out.indices.empty()) throw std::runtime_error("has no triangles in its scene");
        for (const Vertex& vertex : m_out.vertices) {
            m_out.size.box.Add(vertex.position, {});
            m_out.size.reach = std::max(m_out.size.reach, Length(vertex.position));
        }
        m_out.materials = m_materials.size();
        return std::move(m_out);
    }

private:
    static size_t Index(const Value& value) {
        const int64_t index = std::get<int64_t>(value.data);
        if (index < 0) throw std::out_of_range("negative index");
        return static_cast<size_t>(index);
    }
    static size_t Index(const Object& object, std::string_view key, size_t standard) {
        const Value* found = Find(object, key);
        return found ? Index(*found) : standard;
    }
    const Object& Item(std::string_view list, size_t index) const { return AsObject(AsArray(AsObject(m_root).at(std::string(list))).at(index)); }

    static Matrix Transform(const Object& node) {
        Matrix out;
        if (const Value* matrix = Find(node, "matrix")) {
            for (size_t i = 0; i < 16; ++i) out.m[i] = AsNumber(AsArray(*matrix).at(i));
            return out;
        }
        double t[3] = {0, 0, 0}, s[3] = {1, 1, 1}, q[4] = {0, 0, 0, 1};
        const auto read = [&](const char* key, double* into, size_t count) {
            const Value* found = Find(node, key);
            for (size_t i = 0; found && i < count; ++i) into[i] = AsNumber(AsArray(*found).at(i));
        };
        read("translation", t, 3);
        read("scale", s, 3);
        read("rotation", q, 4);
        const double x = q[0], y = q[1], z = q[2], w = q[3];
        const double turn[9] = {1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 2 * (x * y - z * w), 1 - 2 * (x * x + z * z),
                                2 * (y * z + x * w),     2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)};
        for (size_t column = 0; column < 3; ++column) {
            for (size_t row = 0; row < 3; ++row) out.m[column * 4 + row] = turn[column * 3 + row] * s[column];
            out.m[12 + column] = t[column];
        }
        return out;
    }

    void Visit(size_t index, const Matrix& parent, int depth) {
        if (depth > 64) throw std::runtime_error("has more than 64 nodes inside each other");
        const Object& node = Item("nodes", index);
        // A tree: without this, a few nodes that share their children are visited without end.
        if (!m_visited.insert(index).second) throw std::runtime_error("has a node with two parents, or inside itself");
        const Matrix world = parent * Transform(node);
        if (const Value* mesh = Find(node, "mesh")) {
            for (const Value& primitive : AsArray(Item("meshes", Index(*mesh)).at("primitives"))) Add(AsObject(primitive), world);
        }
        if (const Value* children = Find(node, "children")) {
            for (const Value& child : AsArray(*children)) Visit(Index(child), world, depth + 1);
        }
    }

    /// An accessor whose bytes are known to be inside the file.
    struct Numbers {
        const char* data = nullptr;
        size_t count = 0, stride = 0, components = 0;
        int64_t type = 0;

        double At(size_t item, size_t component) const {
            const char* at = data + item * stride;
            const auto read = [&]<class T>(T value) {
                std::memcpy(&value, at + component * sizeof(T), sizeof(T));
                return static_cast<double>(value);
            };
            switch (type) {
                case 5121: return read(uint8_t{});
                case 5123: return read(uint16_t{});
                case 5125: return read(uint32_t{});
                default: return read(float{});
            }
        }
    };

    Numbers Accessor(size_t index, std::string_view shape, size_t components) const {
        const Object& accessor = Item("accessors", index);
        if (AsText(accessor.at("type")) != shape) throw std::runtime_error("has an accessor that is not " + std::string(shape));
        if (accessor.contains("sparse") || !accessor.contains("bufferView")) throw std::runtime_error("has sparse data, which is not read");
        const Object& view = Item("bufferViews", Index(accessor.at("bufferView")));
        if (Index(view.at("buffer")) != 0) throw std::runtime_error("has data outside the file");
        Numbers out;
        out.type = std::get<int64_t>(accessor.at("componentType").data);
        const size_t bytes = out.type == 5121 ? 1 : out.type == 5123 ? 2 : out.type == 5125 || out.type == 5126 ? 4 : 0;
        if (bytes == 0) throw std::runtime_error("has numbers of an unknown type");
        out.components = components;
        out.count = Index(accessor.at("count"));
        if (out.count == 0) throw std::runtime_error("has an empty list of numbers");
        out.stride = Index(view, "byteStride", bytes * components);
        const size_t start = Index(view, "byteOffset", 0), length = Index(view.at("byteLength")), offset = Index(accessor, "byteOffset", 0);
        if (out.count > kMaxVertices * 3 || out.stride > 4096) throw std::runtime_error("has more than 2 million vertices");
        const size_t needed = (out.count - 1) * out.stride + bytes * components;
        if (start > m_binary.size() || length > m_binary.size() - start || offset > length || needed > length - offset) throw std::runtime_error("has data beyond its end");
        out.data = m_binary.data() + start + offset;
        return out;
    }

    void Add(const Object& primitive, const Matrix& world) {
        if (Index(primitive, "mode", 4) != 4) throw std::runtime_error("has lines, points or strips; only triangles are read");
        const Object& attributes = AsObject(primitive.at("attributes"));
        const Numbers positions = Accessor(Index(attributes.at("POSITION")), "VEC3", 3);
        std::optional<Numbers> normals, coordinates, indices;
        if (const Value* found = Find(attributes, "NORMAL")) normals = Accessor(Index(*found), "VEC3", 3);
        if (const Value* found = Find(attributes, "TEXCOORD_0")) coordinates = Accessor(Index(*found), "VEC2", 2);
        if (const Value* found = Find(primitive, "indices")) indices = Accessor(Index(*found), "SCALAR", 1);
        if ((normals && normals->count != positions.count) || (coordinates && coordinates->count != positions.count)) throw std::runtime_error("has vertices without all their data");
        m_materials.insert(Index(primitive, "material", SIZE_MAX));
        const size_t first = m_out.vertices.size(), corners = indices ? indices->count : positions.count;
        if (first + positions.count > kMaxVertices || m_out.indices.size() + corners > kMaxVertices * 3) throw std::runtime_error("has more than 2 million vertices");

        // glTF is right-handed, in metres, with +Y up. Exchanging Y and Z gives our axes and mirrors, which our
        // left-handed view undoes: the front of a triangle stays the front.
        const auto convert = [](const std::array<double, 3>& v, double k) {
            return Vec3{static_cast<float>(v[0] * k), static_cast<float>(v[2] * k), static_cast<float>(v[1] * k)};
        };
        const Matrix turn = world.ForNormals();
        const double whole = coordinates ? (coordinates->type == 5121 ? 255 : coordinates->type == 5123 ? 65535 : 1) : 1;
        for (size_t i = 0; i < positions.count; ++i) {
            Vertex& vertex = m_out.vertices.emplace_back();
            vertex.position = convert(world.Apply({positions.At(i, 0), positions.At(i, 1), positions.At(i, 2)}, 1), 100);
            if (normals) vertex.normal = Normalize(convert(turn.Apply({normals->At(i, 0), normals->At(i, 1), normals->At(i, 2)}, 0), 1), {0, 0, 1});
            if (coordinates) {
                vertex.u = static_cast<float>(coordinates->At(i, 0) / whole);
                vertex.v = static_cast<float>(coordinates->At(i, 1) / whole);
            }
            if (!std::isfinite(Length(vertex.position)) || !std::isfinite(vertex.u) || !std::isfinite(vertex.v)) throw std::runtime_error("has a vertex that is not a number");
        }
        const bool mirrored = world.Determinant() < 0;
        for (size_t i = 0; i + 2 < corners; i += 3) {
            uint32_t corner[3];
            for (size_t k = 0; k < 3; ++k) {
                const size_t index = indices ? static_cast<size_t>(indices->At(i + k, 0)) : i + k;
                if (index >= positions.count) throw std::runtime_error("has a triangle that names a vertex it does not have");
                corner[k] = static_cast<uint32_t>(first + index);
            }
            // As at the tip of a cone: it covers nothing, and engines leave it out.
            if (Same(corner[0], corner[1]) || Same(corner[1], corner[2]) || Same(corner[2], corner[0])) continue;
            if (mirrored) std::swap(corner[1], corner[2]);
            m_out.indices.insert(m_out.indices.end(), corner, corner + 3);
            if (normals) continue;
            const Vec3 a = m_out.vertices[corner[0]].position, b = m_out.vertices[corner[1]].position, c = m_out.vertices[corner[2]].position;
            for (const uint32_t at : corner) m_out.vertices[at].normal += Cross(c - a, b - a);
        }
        if (!normals) {
            for (size_t i = first; i < m_out.vertices.size(); ++i) m_out.vertices[i].normal = Normalize(m_out.vertices[i].normal, {0, 0, 1});
        }
    }

    /// Whether two corners lie at one place.
    bool Same(uint32_t a, uint32_t b) const {
        const Vec3 way = m_out.vertices[a].position - m_out.vertices[b].position;
        return way.x == 0 && way.y == 0 && way.z == 0;
    }

    Value m_root;
    std::string_view m_binary;
    std::set<size_t> m_visited, m_materials;
    Triangles m_out;
};

}  // namespace

uint16_t ToHalf(float value) {
    const auto bits = std::bit_cast<uint32_t>(value);
    const auto sign = static_cast<uint16_t>(bits >> 16 & 0x8000);
    const float size = std::fabs(value);
    if (!(size < 65520.0f)) return static_cast<uint16_t>(sign | (std::isnan(value) ? 0x7e00 : 0x7c00));
    // Adding a number whose last bit is the last bit of the result rounds to the nearest, ties to even.
    const int exponent = std::max(static_cast<int>(bits >> 23 & 255) - 127, -14);
    const float unit = std::ldexp(1.0f, exponent - 10);
    const auto steps = static_cast<uint32_t>(std::nearbyint(size / unit));
    return static_cast<uint16_t>(sign | (steps + (static_cast<uint32_t>(exponent + 14) << 10)));
}

uint64_t MemoryOf(const TextureAsset& texture, const package::Files& files) {
    if (texture.file.ends_with(".exr")) return 0;
    try {
        const Png png = ReadPngHeader(files.at(texture.file));
        return uint64_t{png.width} * png.height * 8 * 4 / 3;
    } catch (const PngError& error) {
        throw PackageError(texture.file, error.what());
    }
}

Picture LoadPicture(const TextureAsset& texture, const package::Files& files) {
    if (texture.file.ends_with(".exr")) throw PackageError(texture.file, "is OpenEXR, which our renderer does not read; use a PNG of 16 bits");
    Png png;
    try {
        png = DecodePng(files.at(texture.file));
    } catch (const PngError& error) {
        throw PackageError(texture.file, error.what());
    }
    // The value of every possible number, in linear light.
    const size_t range = png.bits == 16 ? 65536 : 256;
    std::vector<float> plain(range), color(range);
    for (size_t i = 0; i < range; ++i) {
        plain[i] = static_cast<float>(i) / static_cast<float>(range - 1);
        color[i] = texture.srgb ? FromSrgb(plain[i]) : plain[i];
    }
    const auto* source = reinterpret_cast<const uint8_t*>(png.pixels.data());
    const auto number = [&](size_t index) { return png.bits == 16 ? size_t{source[index * 2]} << 8 | source[index * 2 + 1] : size_t{source[index]}; };
    const bool grey = png.channels < 3, alpha = png.channels == 2 || png.channels == 4;

    Picture picture{png.width, png.height, {}};
    std::vector<float> level(size_t{png.width} * png.height * 4);
    for (size_t i = 0; i < level.size() / 4; ++i) {
        const size_t at = i * png.channels;
        for (size_t c = 0; c < 3; ++c) level[i * 4 + c] = color[number(at + (grey ? 0 : c))];
        level[i * 4 + 3] = alpha ? plain[number(at + png.channels - 1)] : 1;
    }
    for (uint32_t width = png.width, height = png.height;;) {
        std::vector<std::byte>& bytes = picture.mips.emplace_back(level.size() * 2);
        for (size_t i = 0; i < level.size(); ++i) {
            const uint16_t half = ToHalf(level[i]);
            std::memcpy(&bytes[i * 2], &half, 2);
        }
        if (width == 1 && height == 1) return picture;
        const uint32_t nextWidth = std::max(1u, width / 2), nextHeight = std::max(1u, height / 2);
        std::vector<float> next(size_t{nextWidth} * nextHeight * 4);
        for (uint32_t y = 0; y < nextHeight; ++y) {
            const size_t above = size_t{y * 2} * width, below = size_t{std::min(y * 2 + 1, height - 1)} * width;
            for (uint32_t x = 0; x < nextWidth; ++x) {
                const size_t left = x * 2, right = std::min(x * 2 + 1, width - 1);
                for (size_t c = 0; c < 4; ++c) {
                    next[(size_t{y} * nextWidth + x) * 4 + c] =
                        (level[(above + left) * 4 + c] + level[(above + right) * 4 + c] + level[(below + left) * 4 + c] + level[(below + right) * 4 + c]) / 4;
                }
            }
        }
        level = std::move(next);
        width = nextWidth;
        height = nextHeight;
    }
}

Triangles LoadMesh(const MeshAsset& mesh, const package::Files& files) {
    try {
        return Glb(files.at(mesh.file)).Load();
    } catch (const std::bad_variant_access&) {
        throw PackageError(mesh.file, "has a value of the wrong type");
    } catch (const std::out_of_range&) {
        throw PackageError(mesh.file, "names something it does not have");
    } catch (const std::runtime_error& error) {
        throw PackageError(mesh.file, error.what());
    }
}

}  // namespace uzvfx::render
