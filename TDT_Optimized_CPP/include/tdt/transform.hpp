// Step III of Algorithm 1 (paper Section 3.4): packing and its inverse.
//
// Packed layout of one block of N values with grouping G:
//   group g occupies bytes [N * begin(g), N * (begin(g) + size(g))), where
//   begin(g) is the number of components in the preceding groups.
//   SameComponent: component order[p] occupies [N * p, N * (p + 1)).
//   SameValue:     byte (j * size(g) + i) of group g is component
//                  order[begin(g) + i] of value j.
// Every group is therefore one contiguous range that can be compressed and
// decompressed on its own, and every block/group/component is addressable in
// O(1) from (block index, grouping).
#ifndef TDT_TRANSFORM_HPP
#define TDT_TRANSFORM_HPP

#include <cstddef>
#include <cstdint>

#include "tdt/types.hpp"

namespace tdt {

/// Packs a whole block of n values in one traversal; writes exactly n * width
/// bytes (the kernels never read or write outside their buffers).
void pack_block(const std::uint8_t* src, std::size_t n, const Grouping& g, Packing packing,
                std::uint8_t* dst);

/// Inverse of pack_block. `src` needs n * width readable bytes, `dst` n * width.
/// `streaming` requests non-temporal stores: use it only when the destination
/// is far larger than the CPU cache and is not read back immediately.
void unpack_block(const std::uint8_t* src, std::size_t n, const Grouping& g, Packing packing,
                  std::uint8_t* dst, bool streaming = false);

/// memcpy; with `streaming` large copies use non-temporal stores.
void copy_bytes(std::uint8_t* dst, const std::uint8_t* src, std::size_t n, bool streaming) noexcept;

/// Outputs of at least this many bytes are written with non-temporal stores by
/// the compression pipeline (default 64 MiB; SIZE_MAX disables, 0 forces).
/// Purely a performance knob: it never changes the bytes produced.
std::size_t streaming_store_threshold() noexcept;
void set_streaming_store_threshold(std::size_t bytes) noexcept;

/// Packs a single group (used when groups are scheduled as independent tasks).
/// Writes n * group_size(group) bytes.
void pack_group(const std::uint8_t* src, std::size_t n, const Grouping& g, int group,
                Packing packing, std::uint8_t* dst);

/// Scatters one decoded group back into the interleaved block.
void unpack_group(const std::uint8_t* src, std::size_t n, const Grouping& g, int group,
                  Packing packing, std::uint8_t* dst);

enum class SimdLevel : std::uint8_t { Scalar = 0, Ssse3 = 1, Avx2 = 2 };
/// Instruction set selected at run time for the packing kernels.
SimdLevel active_simd_level() noexcept;
/// Caps the instruction set (testing and benchmarking). Returns the level in effect.
SimdLevel set_simd_level(SimdLevel max_level) noexcept;
const char* to_string(SimdLevel l) noexcept;

}  // namespace tdt

#endif  // TDT_TRANSFORM_HPP
