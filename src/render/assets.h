#pragma once

// The textures and meshes of a package, decoded for the GPU. Every size and position in a file is checked
// before it is used; a file that cannot be read throws `package::PackageError` with its name.

#include "package/zip.h"
#include "render/effect.h"

#include <cstddef>
#include <cstdint>
#include <vector>

namespace uzvfx::render {

/// Four channels of 16-bit floats in linear light, with every smaller size down to one texel.
struct Picture {
    uint32_t width = 0, height = 0;
    std::vector<std::vector<std::byte>> mips;
};

/// Bytes that the texture will take, from the header of its file.
uint64_t MemoryOf(const TextureAsset& texture, const package::Files& files);

/// Throws for OpenEXR, which our renderer does not read.
Picture LoadPicture(const TextureAsset& texture, const package::Files& files);

/// `Vertex` of shaders/review/inputs.hlsl.
struct Vertex {
    Vec3 position, normal;
    float u = 0, v = 0;
};

struct Triangles {
    std::vector<Vertex> vertices;
    std::vector<uint32_t> indices;  ///< Three per triangle; the front is the side where they run counter-clockwise.
    float reach = 0;                ///< Farthest vertex from the origin.
    size_t materials = 0;           ///< Different ones that the file gives to its triangles.
};

/// The triangles of a GLB, with its nodes applied, in the axes and centimetres of the format.
Triangles LoadMesh(const MeshAsset& mesh, const package::Files& files);

/// The nearest 16-bit float.
uint16_t ToHalf(float value);

}  // namespace uzvfx::render
