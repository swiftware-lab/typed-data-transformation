// LZ4 backend. level <= 0 selects the fast compressor (acceleration 1 - level),
// level >= 1 selects LZ4HC at that level. The paper evaluates LZ4HC level 3,
// which is the default. Hash-table state is allocated once per thread.
#include <lz4.h>
#include <lz4hc.h>

#include <cstdlib>

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

class Lz4Context final : public CodecContext {
 public:
  explicit Lz4Context(int level) : level_(level) {}
  ~Lz4Context() override { std::free(state_); }
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (n > static_cast<std::size_t>(LZ4_MAX_INPUT_SIZE)) throw Error("lz4: block too large");
    if (cap > static_cast<std::size_t>(LZ4_MAX_INPUT_SIZE)) cap = LZ4_MAX_INPUT_SIZE;
    if (!state_) {
      state_ = std::malloc(static_cast<std::size_t>(level_ > 0 ? LZ4_sizeofStateHC() : LZ4_sizeofState()));
      if (!state_) throw Error("lz4: cannot allocate state");
    }
    const char* s = reinterpret_cast<const char*>(src);
    char* d = reinterpret_cast<char*>(dst);
    const int r = level_ > 0
                      ? LZ4_compress_HC_extStateHC(state_, s, d, static_cast<int>(n),
                                                   static_cast<int>(cap), level_)
                      : LZ4_compress_fast_extState(state_, s, d, static_cast<int>(n),
                                                   static_cast<int>(cap), 1 - level_);
    return r > 0 ? static_cast<std::size_t>(r) : 0;
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (n > static_cast<std::size_t>(LZ4_MAX_INPUT_SIZE) || dst_n > static_cast<std::size_t>(LZ4_MAX_INPUT_SIZE))
      throw FormatError("lz4: stream too large");
    const int r = LZ4_decompress_safe(reinterpret_cast<const char*>(src), reinterpret_cast<char*>(dst),
                                      static_cast<int>(n), static_cast<int>(dst_n));
    if (r < 0 || static_cast<std::size_t>(r) != dst_n) throw FormatError("lz4: corrupted stream");
  }

 private:
  int level_;
  void* state_ = nullptr;
};

class Lz4Codec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Lz4; }
  const char* name() const noexcept override { return "lz4"; }
  std::size_t bound(std::size_t n) const noexcept override {
    return n <= static_cast<std::size_t>(LZ4_MAX_INPUT_SIZE) ? static_cast<std::size_t>(LZ4_compressBound(static_cast<int>(n)))
                                                             : n + n / 255 + 16;
  }
  int default_level() const noexcept override { return 3; }
  std::unique_ptr<CodecContext> make_context(int level) const override {
    if (level == kDefaultLevel) level = default_level();
    if (level > LZ4HC_CLEVEL_MAX || level < -65536) throw Error("lz4: level out of range");
    return std::make_unique<Lz4Context>(level);
  }
};

}  // namespace

const Codec* lz4_codec() noexcept {
  static const Lz4Codec codec;
  return &codec;
}

}  // namespace tdt::detail
