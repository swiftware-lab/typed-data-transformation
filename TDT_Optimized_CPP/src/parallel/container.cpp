#include "parallel/container.hpp"

#include <cstring>
#include <limits>
#include <string>

#include "util/internal.hpp"

namespace tdt::detail {

namespace {
const std::uint8_t kMagic[4] = {'T', 'D', 'T', 'F'};

[[noreturn]] void bad(const char* what) { throw FormatError(std::string("invalid TDT container: ") + what); }
}  // namespace

// Header layout (little-endian, 88 bytes):
//   0  magic "TDTF"        4  version        5  element width
//   6  codec id            7  mode           8  packing
//   9  flags              10  num_groups    11  tail length
//  12  order[8]           20  group_size[8] 28  level (i32)
//  32  total_bytes (u64)  40  block_bytes   48  num_blocks
//  56  payload_bytes      64  tail[8]       72  hash (u64)   80  reserved
// followed by the index (stream sizes, then optional block checksums) and the
// payload. `hash` is XXH64 over header bytes [0, 72) and the whole index.
void write_header(const Layout& l, const std::uint32_t* index, const std::uint32_t* sums,
                  std::uint8_t* out) {
  std::memset(out, 0, kHeaderBytes);
  std::memcpy(out, kMagic, 4);
  out[4] = kFormatVersion;
  out[5] = static_cast<std::uint8_t>(l.width);
  out[6] = static_cast<std::uint8_t>(l.codec);
  out[7] = static_cast<std::uint8_t>(l.mode);
  out[8] = static_cast<std::uint8_t>(l.packing);
  out[9] = l.checksum ? kFlagChecksum : 0;
  out[10] = l.grouping.num_groups;
  out[11] = static_cast<std::uint8_t>(l.tail_len);
  std::memcpy(out + 12, l.grouping.order.data(), 8);
  std::memcpy(out + 20, l.grouping.group_size.data(), 8);
  store_le<std::int32_t>(out + 28, l.level);
  store_le<std::uint64_t>(out + 32, l.total_bytes);
  store_le<std::uint64_t>(out + 40, l.block_bytes);
  store_le<std::uint64_t>(out + 48, l.num_blocks);
  store_le<std::uint64_t>(out + 56, l.payload_bytes);
  std::memcpy(out + 64, l.tail, 8);
  std::uint8_t* idx = out + kHeaderBytes;
  const std::size_t n_sizes = static_cast<std::size_t>(l.num_blocks) * static_cast<std::size_t>(l.streams());
  if (n_sizes) std::memcpy(idx, index, n_sizes * 4);
  if (l.checksum && l.num_blocks)
    std::memcpy(idx + n_sizes * 4, sums, static_cast<std::size_t>(l.num_blocks) * 4);
  const std::uint64_t h1 = xxh64(out, 72);
  store_le<std::uint64_t>(out + 72, xxh64(idx, static_cast<std::size_t>(l.index_bytes()), h1));
}

std::uint32_t Parsed::size_field(std::uint64_t b, int s) const noexcept {
  return load_le<std::uint32_t>(index + (b * static_cast<std::uint64_t>(layout.streams()) +
                                         static_cast<std::uint64_t>(s)) * 4);
}

Parsed parse_container(const std::uint8_t* p, std::size_t n) {
  if (p == nullptr || n < kHeaderBytes) bad("truncated header");
  if (std::memcmp(p, kMagic, 4) != 0) bad("bad magic");
  if (p[4] != kFormatVersion) bad("unsupported format version");
  Parsed out;
  Layout& l = out.layout;
  l.width = p[5];
  if (l.width != 2 && l.width != 4 && l.width != 8) bad("bad element width");
  if (p[6] > static_cast<std::uint8_t>(CodecId::Huffman)) bad("unknown codec id");
  l.codec = static_cast<CodecId>(p[6]);
  if (p[7] > static_cast<std::uint8_t>(Mode::Blocked)) bad("unknown mode");
  l.mode = static_cast<Mode>(p[7]);
  if (p[8] > static_cast<std::uint8_t>(Packing::SameValue)) bad("unknown packing");
  l.packing = static_cast<Packing>(p[8]);
  if (p[9] & ~kFlagChecksum) bad("unknown flags");
  l.checksum = (p[9] & kFlagChecksum) != 0;
  l.grouping.width = static_cast<std::uint8_t>(l.width);
  l.grouping.num_groups = p[10];
  std::memcpy(l.grouping.order.data(), p + 12, 8);
  std::memcpy(l.grouping.group_size.data(), p + 20, 8);
  try {
    l.grouping.validate();
  } catch (const Error&) {
    bad("bad component grouping");
  }
  l.tail_len = p[11];
  l.level = load_le<std::int32_t>(p + 28);
  l.total_bytes = load_le<std::uint64_t>(p + 32);
  l.block_bytes = load_le<std::uint64_t>(p + 40);
  l.num_blocks = load_le<std::uint64_t>(p + 48);
  l.payload_bytes = load_le<std::uint64_t>(p + 56);
  std::memcpy(l.tail, p + 64, 8);
  if (load_le<std::uint64_t>(p + 80) != 0) bad("reserved field is not zero");

  const auto w = static_cast<std::uint64_t>(l.width);
  if (static_cast<std::uint64_t>(l.tail_len) != l.total_bytes % w) bad("bad tail length");
  if (l.block_bytes == 0 || l.block_bytes % w != 0 || l.block_bytes > kMaxBlockBytes) bad("bad block size");
  const std::uint64_t nv = l.num_values(), bv = l.block_values();
  if (l.num_blocks != nv / bv + (nv % bv ? 1 : 0)) bad("block count does not match the data size");

  // All sizes below are derived from untrusted fields: check before multiplying.
  const std::uint64_t avail = n - kHeaderBytes;
  const std::uint64_t per_block = static_cast<std::uint64_t>(l.streams()) * 4 + (l.checksum ? 4 : 0);
  if (l.num_blocks > avail / per_block) bad("truncated index");
  const std::uint64_t index_bytes = l.num_blocks * per_block;
  if (l.payload_bytes != avail - index_bytes) bad("payload size does not match the container size");

  const std::uint64_t h1 = xxh64(p, 72);
  if (xxh64(p + kHeaderBytes, static_cast<std::size_t>(index_bytes), h1) != load_le<std::uint64_t>(p + 72))
    bad("header/index checksum mismatch");

  out.codec = find_codec(l.codec);
  if (out.codec == nullptr)
    throw Error(std::string("container uses codec '") + to_string(l.codec) +
                "', which is not available in this build");
  out.index = p + kHeaderBytes;
  out.sums = l.checksum ? out.index + l.num_blocks * static_cast<std::uint64_t>(l.streams()) * 4 : nullptr;
  out.payload = p + kHeaderBytes + index_bytes;

  out.block_offset.resize(static_cast<std::size_t>(l.num_blocks) + 1);
  std::uint64_t off = 0;
  const int streams = l.streams();
  for (std::uint64_t b = 0; b < l.num_blocks; ++b) {
    out.block_offset[static_cast<std::size_t>(b)] = off;
    const std::size_t values = l.values_in(b);
    for (int s = 0; s < streams; ++s) {
      const std::uint32_t f = out.size_field(b, s);
      const std::uint64_t size = f & ~kStoredFlag;
      const std::uint64_t raw = l.raw_stream_bytes(values, s);
      if (size == 0) bad("empty stream");
      if ((f & kStoredFlag) && size != raw) bad("stored stream has the wrong size");
      off += size;
      if (off > l.payload_bytes) bad("stream sizes exceed the payload");
    }
  }
  if (off != l.payload_bytes) bad("stream sizes do not add up to the payload size");
  out.block_offset[static_cast<std::size_t>(l.num_blocks)] = off;
  return out;
}

}  // namespace tdt::detail
