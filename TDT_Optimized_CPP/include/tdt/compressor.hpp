// Parallel TDT-based compression (paper Section 4): inspection, fused
// packing + backend compression, fused backend decompression + unpacking, and
// the self-describing container (docs/FORMAT.md).
#ifndef TDT_COMPRESSOR_HPP
#define TDT_COMPRESSOR_HPP

#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "tdt/clustering.hpp"
#include "tdt/codec.hpp"
#include "tdt/features.hpp"
#include "tdt/types.hpp"

namespace tdt {

/// How the bytes of a block are laid out before they reach the backend.
enum class Mode : std::uint8_t {
  /// TDT: pack by component group, compress every group independently. Paper default.
  Tdt = 0,
  /// TDT packing, but the packed block is compressed as a single stream
  /// (the setting of the transform-only comparison in Section 5.2, item 4).
  TdtSingleStream = 1,
  /// No transform: blocks are compressed as they are ("Block" baseline).
  Blocked = 2,
};
const char* to_string(Mode m) noexcept;

inline constexpr std::size_t kDefaultBlockBytes = 256 * 1024;
inline constexpr std::size_t kMaxBlockBytes = std::size_t{1} << 30;

struct Config {
  DataType dtype = DataType::Float32;
  CodecId codec = CodecId::Zstd;
  int level = kDefaultLevel;
  /// Uncompressed block size in bytes; rounded down to a multiple of the
  /// element width. Features are extracted over blocks of the same size.
  std::size_t block_bytes = kDefaultBlockBytes;
  /// 0 = all hardware threads available to OpenMP.
  int threads = 0;
  Mode mode = Mode::Tdt;
  Packing packing = Packing::SameComponent;
  /// Skips inspection and uses this grouping (static / oracle experiments).
  std::optional<Grouping> grouping;
  /// Step I options. `features.block_values == 0` means "one entropy window per
  /// compression block" (paper); `features.threads == 0` inherits `threads`.
  FeatureConfig features;
  /// Step II options.
  SelectionConfig selection;
  /// Stores a 32-bit checksum of every original block and verifies it on decode.
  bool checksum = true;
  /// Collects per-stage CPU time (two clock reads per group per block).
  bool profile = false;
};

struct Stats {
  // sizes
  std::uint64_t original_bytes = 0;
  std::uint64_t compressed_bytes = 0;  ///< complete container, metadata included
  std::uint64_t payload_bytes = 0;     ///< backend output only
  std::uint64_t metadata_bytes = 0;    ///< compressed_bytes - payload_bytes
  std::uint64_t num_blocks = 0;
  std::uint64_t stored_streams = 0;    ///< streams kept raw because they did not shrink
  // decisions
  Grouping grouping;
  int k = 0;
  double score = 0;
  SelectionRule rule = SelectionRule::Metric;
  double singleton_statistic = 0;
  std::uint64_t sampled_blocks = 0;
  int threads = 0;
  bool group_tasks = false;  ///< (block, group) task scheduling was used
  // wall-clock seconds
  double total_seconds = 0;
  double sample_seconds = 0;    ///< sampled-data traversal (histograms)
  double feature_seconds = 0;   ///< entropy statistics + standardization
  double linkage_seconds = 0;   ///< distances + hierarchy
  double metric_seconds = 0;    ///< candidate scoring + selection
  double codec_loop_seconds = 0;  ///< fused pack+compress (or decompress+unpack) loop
  double assemble_seconds = 0;  ///< writing header + index after the loop
  // CPU seconds summed over threads; filled only when Config::profile is set
  double pack_cpu_seconds = 0;
  double codec_cpu_seconds = 0;
  double checksum_cpu_seconds = 0;
  double flush_cpu_seconds = 0;  ///< copying finished units to their final position

  double ratio() const noexcept {
    return compressed_bytes ? static_cast<double>(original_bytes) /
                                  static_cast<double>(compressed_bytes)
                            : 0.0;
  }
  double inspection_seconds() const noexcept {
    return sample_seconds + feature_seconds + linkage_seconds + metric_seconds;
  }
};

/// Owning, uninitialised byte buffer. Unlike std::vector it does not zero-fill,
/// which lets worker threads first-touch the output in parallel.
class Bytes {
 public:
  Bytes() = default;
  explicit Bytes(std::size_t n);
  Bytes(Bytes&&) noexcept = default;
  Bytes& operator=(Bytes&&) noexcept = default;
  std::uint8_t* data() noexcept { return p_.get(); }
  const std::uint8_t* data() const noexcept { return p_.get(); }
  std::size_t size() const noexcept { return n_; }
  bool empty() const noexcept { return n_ == 0; }
  /// Reduces the size to n bytes and releases the unused capacity.
  void shrink(std::size_t n) noexcept;
  std::vector<std::uint8_t> to_vector() const { return {data(), data() + n_}; }

 private:
  struct Free {
    void operator()(std::uint8_t* p) const noexcept { std::free(p); }
  };
  std::unique_ptr<std::uint8_t, Free> p_;
  std::size_t n_ = 0;
};

/// Runs Algorithm 1 lines 1-9 on a buffer: feature extraction, clustering and
/// grouping selection. `bytes` is rounded down to whole elements.
Selection inspect(const void* data, std::size_t bytes, const Config& config,
                  FeatureMatrix* features = nullptr);

/// Compresses `bytes` bytes of raw element data. Lossless for any byte
/// content: values are never interpreted as numbers.
Bytes compress(const void* data, std::size_t bytes, const Config& config, Stats* stats = nullptr);

/// Same as compress(), writing the container into a caller-owned buffer (no
/// allocation of the result). Returns the container size; throws Error when
/// `out_capacity` is too small. max_compressed_size() is always sufficient.
std::size_t compress_into(const void* data, std::size_t bytes, const Config& config, void* out,
                          std::size_t out_capacity, Stats* stats = nullptr);
std::size_t max_compressed_size(std::size_t bytes, const Config& config);

/// Size of the original data described by a container header.
std::uint64_t decompressed_size(const void* compressed, std::size_t bytes);

/// Decompresses into `out` (capacity `out_capacity` >= decompressed_size()).
/// Returns the number of bytes written. Throws FormatError on invalid input.
/// With `profile`, per-stage CPU time (codec, unpack, checksum) is collected.
std::size_t decompress_into(const void* compressed, std::size_t bytes, void* out,
                            std::size_t out_capacity, int threads = 0, Stats* stats = nullptr,
                            bool profile = false);

Bytes decompress(const void* compressed, std::size_t bytes, int threads = 0,
                 Stats* stats = nullptr);

/// File-to-file compression with bounded memory: the input is memory-mapped
/// and every worker writes its finished blocks straight to their final file
/// offset (at most two ~1 MiB units are buffered per thread).
void compress_file(const std::string& input_path, const std::string& output_path,
                   const Config& config, Stats* stats = nullptr);
void decompress_file(const std::string& input_path, const std::string& output_path,
                     int threads = 0, Stats* stats = nullptr);

/// Random access into a container held in memory. Construction parses and
/// validates the header and index; every accessor afterwards is O(1) plus the
/// cost of decoding the requested unit.
class Reader {
 public:
  Reader(const void* compressed, std::size_t bytes);
  ~Reader();
  Reader(Reader&&) noexcept;
  Reader& operator=(Reader&&) noexcept;

  DataType dtype() const noexcept;
  CodecId codec() const noexcept;
  Mode mode() const noexcept;
  Packing packing() const noexcept;
  const Grouping& grouping() const noexcept;
  std::uint64_t original_bytes() const noexcept;
  std::uint64_t num_blocks() const noexcept;
  std::size_t block_bytes() const noexcept;
  /// Number of independently compressed streams per block.
  int streams_per_block() const noexcept;
  /// Uncompressed size of block b (the last block may be shorter).
  std::size_t block_size(std::uint64_t b) const;
  /// Compressed size of one stream.
  std::size_t stream_size(std::uint64_t b, int stream) const;
  /// Decodes block b back to the original interleaved bytes.
  void read_block(std::uint64_t b, std::uint8_t* out) const;
  /// Decodes a single group of block b in packed layout without touching the
  /// other groups. Returns the number of bytes written (values * group size).
  std::size_t read_group(std::uint64_t b, int group, std::uint8_t* out) const;
  /// Decodes one byte component of block b (values bytes). Only the group
  /// containing the component is decompressed.
  std::size_t read_component(std::uint64_t b, int component, std::uint8_t* out) const;

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};

/// Library and container versions.
const char* version() noexcept;

}  // namespace tdt

#endif  // TDT_COMPRESSOR_HPP
