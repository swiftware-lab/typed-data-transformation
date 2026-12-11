// Minimal use of the TDT library: compress a float32 array, inspect the
// decision that was taken, decompress and verify bit-exact reconstruction.
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

#include "tdt/tdt.hpp"

int main() {
  std::vector<float> values(1 << 20);
  for (std::size_t i = 0; i < values.size(); ++i)
    values[i] = 20.0f + 5.0f * std::sin(static_cast<float>(i) * 1e-3f);

  tdt::Config cfg;
  cfg.dtype = tdt::DataType::Float32;
  // Use Zstandard when this build has it, the bundled FastLZ otherwise.
  cfg.codec = tdt::find_codec(tdt::CodecId::Zstd) ? tdt::CodecId::Zstd : tdt::CodecId::FastLz;

  tdt::Stats stats;
  const tdt::Bytes packed = tdt::compress(values.data(), values.size() * sizeof(float), cfg, &stats);
  std::printf("grouping %s, ratio %.3f, inspection %.3f ms\n", stats.grouping.to_paper_string().c_str(),
              stats.ratio(), stats.inspection_seconds() * 1e3);

  const tdt::Bytes restored = tdt::decompress(packed.data(), packed.size());
  const bool ok = restored.size() == values.size() * sizeof(float) &&
                  std::memcmp(restored.data(), values.data(), restored.size()) == 0;
  std::printf("bit-exact: %s\n", ok ? "yes" : "NO");

  // Random access: decode one block, or one component group of it, on its own.
  const tdt::Reader reader(packed.data(), packed.size());
  std::vector<std::uint8_t> block(reader.block_bytes());
  reader.read_block(reader.num_blocks() / 2, block.data());
  return ok ? 0 : 1;
}
