// Zstandard backend. One ZSTD_CCtx / ZSTD_DCtx per thread, reused for every
// stream, so the per-block cost excludes context allocation and table setup.
#include <zstd.h>
#include <zstd_errors.h>

#include <string>

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

class ZstdContext final : public CodecContext {
 public:
  explicit ZstdContext(int level) : level_(level) {}
  ~ZstdContext() override {
    ZSTD_freeCCtx(cctx_);
    ZSTD_freeDCtx(dctx_);
  }
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (!cctx_ && !(cctx_ = ZSTD_createCCtx())) throw Error("zstd: cannot allocate CCtx");
    const std::size_t r = ZSTD_compressCCtx(cctx_, dst, cap, src, n, level_);
    if (ZSTD_isError(r)) {
      if (ZSTD_getErrorCode(r) == ZSTD_error_dstSize_tooSmall) return 0;
      throw Error(std::string("zstd: ") + ZSTD_getErrorName(r));
    }
    return r;
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (!dctx_ && !(dctx_ = ZSTD_createDCtx())) throw Error("zstd: cannot allocate DCtx");
    const std::size_t r = ZSTD_decompressDCtx(dctx_, dst, dst_n, src, n);
    if (ZSTD_isError(r)) throw FormatError(std::string("zstd: ") + ZSTD_getErrorName(r));
    if (r != dst_n) throw FormatError("zstd: decoded size mismatch");
  }

 private:
  int level_;
  ZSTD_CCtx* cctx_ = nullptr;
  ZSTD_DCtx* dctx_ = nullptr;
};

class ZstdCodec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Zstd; }
  const char* name() const noexcept override { return "zstd"; }
  std::size_t bound(std::size_t n) const noexcept override { return ZSTD_compressBound(n); }
  int default_level() const noexcept override { return ZSTD_CLEVEL_DEFAULT; }
  std::unique_ptr<CodecContext> make_context(int level) const override {
    if (level == kDefaultLevel) level = default_level();
    if (level < ZSTD_minCLevel() || level > ZSTD_maxCLevel()) throw Error("zstd: level out of range");
    return std::make_unique<ZstdContext>(level);
  }
};

}  // namespace

const Codec* zstd_codec() noexcept {
  static const ZstdCodec codec;
  return &codec;
}

}  // namespace tdt::detail
