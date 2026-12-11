// FastLZ backend (LZ77 family; the "LZ77" foundational compressor of the paper).
// Level 0 = automatic (FastLZ level 1 below 64 KiB, level 2 otherwise), 1 or 2.
#include "fastlz.h"

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

std::size_t fastlz_bound(std::size_t n) noexcept { return n + n / 16 + 66; }

class FastLzContext final : public CodecContext {
 public:
  explicit FastLzContext(int level) : level_(level) {}
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    // FastLZ needs >= 16 input bytes and cannot bound its output.
    if (n < 16 || n > 0x7fffffffu || cap < fastlz_bound(n)) return 0;
    const int r = level_ == 0 ? fastlz_compress(src, static_cast<int>(n), dst)
                              : fastlz_compress_level(level_, src, static_cast<int>(n), dst);
    return r > 0 ? static_cast<std::size_t>(r) : 0;
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (n == 0 || n > 0x7fffffffu || dst_n > 0x7fffffffu) throw FormatError("fastlz: bad stream size");
    const int r = fastlz_decompress(src, static_cast<int>(n), dst, static_cast<int>(dst_n));
    if (r <= 0 || static_cast<std::size_t>(r) != dst_n) throw FormatError("fastlz: corrupted stream");
  }

 private:
  int level_;
};

class FastLzCodec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::FastLz; }
  const char* name() const noexcept override { return "fastlz"; }
  std::size_t bound(std::size_t n) const noexcept override { return fastlz_bound(n); }
  int default_level() const noexcept override { return 0; }
  std::unique_ptr<CodecContext> make_context(int level) const override {
    if (level == kDefaultLevel) level = default_level();
    if (level < 0 || level > 2) throw Error("fastlz: level out of range (0-2)");
    return std::make_unique<FastLzContext>(level);
  }
};

}  // namespace

const Codec* fastlz_codec() noexcept {
  static const FastLzCodec codec;
  return &codec;
}

}  // namespace tdt::detail
