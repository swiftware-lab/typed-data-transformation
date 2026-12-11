// Step I of Algorithm 1 (paper Section 3.2): feature extraction.
#ifndef TDT_FEATURES_HPP
#define TDT_FEATURES_HPP

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "tdt/types.hpp"

namespace tdt {

/// Dimension of the paper feature vector (Equation 1):
/// [mean H, std H, max H, min H, f(0), ..., f(255)].
inline constexpr int kFeatureDim = 260;

/// Which features describe a byte component. All sets are computed from the
/// same single traversal of the sampled data (per-window byte histograms).
enum class FeatureSet : std::uint8_t {
  /// PAPER (Equation 1): mean/std/max/min of the window entropies followed by
  /// the normalised 256-bin byte-frequency distribution. 260 dimensions.
  Paper260 = 0,
  /// LEGACY ("All_Features" of modeling/clustering-p.py; float64 path of
  /// clustering_cpp): the 4 entropy statistics + std of the 256 byte frequencies.
  Legacy5 = 1,
  /// LEGACY ("Frequency"; float32 path of clustering_cpp): std of the byte frequencies. 1-d.
  LegacyFrequency = 2,
  /// LEGACY ("Entropy"): entropy of the whole sampled component. 1-d.
  LegacyEntropy = 3,
  /// LEGACY single-statistic scenarios of clustering-p.py. 1-d each.
  LegacyEntropyMean = 4,
  LegacyEntropyStd = 5,
  LegacyEntropyMax = 6,
  LegacyEntropyMin = 7,
};
FeatureSet parse_feature_set(const std::string& s);
const char* to_string(FeatureSet f) noexcept;
int feature_dim(FeatureSet f) noexcept;

/// How the inspected values are chosen.
enum class Sampling : std::uint8_t {
  /// PAPER: whole blocks at regular intervals; one entropy value per sampled block.
  Blocks = 0,
  /// LEGACY (clustering_cpp interval_sample_byte_groups): `sample_fraction` of
  /// the VALUES, taken as evenly spaced chunks of `chunk_values`; the chunks are
  /// concatenated and entropies are computed over consecutive windows of
  /// `block_values` of that concatenation.
  RowChunks = 1,
};
Sampling parse_sampling(const std::string& s);
const char* to_string(Sampling s) noexcept;

struct FeatureConfig {
  /// Values per entropy window. Paper: the compression block (BlockSize).
  /// 0 = "use the compression block size" when passed through tdt::Config;
  /// must be set explicitly when calling extract_features() directly.
  std::size_t block_values = 0;
  /// Fraction of the data inspected. Paper: 0.01. >= 1 inspects everything.
  double sample_fraction = 0.01;
  Sampling sampling = Sampling::Blocks;
  /// Chunk length for Sampling::RowChunks (legacy value: 16384).
  std::size_t chunk_values = 16384;
  FeatureSet feature_set = FeatureSet::Paper260;
  /// Z-score every feature column across the n components (paper Section 3.2.2).
  bool standardize = true;
  /// 0 = use all available threads. The result never depends on this value.
  int threads = 0;
};

/// Row-major n x dim matrices with inline storage (n <= 8, dim <= 260).
struct FeatureMatrix {
  int n = 0;    ///< number of components (rows)
  int dim = 0;  ///< number of features (columns)
  std::array<std::array<double, kFeatureDim>, kMaxWidth> raw{};
  /// Equal to `raw` when standardization is disabled.
  std::array<std::array<double, kFeatureDim>, kMaxWidth> x{};
  /// Number of feature columns that are not constant across components.
  int informative_dims = 0;

  std::uint64_t total_blocks = 0;
  std::uint64_t sampled_blocks = 0;  ///< number of entropy windows evaluated
  std::uint64_t sampled_values = 0;
  double sample_seconds = 0;   ///< time spent building histograms (data traversal)
  double feature_seconds = 0;  ///< entropy statistics, normalization, standardization
};

/// Interval-based uniform block sampling. Returns ascending block indices.
///
/// m = max(1, floor(fraction * B)) blocks are taken out of the B candidate
/// blocks at positions floor(i * (B - 1) / (m - 1)), i.e. evenly spaced from
/// the first to the last candidate; a single sample takes the middle block.
/// Candidates are the full blocks; the incomplete final block is used only
/// when the input has no full block.
std::vector<std::uint64_t> select_sample_blocks(std::uint64_t num_values,
                                                std::uint64_t block_values,
                                                double fraction);

/// Extracts one feature vector per byte component in a single traversal of the
/// sampled blocks. `data` holds `num_values` elements of `width` bytes each.
FeatureMatrix extract_features(const std::uint8_t* data, std::size_t num_values, int width,
                               const FeatureConfig& config);

/// Column-wise z-scoring with population standard deviation; constant columns
/// are mapped to zero. Matches sklearn.preprocessing.StandardScaler.
void standardize_features(FeatureMatrix& fm);

/// Shannon entropy in bits of a 256-bin histogram holding `total` samples.
double entropy_from_histogram(const std::uint32_t* hist, std::uint64_t total) noexcept;

}  // namespace tdt

#endif  // TDT_FEATURES_HPP
