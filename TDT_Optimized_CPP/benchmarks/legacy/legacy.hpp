// Adapters that run the ORIGINAL implementations unchanged, straight from the
// original source trees (never copied into this repository), so that the new
// library can be compared against them on identical inputs.
#ifndef TDT_BENCH_LEGACY_HPP
#define TDT_BENCH_LEGACY_HPP

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace legacy {

struct Result {
  bool available = false;
  bool ok = false;
  std::size_t processed_bytes = 0;   ///< bytes actually compressed by the legacy code
  std::size_t compressed_bytes = 0;  ///< as reported by the legacy code
  double compress_seconds = 0;
  double decompress_seconds = 0;
  std::string note;
};

/// typed-data-transformation/new_tdt: run_tdt_blocked() (Zstandard).
/// Processes complete blocks only; reconstructs and verifies inside its own
/// decompression timer (that verification is part of the original code).
Result newtdt_zstd(const std::uint8_t* data, std::size_t values, int width, std::size_t block_values,
                   const std::vector<std::vector<int>>& grouping, int level, int threads);

/// tdt-taco/external_tools: zstdFusedDecomposedParallel() per block +
/// zstdFusedBlockComponentDecompression(), driven exactly like the
/// "TDT_Fused_Block_Component" section of decompose-new1.cpp (Zstandard level 3).
Result taco_zstd(const std::uint8_t* data, std::size_t bytes, int width, std::size_t block_bytes,
                 const std::vector<std::vector<int>>& grouping, int threads);

/// Whether the corresponding original sources were configured into this build.
bool newtdt_available();
bool taco_available();
bool clustering_available();

struct ClusterResult {
  bool available = false;
  std::string grouping;
  std::string metric;
  double total_seconds = 0, sample_seconds = 0, feature_seconds = 0, linkage_seconds = 0, metric_seconds = 0;
};
/// typed-data-transformation/clustering_cpp: pick_clustering().
ClusterResult pick_clustering(const std::uint8_t* data, std::size_t bytes, int width, int threads);

}  // namespace legacy

#endif  // TDT_BENCH_LEGACY_HPP
