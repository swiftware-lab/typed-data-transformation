// Internal cluster-validation metrics (paper Sections 3.3.2 and 4.5, Table 2).
// Definitions follow scikit-learn so that scores can be compared one to one
// with the Python reference; see scripts/validate_against_python.py.
#include <algorithm>
#include <cmath>
#include <limits>

#include "tdt/clustering.hpp"

namespace tdt {

namespace {

using Row = std::array<double, kFeatureDim>;

struct Centroids {
  std::array<Row, kMaxWidth> c{};
  int count[kMaxWidth] = {};
};

Centroids centroids_of(const std::array<Row, kMaxWidth>& x, int n, int dim, const Labels& labels,
                       int k) {
  Centroids out;
  for (int i = 0; i < n; ++i) {
    const int l = labels[static_cast<std::size_t>(i)];
    ++out.count[l];
    for (int d = 0; d < dim; ++d)
      out.c[static_cast<std::size_t>(l)][static_cast<std::size_t>(d)] +=
          x[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)];
  }
  for (int l = 0; l < k; ++l)
    for (int d = 0; d < dim; ++d)
      out.c[static_cast<std::size_t>(l)][static_cast<std::size_t>(d)] /= out.count[l];
  return out;
}

double sqdist(const Row& a, const Row& b, int dim) {
  double s = 0.0;
  for (int d = 0; d < dim; ++d) {
    const double t = a[static_cast<std::size_t>(d)] - b[static_cast<std::size_t>(d)];
    s += t * t;
  }
  return s;
}

// Reference definition (modeling/clustering-p.py, compute_gap_statistic):
// sum over clusters of the mean member-to-centroid distance.
double dispersion(const std::array<Row, kMaxWidth>& x, int n, int dim, const Labels& labels, int k) {
  const Centroids ce = centroids_of(x, n, dim, labels, k);
  double per[kMaxWidth] = {};
  for (int i = 0; i < n; ++i) {
    const int l = labels[static_cast<std::size_t>(i)];
    per[l] += std::sqrt(sqdist(x[static_cast<std::size_t>(i)], ce.c[static_cast<std::size_t>(l)], dim));
  }
  double total = 0.0;
  for (int l = 0; l < k; ++l)
    if (ce.count[l]) total += per[l] / ce.count[l];
  return total;
}

// SplitMix64: tiny, fast and bit-identical on every platform, unlike
// std::uniform_real_distribution whose output is implementation-defined.
struct SplitMix64 {
  std::uint64_t s;
  std::uint64_t next() noexcept {
    std::uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
  }
  double uniform() noexcept { return static_cast<double>(next() >> 11) * 0x1.0p-53; }
};

}  // namespace

double calinski_harabasz_score(const FeatureMatrix& fm, const Labels& labels, int k,
                               bool zero_dispersion_is_infinite) {
  const int n = fm.n, dim = fm.dim;
  if (k < 2 || k >= n) return std::numeric_limits<double>::quiet_NaN();
  Row mean{};
  for (int i = 0; i < n; ++i)
    for (int d = 0; d < dim; ++d)
      mean[static_cast<std::size_t>(d)] += fm.x[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)];
  for (int d = 0; d < dim; ++d) mean[static_cast<std::size_t>(d)] /= n;
  const Centroids ce = centroids_of(fm.x, n, dim, labels, k);
  double extra = 0.0, intra = 0.0;
  for (int l = 0; l < k; ++l) extra += ce.count[l] * sqdist(ce.c[static_cast<std::size_t>(l)], mean, dim);
  for (int i = 0; i < n; ++i)
    intra += sqdist(fm.x[static_cast<std::size_t>(i)],
                    ce.c[static_cast<std::size_t>(labels[static_cast<std::size_t>(i)])], dim);
  if (intra == 0.0)
    return zero_dispersion_is_infinite ? std::numeric_limits<double>::infinity() : 1.0;
  return extra * (n - k) / (intra * (k - 1.0));
}

double davies_bouldin_score(const FeatureMatrix& fm, const Labels& labels, int k) {
  const int n = fm.n, dim = fm.dim;
  if (k < 2 || k >= n) return std::numeric_limits<double>::quiet_NaN();
  const Centroids ce = centroids_of(fm.x, n, dim, labels, k);
  double intra[kMaxWidth] = {};
  for (int i = 0; i < n; ++i) {
    const int l = labels[static_cast<std::size_t>(i)];
    intra[l] += std::sqrt(sqdist(fm.x[static_cast<std::size_t>(i)], ce.c[static_cast<std::size_t>(l)], dim));
  }
  bool all_intra_zero = true;
  for (int l = 0; l < k; ++l) {
    intra[l] /= ce.count[l];
    all_intra_zero &= std::abs(intra[l]) <= 1e-8;
  }
  double cdist[kMaxWidth][kMaxWidth] = {};
  bool all_cd_zero = true;
  for (int a = 0; a < k; ++a)
    for (int b = a + 1; b < k; ++b) {
      cdist[a][b] = cdist[b][a] =
          std::sqrt(sqdist(ce.c[static_cast<std::size_t>(a)], ce.c[static_cast<std::size_t>(b)], dim));
      all_cd_zero &= std::abs(cdist[a][b]) <= 1e-8;
    }
  if (all_intra_zero || all_cd_zero) return 0.0;  // scikit-learn convention
  double total = 0.0;
  for (int a = 0; a < k; ++a) {
    double worst = 0.0;
    for (int b = 0; b < k; ++b) {
      if (a == b || cdist[a][b] == 0.0) continue;  // zero distance treated as +inf
      worst = std::max(worst, (intra[a] + intra[b]) / cdist[a][b]);
    }
    total += worst;
  }
  return total / k;
}

double silhouette_score(const DistanceMatrix& dm, const Labels& labels, int k) {
  const int n = dm.n;
  if (k < 2 || k >= n) return std::numeric_limits<double>::quiet_NaN();
  int count[kMaxWidth] = {};
  for (int i = 0; i < n; ++i) ++count[labels[static_cast<std::size_t>(i)]];
  double total = 0.0;
  for (int i = 0; i < n; ++i) {
    const int li = labels[static_cast<std::size_t>(i)];
    if (count[li] == 1) continue;  // singleton clusters contribute 0
    double sum[kMaxWidth] = {};
    for (int j = 0; j < n; ++j)
      if (j != i) sum[labels[static_cast<std::size_t>(j)]] += dm.d[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)];
    const double a = sum[li] / (count[li] - 1);
    double b = std::numeric_limits<double>::infinity();
    for (int l = 0; l < k; ++l)
      if (l != li) b = std::min(b, sum[l] / count[l]);
    const double mx = std::max(a, b);
    if (mx > 0.0) total += (b - a) / mx;
  }
  return total / n;
}

double gap_statistic(const FeatureMatrix& fm, const Labels& labels, int k, int n_refs,
                     std::uint64_t seed) {
  const int n = fm.n, dim = fm.dim;
  if (k < 2 || k >= n || n_refs <= 0) return std::numeric_limits<double>::quiet_NaN();
  const double actual = dispersion(fm.x, n, dim, labels, k);
  Row lo, hi;
  lo.fill(std::numeric_limits<double>::infinity());
  hi.fill(-std::numeric_limits<double>::infinity());
  for (int i = 0; i < n; ++i)
    for (int d = 0; d < dim; ++d) {
      const double v = fm.x[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)];
      lo[static_cast<std::size_t>(d)] = std::min(lo[static_cast<std::size_t>(d)], v);
      hi[static_cast<std::size_t>(d)] = std::max(hi[static_cast<std::size_t>(d)], v);
    }
  SplitMix64 rng{seed};
  FeatureMatrix ref;
  ref.n = n;
  ref.dim = dim;
  double sum = 0.0;
  for (int r = 0; r < n_refs; ++r) {
    for (int i = 0; i < n; ++i)
      for (int d = 0; d < dim; ++d) {
        const auto dd = static_cast<std::size_t>(d);
        ref.x[static_cast<std::size_t>(i)][dd] = lo[dd] + (hi[dd] - lo[dd]) * rng.uniform();
      }
    const Labels ref_labels = cut_linkage(complete_linkage(pairwise_distances(ref)), k);
    sum += dispersion(ref.x, n, dim, ref_labels, k);
  }
  const double mean_ref = sum / n_refs;
  if (actual <= 0.0 || mean_ref <= 0.0) return -1.0;  // reference convention
  return std::log(mean_ref) - std::log(actual);
}

}  // namespace tdt
