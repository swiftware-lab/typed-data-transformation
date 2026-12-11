// Backend compressor abstraction (paper Section 4.2).
//
// A Codec is a stateless description of a backend. A CodecContext owns the
// reusable per-thread state (e.g. ZSTD_CCtx, LZ4 hash tables, z_stream) so that
// no backend allocates inside the per-block loop.
#ifndef TDT_CODEC_HPP
#define TDT_CODEC_HPP

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "tdt/types.hpp"

namespace tdt {

/// Stable on-disk identifiers. Never renumber.
enum class CodecId : std::uint8_t {
  Store = 0,
  Zstd = 1,
  Lz4 = 2,
  Snappy = 3,
  Zlib = 4,
  Bzip2 = 5,
  FastLz = 6,
  Huffman = 7,
};

/// Sentinel meaning "the backend's default level".
inline constexpr int kDefaultLevel = -1000000;

class CodecContext {
 public:
  virtual ~CodecContext() = default;
  /// Compresses src[0, n) into dst[0, cap). Returns the compressed size, or 0
  /// when the output does not fit in `cap` (the caller then stores raw bytes).
  virtual std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                               std::size_t cap) = 0;
  /// Decompresses exactly `dst_n` bytes. Throws FormatError on any mismatch.
  /// Must be safe on arbitrary (corrupted) input.
  virtual void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                          std::size_t dst_n) = 0;
};

class Codec {
 public:
  virtual ~Codec() = default;
  virtual CodecId id() const noexcept = 0;
  virtual const char* name() const noexcept = 0;
  /// Worst-case compressed size for n input bytes.
  virtual std::size_t bound(std::size_t n) const noexcept = 0;
  virtual int default_level() const noexcept = 0;
  /// Largest input a single call accepts.
  virtual std::size_t max_input() const noexcept { return std::size_t{1} << 30; }
  virtual std::unique_ptr<CodecContext> make_context(int level) const = 0;
};

/// Returns the backend or throws Error when it was not compiled in.
const Codec& get_codec(CodecId id);
const Codec* find_codec(CodecId id) noexcept;
const Codec& get_codec(const std::string& name);
/// Backends available in this build, in CodecId order.
std::vector<const Codec*> available_codecs();
const char* to_string(CodecId id) noexcept;

}  // namespace tdt

#endif  // TDT_CODEC_HPP
