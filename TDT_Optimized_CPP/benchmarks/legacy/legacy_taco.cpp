// Adapter for tdt-taco/external_tools (compiled only when
// -DTDT_LEGACY_TACO_DIR=<path> is given). zstd_parallel.h is included verbatim
// from that directory; the driver loop below reproduces the
// "TDT_Fused_Block_Component" section of decompose-new1.cpp.
#include "legacy.hpp"

#ifdef TDT_HAVE_LEGACY_TACO
#include <algorithm>
#include <chrono>
#include <cstring>
#include <omp.h>

#include "decompose.h"      // from TDT_LEGACY_TACO_DIR (declares globalByteArray)
#include "zstd_parallel.h"  // from TDT_LEGACY_TACO_DIR

// decompose.h declares this global and decompose-new1.cpp defines it; the
// functions used here do not read it.
std::vector<uint8_t> globalByteArray;

namespace legacy {

Result taco_zstd(const std::uint8_t* data, std::size_t bytes, int width, std::size_t block_bytes,
                 const std::vector<std::vector<int>>& grouping, int threads) {
  Result r;
  r.available = true;
  const std::size_t totalSize = bytes - bytes % static_cast<std::size_t>(width);
  // The legacy code takes 1-based byte indices.
  std::vector<std::vector<std::size_t>> componentConfig;
  for (const auto& g : grouping) {
    componentConfig.emplace_back();
    for (int c : g) componentConfig.back().push_back(static_cast<std::size_t>(c) + 1);
  }
  const std::size_t bs = block_bytes;
  const std::size_t numBlocks = (totalSize + bs - 1) / bs;
  struct FusedBlockView {
    const std::uint8_t* data;
    std::size_t size;
  };
  std::vector<FusedBlockView> fullBlocks;
  fullBlocks.reserve(numBlocks);
  for (std::size_t i = 0; i < numBlocks; ++i) {
    const std::size_t start = i * bs;
    const std::size_t end = std::min(start + bs, totalSize);
    fullBlocks.push_back({data + start, end - start});
  }
  std::size_t totalCompressedSize = 0;
  std::vector<std::size_t> blockCompressedSizes(numBlocks, 0);
  std::vector<std::vector<std::vector<std::uint8_t>>> allCompressedBlocks(numBlocks);
  ProfilingInfo pi_fused;
  const int numThreads = threads;
  omp_set_num_threads(numThreads);

  const auto compStartOverall = std::chrono::high_resolution_clock::now();
#pragma omp parallel for schedule(static)
  for (int i = 0; i < static_cast<int>(numBlocks); ++i) {
    std::vector<std::vector<std::uint8_t>> compComponents;
    const std::size_t cSize = zstdFusedDecomposedParallel(fullBlocks[i].data, fullBlocks[i].size, pi_fused,
                                                          compComponents, componentConfig, numThreads);
    blockCompressedSizes[i] = cSize;
    allCompressedBlocks[i] = std::move(compComponents);
  }
  for (std::size_t i = 0; i < numBlocks; ++i) totalCompressedSize += blockCompressedSizes[i];
  const auto compEndOverall = std::chrono::high_resolution_clock::now();
  r.compress_seconds = std::chrono::duration<double>(compEndOverall - compStartOverall).count();

  std::vector<std::uint8_t> finalReconstructed(totalSize, 0);
  std::vector<std::size_t> originalBlockSizes(numBlocks);
  for (std::size_t i = 0; i < numBlocks; ++i) originalBlockSizes[i] = fullBlocks[i].size;
  const double decompStartOverall = omp_get_wtime();
  zstdFusedBlockComponentDecompression(allCompressedBlocks, componentConfig, originalBlockSizes, bs, numThreads,
                                       finalReconstructed.data());
  r.decompress_seconds = omp_get_wtime() - decompStartOverall;

  r.ok = std::memcmp(finalReconstructed.data(), data, totalSize) == 0;
  // Same metadata accounting as decompose-new1.cpp: (|C| + 1) offsets of
  // kClusterOffsetBytes (= sizeof(uint32_t)) per block.
  std::size_t meta = 0;
  for (const auto& block : allCompressedBlocks)
    if (!block.empty()) meta += (block.size() + 1) * sizeof(std::uint32_t);
  r.compressed_bytes = totalCompressedSize + meta;
  r.processed_bytes = totalSize;
  r.note = "same-value packing; zstd level 3 fixed; per-block std::vector allocation";
  return r;
}

}  // namespace legacy
#else
namespace legacy {
Result taco_zstd(const std::uint8_t*, std::size_t, int, std::size_t, const std::vector<std::vector<int>>&, int) {
  return {};
}
}  // namespace legacy
#endif

namespace legacy {
bool taco_available() {
#ifdef TDT_HAVE_LEGACY_TACO
  return true;
#else
  return false;
#endif
}
}  // namespace legacy
