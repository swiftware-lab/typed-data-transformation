// "store" backend: no compression. Useful to measure the pure transform cost.
#include <cstring>

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

class StoreContext final : public CodecContext {
 public:
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (cap < n) return 0;
    std::memcpy(dst, src, n);
    return n;
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (n != dst_n) throw FormatError("store: stream size mismatch");
    std::memcpy(dst, src, n);
  }
};

class StoreCodec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Store; }
  const char* name() const noexcept override { return "store"; }
  std::size_t bound(std::size_t n) const noexcept override { return n; }
  int default_level() const noexcept override { return 0; }
  std::unique_ptr<CodecContext> make_context(int) const override {
    return std::make_unique<StoreContext>();
  }
};

}  // namespace

const Codec* store_codec() noexcept {
  static const StoreCodec codec;
  return &codec;
}

}  // namespace tdt::detail
