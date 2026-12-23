#pragma once

// XXH64, the 64-bit xxHash, bit-exact with the reference implementation (tests/native_tests.cpp).
// From UzPainter (src/render/xxhash64.h at 0e6e74a7), with the namespace changed.

#include <cstddef>
#include <cstdint>
#include <span>

namespace uzvfx {

/// XXH64 of `data` with `seed`.
[[nodiscard]] uint64_t Xxh64(std::span<const std::byte> data, uint64_t seed = 0);

}  // namespace uzvfx
