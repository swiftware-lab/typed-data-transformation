// Snappy backend (no levels, no reusable state).
#include <snappy.h>

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

class SnappyContext final : public CodecContext {
 public:
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (cap < snappy::MaxCompressedLength(n)) return 0;  // RawCompress cannot bound its output
    std::size_t out = 0;
    snappy::RawCompress(reinterpret_cast<const char*>(src), n, reinterpret_cast<char*>(dst), &out);
    return out;
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    std::size_t len = 0;
    const char* s = reinterpret_cast<const char*>(src);
    if (!snappy::GetUncompressedLength(s, n, &len) || len != dst_n ||
        !snappy::RawUncompress(s, n, reinterpret_cast<char*>(dst)))
      throw FormatError("snappy: corrupted stream");
  }
};

class SnappyCodec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Snappy; }
  const char* name() const noexcept override { return "snappy"; }
  std::size_t bound(std::size_t n) const noexcept override { return snappy::MaxCompressedLength(n); }
  int default_level() const noexcept override { return 0; }
  std::unique_ptr<CodecContext> make_context(int) const override {
    return std::make_unique<SnappyContext>();
  }
};

}  // namespace

const Codec* snappy_codec() noexcept {
  static const SnappyCodec codec;
  return &codec;
}

}  // namespace tdt::detail
