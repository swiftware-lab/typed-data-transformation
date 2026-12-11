// Order-0 canonical Huffman backend (the "Huffman" foundational compressor of
// the paper, Section 4.2). Pure entropy coder: it benefits from TDT only
// through decomposition into component groups.
//
// Stream layout
//   byte 0        L = longest code length (1..12), or 0 for a single-symbol stream
//   L == 0:       byte 1 = the symbol
//   L >= 1:       128 bytes = 256 code lengths, 4 bits each (low nibble first),
//                 followed by the LSB-first bit stream of canonical codes.
// Codes are limited to 12 bits so decoding is one lookup in a 4096-entry table.
#include <algorithm>
#include <cstring>

#include "compression/backends.hpp"
#include "util/internal.hpp"

namespace tdt::detail {
namespace {

constexpr int kMaxBits = 12;
constexpr std::size_t kHeader = 1 + 128;

std::size_t huffman_bound(std::size_t n) noexcept { return kHeader + n + n / 2 + 16; }

// Code lengths of an optimal prefix code (two-queue construction on the
// frequency-sorted symbols). Returns the longest length.
int build_lengths(const std::uint32_t* count, std::uint8_t* len) {
  struct Node {
    std::uint64_t w;
    int parent;
  };
  int sym[256];
  int m = 0;
  for (int s = 0; s < 256; ++s) {
    len[s] = 0;
    if (count[s]) sym[m++] = s;
  }
  if (m == 0) return 0;
  if (m == 1) {
    len[sym[0]] = 1;
    return 1;
  }
  std::stable_sort(sym, sym + m, [&](int a, int b) { return count[a] < count[b]; });
  Node node[511];
  for (int i = 0; i < m; ++i) node[i] = {count[sym[i]], -1};
  int leaf = 0, inner = m, next = m;
  auto take = [&]() {
    if (leaf < m && (inner >= next || node[leaf].w <= node[inner].w)) return leaf++;
    return inner++;
  };
  while (next < 2 * m - 1) {
    const int a = take();
    const int b = take();
    node[next] = {node[a].w + node[b].w, -1};
    node[a].parent = next;
    node[b].parent = next;
    ++next;
  }
  int depth[511];
  depth[2 * m - 2] = 0;
  for (int i = 2 * m - 3; i >= 0; --i) depth[i] = depth[node[i].parent] + 1;
  int longest = 0;
  for (int i = 0; i < m; ++i) {
    len[sym[i]] = static_cast<std::uint8_t>(depth[i] > 255 ? 255 : depth[i]);
    longest = std::max(longest, depth[i]);
  }
  return longest;
}

inline std::uint32_t reverse_bits(std::uint32_t v, int n) noexcept {
  std::uint32_t r = 0;
  for (int i = 0; i < n; ++i) r |= ((v >> i) & 1u) << (n - 1 - i);
  return r;
}

// Canonical code assignment in (length, symbol) order; codes are stored
// bit-reversed because the stream is LSB-first.
void assign_codes(const std::uint8_t* len, std::uint16_t* code) {
  int bl_count[kMaxBits + 2] = {};
  for (int s = 0; s < 256; ++s) ++bl_count[len[s]];
  bl_count[0] = 0;
  std::uint32_t next[kMaxBits + 2] = {};
  std::uint32_t c = 0;
  for (int b = 1; b <= kMaxBits; ++b) {
    c = (c + static_cast<std::uint32_t>(bl_count[b - 1])) << 1;
    next[b] = c;
  }
  for (int s = 0; s < 256; ++s)
    code[s] = len[s] ? static_cast<std::uint16_t>(reverse_bits(next[len[s]]++, len[s])) : 0;
}

class HuffmanContext final : public CodecContext {
 public:
  std::size_t compress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                       std::size_t cap) override {
    if (n == 0 || cap < huffman_bound(n)) return 0;
    std::uint32_t count[4][256] = {};
    std::size_t i = 0;
    for (; i + 4 <= n; i += 4) {  // four tables break the increment dependency chain
      ++count[0][src[i]];
      ++count[1][src[i + 1]];
      ++count[2][src[i + 2]];
      ++count[3][src[i + 3]];
    }
    for (; i < n; ++i) ++count[0][src[i]];
    int distinct = 0, last = 0;
    for (int s = 0; s < 256; ++s) {
      count[0][s] += count[1][s] + count[2][s] + count[3][s];
      if (count[0][s]) {
        ++distinct;
        last = s;
      }
    }
    if (distinct == 1) {
      dst[0] = 0;
      dst[1] = static_cast<std::uint8_t>(last);
      return 2;
    }
    std::uint8_t len[256];
    std::uint32_t scaled[256];
    std::memcpy(scaled, count[0], sizeof(scaled));
    int longest = build_lengths(scaled, len);
    while (longest > kMaxBits) {  // flatten the distribution until the code fits 12 bits
      for (int s = 0; s < 256; ++s)
        if (scaled[s]) scaled[s] = (scaled[s] + 1) >> 1;
      longest = build_lengths(scaled, len);
    }
    std::uint16_t code[256];
    assign_codes(len, code);

    dst[0] = static_cast<std::uint8_t>(longest);
    for (int s = 0; s < 256; s += 2) dst[1 + s / 2] = static_cast<std::uint8_t>(len[s] | (len[s + 1] << 4));
    std::uint8_t* op = dst + kHeader;
    std::uint64_t acc = 0;
    int bits = 0;
    auto flush = [&]() {
      store_le<std::uint64_t>(op, acc);
      op += bits >> 3;
      acc >>= bits & ~7;
      bits &= 7;
    };
    i = 0;
    for (; i + 4 <= n; i += 4) {  // 4 x 12 bits + 7 carried bits < 64
      for (int k = 0; k < 4; ++k) {
        const std::uint8_t s = src[i + static_cast<std::size_t>(k)];
        acc |= static_cast<std::uint64_t>(code[s]) << bits;
        bits += len[s];
      }
      flush();
    }
    for (; i < n; ++i) {
      acc |= static_cast<std::uint64_t>(code[src[i]]) << bits;
      bits += len[src[i]];
      flush();
    }
    if (bits) *op++ = static_cast<std::uint8_t>(acc);
    return static_cast<std::size_t>(op - dst);
  }

  void decompress(const std::uint8_t* src, std::size_t n, std::uint8_t* dst,
                  std::size_t dst_n) override {
    if (n < 2) throw FormatError("huffman: truncated stream");
    const int longest = src[0];
    if (longest == 0) {
      if (n != 2) throw FormatError("huffman: bad single-symbol stream");
      std::memset(dst, src[1], dst_n);
      return;
    }
    if (longest > kMaxBits || n < kHeader) throw FormatError("huffman: bad header");
    std::uint8_t len[256];
    std::uint32_t kraft = 0;
    for (int s = 0; s < 256; ++s) {
      len[s] = static_cast<std::uint8_t>((src[1 + s / 2] >> ((s & 1) * 4)) & 15);
      if (len[s] > longest) throw FormatError("huffman: bad code length");
      if (len[s]) kraft += 1u << (longest - len[s]);
    }
    // A complete prefix code fills the table exactly; anything else is corrupt.
    if (kraft != (1u << longest)) throw FormatError("huffman: invalid code");
    std::uint16_t code[256];
    assign_codes(len, code);
    const std::uint32_t size = 1u << longest;
    for (int s = 0; s < 256; ++s) {
      if (!len[s]) continue;
      const std::uint16_t entry = static_cast<std::uint16_t>(s | (len[s] << 8));
      for (std::uint32_t v = code[s]; v < size; v += 1u << len[s]) table_[v] = entry;
    }
    const std::uint32_t mask = size - 1;
    const std::uint8_t* ip = src + kHeader;
    const std::uint8_t* const end = src + n;
    std::uint64_t acc = 0;
    int bits = 0;
    std::size_t o = 0;
    // Fast path: branch-free 8-byte refills while at least 8 input bytes remain.
    while (o + 4 <= dst_n && ip + 8 <= end) {
      acc |= load_le<std::uint64_t>(ip) << bits;
      const int take = (63 - bits) >> 3;
      ip += take;
      bits += take * 8;  // >= 56 valid bits
      for (int k = 0; k < 4; ++k) {
        const std::uint16_t e = table_[acc & mask];
        dst[o++] = static_cast<std::uint8_t>(e);
        acc >>= e >> 8;
        bits -= e >> 8;
      }
    }
    // Careful tail: byte-wise refill, and running out of bits is an error.
    while (o < dst_n) {
      while (bits < longest && ip < end) {
        acc |= static_cast<std::uint64_t>(*ip++) << bits;
        bits += 8;
      }
      const std::uint16_t e = table_[acc & mask];
      const int l = e >> 8;
      if (l > bits) throw FormatError("huffman: truncated bit stream");
      dst[o++] = static_cast<std::uint8_t>(e);
      acc >>= l;
      bits -= l;
    }
    // The encoder pads only the final byte: anything more left over means the
    // stream does not describe exactly dst_n symbols.
    if (static_cast<std::size_t>(end - ip) * 8 + static_cast<std::size_t>(bits) >= 8)
      throw FormatError("huffman: trailing data");
  }

 private:
  std::uint16_t table_[1 << kMaxBits];
};

class HuffmanCodec final : public Codec {
 public:
  CodecId id() const noexcept override { return CodecId::Huffman; }
  const char* name() const noexcept override { return "huffman"; }
  std::size_t bound(std::size_t n) const noexcept override { return huffman_bound(n); }
  int default_level() const noexcept override { return 0; }
  std::unique_ptr<CodecContext> make_context(int) const override {
    return std::make_unique<HuffmanContext>();
  }
};

}  // namespace

const Codec* huffman_codec() noexcept {
  static const HuffmanCodec codec;
  return &codec;
}

}  // namespace tdt::detail
