// bzip2 backend. The level is the bzip2 block size in units of 100 kB (1-9).
#include <bzlib.h>

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

class Bzip2Context final : public CodecContext {
 public:
  explicit Bzip2Context(int level) : level_(level) {}
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (n > 0x7fffffffu) throw Error("bzip2: block too large");
    unsigned int out = cap > 0x7fffffffu ? 0x7fffffffu : static_cast<unsigned int>(cap);
    const int r = BZ2_bzBuffToBuffCompress(reinterpret_cast<char*>(dst), &out,
                                           const_cast<char*>(reinterpret_cast<const char*>(src)),
                                           static_cast<unsigned int>(n), level_, 0, 0);
    if (r == BZ_OK) return out;
    if (r == BZ_OUTBUFF_FULL) return 0;
    throw Error("bzip2: compression failed");
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (n > 0x7fffffffu || dst_n > 0x7fffffffu) throw FormatError("bzip2: stream too large");
    unsigned int out = static_cast<unsigned int>(dst_n);
    const int r = BZ2_bzBuffToBuffDecompress(reinterpret_cast<char*>(dst), &out,
                                             const_cast<char*>(reinterpret_cast<const char*>(src)),
                                             static_cast<unsigned int>(n), 0, 0);
    if (r != BZ_OK || out != dst_n) throw FormatError("bzip2: corrupted stream");
  }

 private:
  int level_;
};

class Bzip2Codec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Bzip2; }
  const char* name() const noexcept override { return "bzip2"; }
  std::size_t bound(std::size_t n) const noexcept override { return n + n / 100 + 600; }
  int default_level() const noexcept override { return 9; }
  std::unique_ptr<CodecContext> make_context(int level) const override {
    if (level == kDefaultLevel) level = default_level();
    if (level < 1 || level > 9) throw Error("bzip2: level out of range (1-9)");
    return std::make_unique<Bzip2Context>(level);
  }
};

}  // namespace

const Codec* bzip2_codec() noexcept {
  static const Bzip2Codec codec;
  return &codec;
}

}  // namespace tdt::detail
