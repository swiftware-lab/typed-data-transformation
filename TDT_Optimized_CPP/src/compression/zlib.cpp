// zlib (DEFLATE) backend. The z_stream objects are initialised once per thread
// and recycled with deflateReset / inflateReset, which avoids re-allocating
// the ~256 KiB deflate state for every stream.
#include <zlib.h>

#include "compression/backends.hpp"

namespace tdt::detail {
namespace {

class ZlibContext final : public CodecContext {
 public:
  explicit ZlibContext(int level) : level_(level) {}
  ~ZlibContext() override {
    if (c_init_) deflateEnd(&c_);
    if (d_init_) inflateEnd(&d_);
  }
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (n > 0x7fffffffu) throw Error("zlib: block too large");
    if (cap > 0x7fffffffu) cap = 0x7fffffffu;
    if (!c_init_) {
      c_ = z_stream{};
      if (deflateInit(&c_, level_) != Z_OK) throw Error("zlib: deflateInit failed");
      c_init_ = true;
    } else if (deflateReset(&c_) != Z_OK) {
      throw Error("zlib: deflateReset failed");
    }
    c_.next_in = const_cast<Bytef*>(src);
    c_.avail_in = static_cast<uInt>(n);
    c_.next_out = dst;
    c_.avail_out = static_cast<uInt>(cap);
    const int r = deflate(&c_, Z_FINISH);
    if (r == Z_STREAM_END) return cap - c_.avail_out;
    if (r == Z_OK || r == Z_BUF_ERROR) return 0;  // output buffer exhausted
    throw Error("zlib: deflate failed");
  }
  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (n > 0x7fffffffu || dst_n > 0x7fffffffu) throw FormatError("zlib: stream too large");
    if (!d_init_) {
      d_ = z_stream{};
      if (inflateInit(&d_) != Z_OK) throw Error("zlib: inflateInit failed");
      d_init_ = true;
    } else if (inflateReset(&d_) != Z_OK) {
      throw Error("zlib: inflateReset failed");
    }
    d_.next_in = const_cast<Bytef*>(src);
    d_.avail_in = static_cast<uInt>(n);
    d_.next_out = dst;
    d_.avail_out = static_cast<uInt>(dst_n);
    const int r = inflate(&d_, Z_FINISH);
    if (r != Z_STREAM_END || d_.avail_out != 0 || d_.avail_in != 0)
      throw FormatError("zlib: corrupted stream");
  }

 private:
  int level_;
  z_stream c_{};
  z_stream d_{};
  bool c_init_ = false;
  bool d_init_ = false;
};

class ZlibCodec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Zlib; }
  const char* name() const noexcept override { return "zlib"; }
  std::size_t bound(std::size_t n) const noexcept override {
    return n + (n >> 12) + (n >> 14) + (n >> 25) + 64;  // >= compressBound(n)
  }
  int default_level() const noexcept override { return 6; }
  std::unique_ptr<CodecContext> make_context(int level) const override {
    if (level == kDefaultLevel) level = default_level();
    if (level < 0 || level > 9) throw Error("zlib: level out of range (0-9)");
    return std::make_unique<ZlibContext>(level);
  }
};

}  // namespace

const Codec* zlib_codec() noexcept {
  static const ZlibCodec codec;
  return &codec;
}

}  // namespace tdt::detail
