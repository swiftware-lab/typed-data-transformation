// Internal: the TDT container (see docs/FORMAT.md).
#ifndef TDT_SRC_PARALLEL_CONTAINER_HPP
#define TDT_SRC_PARALLEL_CONTAINER_HPP

#include <cstddef>
#include <cstdint>
#include <vector>

#include "tdt/compressor.hpp"

namespace tdt::detail {

inline constexpr std::size_t kHeaderBytes = 88;
inline constexpr std::uint8_t kFormatVersion = 1;
inline constexpr std::uint32_t kStoredFlag = 0x80000000u;  ///< stream kept uncompressed
inline constexpr std::uint8_t kFlagChecksum = 1;

struct Layout {
  int width = 0;
  CodecId codec = CodecId::Store;
  Mode mode = Mode::Tdt;
  Packing packing = Packing::SameComponent;
  bool checksum = false;
  Grouping grouping;
  std::int32_t level = 0;
  std::uint64_t total_bytes = 0;
  std::uint64_t block_bytes = 0;
  std::uint64_t num_blocks = 0;
  std::uint64_t payload_bytes = 0;
  std::uint8_t tail[kMaxWidth] = {};
  int tail_len = 0;

  int streams() const noexcept { return mode == Mode::Tdt ? grouping.num_groups : 1; }
  std::uint64_t num_values() const noexcept { return total_bytes / static_cast<std::uint64_t>(width); }
  std::uint64_t block_values() const noexcept { return block_bytes / static_cast<std::uint64_t>(width); }
  std::uint64_t index_bytes() const noexcept {
    return num_blocks * (static_cast<std::uint64_t>(streams()) * 4 + (checksum ? 4 : 0));
  }
  /// Values held by block b.
  std::size_t values_in(std::uint64_t b) const noexcept {
    const std::uint64_t bv = block_values();
    const std::uint64_t first = b * bv;
    const std::uint64_t left = num_values() - first;
    return static_cast<std::size_t>(left < bv ? left : bv);
  }
  /// Uncompressed size of stream s of a block holding nv values.
  std::size_t raw_stream_bytes(std::size_t nv, int s) const noexcept {
    return mode == Mode::Tdt ? nv * grouping.group_size[static_cast<std::size_t>(s)]
                             : nv * static_cast<std::size_t>(width);
  }
};

/// Serialises header + index. `index` holds num_blocks * streams sizes,
/// `sums` num_blocks checksums (ignored unless layout.checksum).
void write_header(const Layout& l, const std::uint32_t* index, const std::uint32_t* sums,
                  std::uint8_t* out);

/// A fully validated container: every later access can trust these fields.
struct Parsed {
  Layout layout;
  const Codec* codec = nullptr;
  const std::uint8_t* index = nullptr;    ///< stream sizes, little-endian u32
  const std::uint8_t* sums = nullptr;     ///< block checksums or nullptr
  const std::uint8_t* payload = nullptr;
  std::vector<std::uint64_t> block_offset;  ///< payload offset of each block (+1 sentinel)

  std::uint32_t size_field(std::uint64_t b, int s) const noexcept;
};

/// Parses and validates a container held in [p, p + n). Throws FormatError.
Parsed parse_container(const std::uint8_t* p, std::size_t n);

}  // namespace tdt::detail

#endif  // TDT_SRC_PARALLEL_CONTAINER_HPP
