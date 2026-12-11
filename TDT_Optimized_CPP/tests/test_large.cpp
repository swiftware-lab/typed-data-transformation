// Round trip of a file larger than 4 GiB through the streaming file API.
// Verifies that no size or offset is truncated to 32 bits. The input is
// generated on disk, never held in memory; comparison is by streaming checksum
// and exact length.
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "tdt/tdt.hpp"

namespace {

constexpr std::uint64_t kValues = (std::uint64_t{4} << 30) / 8 + 12345;  // float64: > 4 GiB
constexpr std::size_t kChunkValues = 1 << 20;

std::uint64_t mix(std::uint64_t h, const std::uint8_t* p, std::size_t n) {
  for (std::size_t i = 0; i + 8 <= n; i += 8) {
    std::uint64_t v;
    std::memcpy(&v, p + i, 8);
    h = (h ^ v) * 0x9E3779B97F4A7C15ULL;
    h ^= h >> 29;
  }
  for (std::size_t i = n & ~std::size_t{7}; i < n; ++i) h = (h ^ p[i]) * 1099511628211ULL;
  return h;
}

std::uint64_t file_hash(const std::string& path, std::uint64_t* size) {
  std::FILE* f = std::fopen(path.c_str(), "rb");
  if (!f) return 0;
  std::vector<std::uint8_t> buf(kChunkValues * 8);
  std::uint64_t h = 7, total = 0;
  for (std::size_t n; (n = std::fread(buf.data(), 1, buf.size(), f)) > 0;) {
    h = mix(h, buf.data(), n);
    total += n;
  }
  std::fclose(f);
  *size = total;
  return h;
}

}  // namespace

int main(int argc, char** argv) {
  const std::string dir = argc > 1 ? argv[1] : ".";
  const std::string in = dir + "/tdt_large_in.f64", mid = dir + "/tdt_large.tdt", out = dir + "/tdt_large_out.f64";
  std::FILE* f = std::fopen(in.c_str(), "wb");
  if (!f) {
    std::fprintf(stderr, "cannot create %s\n", in.c_str());
    return 1;
  }
  std::vector<double> chunk(kChunkValues);
  std::uint64_t h_in = 7, state = 1;
  double x = 0;
  for (std::uint64_t done = 0; done < kValues;) {
    const std::size_t n = static_cast<std::size_t>(std::min<std::uint64_t>(kChunkValues, kValues - done));
    for (std::size_t i = 0; i < n; ++i) {  // random walk: compressible but not trivial
      state = state * 6364136223846793005ULL + 1442695040888963407ULL;
      x += static_cast<double>(static_cast<std::int64_t>(state >> 40) - (1 << 23)) * 1e-3;
      chunk[i] = x;
    }
    if (std::fwrite(chunk.data(), 8, n, f) != n) {
      std::fprintf(stderr, "write failed (disk full?)\n");
      return 1;
    }
    h_in = mix(h_in, reinterpret_cast<const std::uint8_t*>(chunk.data()), n * 8);
    done += n;
  }
  std::fclose(f);

  int rc = 0;
  try {
    tdt::Config cfg;
    cfg.dtype = tdt::DataType::Float64;
    cfg.codec = tdt::find_codec(tdt::CodecId::Zstd) ? tdt::CodecId::Zstd : tdt::CodecId::FastLz;
    cfg.level = cfg.codec == tdt::CodecId::Zstd ? 1 : tdt::kDefaultLevel;
    tdt::Stats cs, ds;
    tdt::compress_file(in, mid, cfg, &cs);
    tdt::decompress_file(mid, out, 0, &ds);
    std::uint64_t size = 0;
    const std::uint64_t h_out = file_hash(out, &size);
    std::printf("original %" PRIu64 " bytes, compressed %" PRIu64 " bytes (ratio %.3f), %" PRIu64 " blocks\n",
                cs.original_bytes, cs.compressed_bytes, cs.ratio(), cs.num_blocks);
    std::printf("compress %.1f s, decompress %.1f s (file I/O included)\n", cs.total_seconds, ds.total_seconds);
    if (cs.original_bytes != kValues * 8 || size != kValues * 8 || h_out != h_in) {
      std::printf("FAIL: reconstructed file differs\n");
      rc = 1;
    } else {
      std::printf("OK: %" PRIu64 " bytes reconstructed bit-exactly\n", size);
    }
  } catch (const std::exception& e) {
    std::printf("FAIL: %s\n", e.what());
    rc = 1;
  }
  std::remove(in.c_str());
  std::remove(mid.c_str());
  std::remove(out.c_str());
  return rc;
}
