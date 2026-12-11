// Step II of Algorithm 1 (paper Section 3.3): hierarchical clustering of the
// component feature vectors and selection of the component grouping.
//
// The number of points is the element width (2, 4 or 8), so everything here
// uses fixed-size inline storage and performs no heap allocation.
#ifndef TDT_CLUSTERING_HPP
#define TDT_CLUSTERING_HPP

#include <array>
#include <cstdint>
#include <limits>
#include <string>

#include "tdt/features.hpp"
#include "tdt/types.hpp"

namespace tdt {

/// Internal validation metric used to choose the hierarchy cut (Table 2).
enum class Metric : std::uint8_t {
  CalinskiHarabasz = 0,  ///< maximise; paper default
  DaviesBouldin = 1,     ///< minimise
  Silhouette = 2,        ///< maximise
  Gap = 3,               ///< maximise
};
Metric parse_metric(const std::string& s);
const char* to_string(Metric m) noexcept;

/// Symmetric Euclidean distance matrix between component feature vectors.
struct DistanceMatrix {
  int n = 0;
  std::array<std::array<double, kMaxWidth>, kMaxWidth> d{};
};

/// One agglomeration step, in SciPy `linkage` convention: ids < n are original
/// components, id n + i is the cluster created by merge i; a < b.
struct Merge {
  int a = 0;
  int b = 0;
  double height = 0;
  int size = 0;
};

struct Linkage {
  int n = 0;
  std::array<Merge, kMaxWidth - 1> merges{};  ///< n - 1 merges, heights non-decreasing
};

using Labels = std::array<std::uint8_t, kMaxWidth>;

DistanceMatrix pairwise_distances(const FeatureMatrix& fm);

/// Complete-linkage agglomerative clustering built once for all k.
/// Ties are broken deterministically: among equally close pairs the one whose
/// (smallest member, smallest member) pair is lexicographically first wins.
Linkage complete_linkage(const DistanceMatrix& dm);

/// Partition with exactly k clusters (1 <= k <= n): the state after n - k
/// merges. Labels are 0-based and numbered by smallest member.
Labels cut_linkage(const Linkage& l, int k);

double calinski_harabasz_score(const FeatureMatrix& fm, const Labels& labels, int k,
                               bool zero_dispersion_is_infinite = false);
double davies_bouldin_score(const FeatureMatrix& fm, const Labels& labels, int k);
double silhouette_score(const DistanceMatrix& dm, const Labels& labels, int k);
/// Gap statistic with `n_refs` uniform reference sets drawn from a fixed-seed
/// generator and clustered with the same complete-linkage procedure.
double gap_statistic(const FeatureMatrix& fm, const Labels& labels, int k, int n_refs = 10,
                     std::uint64_t seed = 42);

/// Statistic tested by the optional stopping rule that selects the
/// all-singleton grouping (k = n). h1 is the smallest pairwise distance, i.e.
/// the height of the first merge.
enum class SingletonCriterion : std::uint8_t {
  /// k = n is never selected. DEFAULT: the paper mentions "a distance-based
  /// stopping criterion [36]" for k = n but specifies neither statistic nor
  /// threshold, and no earlier implementation contains one, so no rule is
  /// applied unless the user chooses one explicitly.
  Disabled = 0,
  /// Stop when h1 > threshold (the literal form of a distance cut-off).
  Absolute = 1,
  /// Stop when h1 / d_rms >= threshold; d_rms = RMS pairwise distance; in [0, 1].
  RmsRatio = 2,
  /// Stop when h1 / d_max >= threshold; d_max = largest pairwise distance; in [0, 1].
  MaxRatio = 3,
};
SingletonCriterion parse_singleton_criterion(const std::string& s);
const char* to_string(SingletonCriterion c) noexcept;

/// Value of the Calinski-Harabasz index when the within-cluster dispersion is 0.
enum class ChZeroDispersion : std::uint8_t {
  Sklearn = 0,   ///< 1.0, as scikit-learn (the library used by the reference scripts)
  Infinite = 1,  ///< +infinity: EXPERIMENTAL, the mathematical limit
};

struct SelectionConfig {
  /// Paper: Calinski-Harabasz. Others: Table 2 alternatives / legacy configurations.
  Metric metric = Metric::CalinskiHarabasz;
  SingletonCriterion singleton = SingletonCriterion::Disabled;
  /// Required (no default) when `singleton` is not Disabled.
  double singleton_threshold = std::numeric_limits<double>::quiet_NaN();
  ChZeroDispersion ch_zero_dispersion = ChZeroDispersion::Sklearn;
  /// Gap statistic: number of uniform reference sets and generator seed
  /// (10 and 42 in the earlier implementations).
  int gap_refs = 10;
  std::uint64_t gap_seed = 42;
};

enum class SelectionRule : std::uint8_t {
  Metric = 0,         ///< best validation score among 2 <= k < n
  Singleton = 1,      ///< distance-based stopping rule selected k = n
  Degenerate = 2,     ///< all feature vectors identical: one group
  TooFewComponents = 3,  ///< n = 2 (float16): no candidate with 2 <= k < n
};

struct Selection {
  Grouping grouping;
  int k = 0;
  double score = 0;
  SelectionRule rule = SelectionRule::Metric;
  DistanceMatrix distances;
  Linkage linkage;
  /// scores[k] for 2 <= k < n; NaN elsewhere.
  std::array<double, kMaxWidth + 1> scores{};
  double singleton_statistic = 0;  ///< value tested by the singleton rule (0 if disabled)
  double linkage_seconds = 0;   ///< pairwise distances + linkage construction
  double metric_seconds = 0;    ///< candidate evaluation and selection
};

/// Runs lines 2-9 of Algorithm 1 on an extracted feature matrix.
Selection select_grouping(const FeatureMatrix& fm, const SelectionConfig& config = {});

}  // namespace tdt

#endif  // TDT_CLUSTERING_HPP
