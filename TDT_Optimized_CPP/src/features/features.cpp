// Feature extraction (paper Section 3.2, Algorithm 1 line 1).
//
// One traversal of the sampled blocks produces, per byte component,
//   * a 256-bin histogram per block  -> block entropy -> mean/std/max/min
//   * the sum of those histograms    -> global byte-frequency distribution
// so the sampled data is read exactly once.
#include "tdt/features.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

#include "util/internal.hpp"

namespace tdt {

namespace {

// Byte histograms of all W components of a block in one pass.
//
// Two counter sets are updated alternately (even/odd values). Floating-point
// data routinely has near-constant sign/exponent bytes; with a single table a
// run of equal bytes turns every increment into a store-to-load forwarding
// chain. Alternating tables halves that dependency and is merged afterwards.
template <int W>
void histogram_block(const std::uint8_t* p, std::size_t n, std::uint32_t (*h)[256]) noexcept {
  std::size_t i = 0;
  for (; i + 2 <= n; i += 2, p += 2 * W) {
    for (int c = 0; c < W; ++c) {
      ++h[c][p[c]];
      ++h[W + c][p[W + c]];
    }
  }
  if (i < n)
    for (int c = 0; c < W; ++c) ++h[c][p[c]];
}

void histogram_dispatch(const std::uint8_t* p, std::size_t n, int width,
                        std::uint32_t (*h)[256]) noexcept {
  switch (width) {
    case 2: histogram_block<2>(p, n, h); break;
    case 4: histogram_block<4>(p, n, h); break;
    default: histogram_block<8>(p, n, h); break;
  }
}

}  // namespace

double entropy_from_histogram(const std::uint32_t* hist, std::uint64_t total) noexcept {
  if (total == 0) return 0.0;
  // H = -sum p log2 p, evaluated bin by bin in ascending byte order exactly
  // like the reference (p = count / total), so results agree to rounding.
  const double inv = 1.0 / static_cast<double>(total);
  double h = 0.0;
  for (int v = 0; v < 256; ++v) {
    if (hist[v] == 0) continue;
    const double p = static_cast<double>(hist[v]) * inv;
    h -= p * std::log2(p);
  }
  return h;
}

std::vector<std::uint64_t> select_sample_blocks(std::uint64_t num_values,
                                                std::uint64_t block_values, double fraction) {
  std::vector<std::uint64_t> out;
  if (num_values == 0 || block_values == 0) return out;
  const std::uint64_t full = num_values / block_values;
  const std::uint64_t total = full + (num_values % block_values ? 1 : 0);
  if (fraction >= 1.0) {  // exhaustive inspection: every block, partial tail included
    out.resize(total);
    for (std::uint64_t i = 0; i < total; ++i) out[i] = i;
    return out;
  }
  if (full == 0) {  // input smaller than one block
    out.push_back(0);
    return out;
  }
  const double want = std::max(0.0, fraction) * static_cast<double>(full);
  std::uint64_t m = static_cast<std::uint64_t>(want);
  m = std::clamp<std::uint64_t>(m, 1, full);
  out.reserve(m);
  if (m == 1) {
    out.push_back((full - 1) / 2);
    return out;
  }
  for (std::uint64_t i = 0; i < m; ++i) {
    const unsigned __int128 num = static_cast<unsigned __int128>(i) * (full - 1);
    out.push_back(static_cast<std::uint64_t>(num / (m - 1)));
  }
  return out;
}

void standardize_features(FeatureMatrix& fm) {
  const int n = fm.n;
  const double eps = std::numeric_limits<double>::epsilon();
  fm.informative_dims = 0;
  for (int d = 0; d < fm.dim; ++d) {
    double mean = 0.0;
    for (int i = 0; i < n; ++i) mean += fm.raw[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)];
    mean /= n;
    double var = 0.0;
    for (int i = 0; i < n; ++i) {
      const double t = fm.raw[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)] - mean;
      var += t * t;
    }
    var /= n;
    // scikit-learn's near-constant test (sklearn.preprocessing._data
    // ._is_constant_feature): such columns get scale 1 instead of ~0.
    const double bound = n * eps * var + (n * mean * eps) * (n * mean * eps);
    const bool constant = var <= bound;
    const double scale = constant ? 1.0 : std::sqrt(var);
    if (!constant) ++fm.informative_dims;
    for (int i = 0; i < n; ++i) {
      const auto ii = static_cast<std::size_t>(i);
      const auto dd = static_cast<std::size_t>(d);
      fm.x[ii][dd] = (fm.raw[ii][dd] - mean) / scale;
    }
  }
}

FeatureSet parse_feature_set(const std::string& s) {
  if (s == "paper" || s == "paper260" || s == "260") return FeatureSet::Paper260;
  if (s == "legacy5" || s == "all" || s == "all-features") return FeatureSet::Legacy5;
  if (s == "frequency" || s == "legacy-frequency") return FeatureSet::LegacyFrequency;
  if (s == "entropy") return FeatureSet::LegacyEntropy;
  if (s == "entropy-mean") return FeatureSet::LegacyEntropyMean;
  if (s == "entropy-std") return FeatureSet::LegacyEntropyStd;
  if (s == "entropy-max") return FeatureSet::LegacyEntropyMax;
  if (s == "entropy-min") return FeatureSet::LegacyEntropyMin;
  throw Error("unknown feature set '" + s +
              "' (paper, legacy5, frequency, entropy, entropy-mean, entropy-std, entropy-max, entropy-min)");
}

const char* to_string(FeatureSet f) noexcept {
  switch (f) {
    case FeatureSet::Paper260: return "paper";
    case FeatureSet::Legacy5: return "legacy5";
    case FeatureSet::LegacyFrequency: return "frequency";
    case FeatureSet::LegacyEntropy: return "entropy";
    case FeatureSet::LegacyEntropyMean: return "entropy-mean";
    case FeatureSet::LegacyEntropyStd: return "entropy-std";
    case FeatureSet::LegacyEntropyMax: return "entropy-max";
    case FeatureSet::LegacyEntropyMin: return "entropy-min";
  }
  return "?";
}

int feature_dim(FeatureSet f) noexcept {
  return f == FeatureSet::Paper260 ? kFeatureDim : f == FeatureSet::Legacy5 ? 5 : 1;
}

Sampling parse_sampling(const std::string& s) {
  if (s == "blocks") return Sampling::Blocks;
  if (s == "row-chunks" || s == "rows") return Sampling::RowChunks;
  throw Error("unknown sampling '" + s + "' (blocks, row-chunks)");
}

const char* to_string(Sampling s) noexcept { return s == Sampling::Blocks ? "blocks" : "row-chunks"; }

namespace {

/// A contiguous run of values of the input.
struct Piece {
  std::uint64_t first;
  std::size_t count;
};

/// The inspected data as a list of entropy windows; window w consists of
/// pieces [begin[w], begin[w + 1]). Paper sampling yields one piece per window
/// (a sampled block); legacy row-chunk sampling yields windows that may span
/// chunk boundaries, exactly like windowing the concatenated sample.
struct Windows {
  std::vector<Piece> pieces;
  std::vector<std::size_t> begin;
};

Windows plan_windows(std::uint64_t n, const FeatureConfig& cfg) {
  Windows w;
  const std::uint64_t bv = cfg.block_values;
  if (cfg.sampling == Sampling::Blocks) {
    for (std::uint64_t b : select_sample_blocks(n, bv, cfg.sample_fraction)) {
      w.begin.push_back(w.pieces.size());
      w.pieces.push_back({b * bv, static_cast<std::size_t>(std::min<std::uint64_t>(bv, n - b * bv))});
    }
    w.begin.push_back(w.pieces.size());
    return w;
  }
  // Legacy row-chunk sampling (clustering_cpp/clustering_pick.cpp).
  std::vector<Piece> segments;
  const std::uint64_t k = cfg.sample_fraction >= 1.0
                              ? n
                              : std::min<std::uint64_t>(n, std::max<std::uint64_t>(1, static_cast<std::uint64_t>(static_cast<double>(n) * std::max(0.0, cfg.sample_fraction))));
  if (k == n) {
    segments.push_back({0, static_cast<std::size_t>(n)});
  } else {
    const std::uint64_t chunk = std::max<std::uint64_t>(1, cfg.chunk_values);
    const std::uint64_t chunks = (k + chunk - 1) / chunk;
    for (std::uint64_t c = 0; c < chunks; ++c) {
      const std::uint64_t len = std::min(chunk, k - c * chunk);
      const std::uint64_t start = chunks == 1 ? (n - len) / 2
                                              : static_cast<std::uint64_t>(static_cast<unsigned __int128>(c) * (n - len) / (chunks - 1));
      segments.push_back({start, static_cast<std::size_t>(len)});
    }
  }
  std::uint64_t in_window = 0;
  for (Piece seg : segments) {
    while (seg.count) {
      if (in_window == 0) w.begin.push_back(w.pieces.size());
      const std::size_t take = static_cast<std::size_t>(std::min<std::uint64_t>(seg.count, bv - in_window));
      w.pieces.push_back({seg.first, take});
      seg.first += take;
      seg.count -= take;
      in_window = (in_window + take) % bv;
    }
  }
  w.begin.push_back(w.pieces.size());
  return w;
}

}  // namespace

FeatureMatrix extract_features(const std::uint8_t* data, std::size_t num_values, int width,
                               const FeatureConfig& cfg) {
  if (width != 2 && width != 4 && width != 8) throw Error("extract_features: unsupported width");
  if (cfg.block_values == 0) throw Error("extract_features: block_values must be positive");
  if (cfg.block_values > std::numeric_limits<std::uint32_t>::max())
    throw Error("extract_features: block_values exceeds the 32-bit histogram counter range");
  if (!(cfg.sample_fraction > 0.0)) throw Error("extract_features: sample_fraction must be positive");

  FeatureMatrix fm;
  fm.n = width;
  fm.dim = feature_dim(cfg.feature_set);
  if (num_values == 0 || data == nullptr) {
    fm.x = fm.raw;
    return fm;
  }

  const double t0 = detail::now_seconds();
  const std::uint64_t bv = cfg.block_values;
  const Windows win = plan_windows(num_values, cfg);
  const std::size_t m = win.begin.size() - 1;
  fm.total_blocks = num_values / bv + (num_values % bv ? 1 : 0);
  fm.sampled_blocks = m;

  // entropies[s * width + c]: entropy of component c in window s. Kept in
  // window order so the statistics do not depend on the thread count.
  std::vector<double> entropies(m * static_cast<std::size_t>(width));
  std::uint64_t global[kMaxWidth][256] = {};
  std::uint64_t sampled_values = 0;

  const int threads = static_cast<int>(
      std::min<std::size_t>(static_cast<std::size_t>(detail::resolve_threads(cfg.threads)), m));
  (void)threads;
#ifdef _OPENMP
#pragma omp parallel num_threads(threads) if (threads > 1)
#endif
  {
    std::uint32_t h[2 * kMaxWidth][256];
    std::uint64_t local[kMaxWidth][256] = {};
    std::uint64_t local_values = 0;
#ifdef _OPENMP
#pragma omp for schedule(static) nowait
#endif
    for (std::int64_t s = 0; s < static_cast<std::int64_t>(m); ++s) {
      std::memset(h, 0, sizeof(std::uint32_t) * 256 * 2 * static_cast<std::size_t>(width));
      std::uint64_t count = 0;
      for (std::size_t p = win.begin[static_cast<std::size_t>(s)]; p < win.begin[static_cast<std::size_t>(s) + 1]; ++p) {
        histogram_dispatch(data + win.pieces[p].first * static_cast<std::uint64_t>(width), win.pieces[p].count, width, h);
        count += win.pieces[p].count;
      }
      for (int c = 0; c < width; ++c) {
        std::uint32_t* a = h[c];
        const std::uint32_t* b = h[width + c];
        for (int v = 0; v < 256; ++v) {
          a[v] += b[v];
          local[c][v] += a[v];
        }
        entropies[static_cast<std::size_t>(s) * static_cast<std::size_t>(width) +
                  static_cast<std::size_t>(c)] = entropy_from_histogram(a, count);
      }
      local_values += count;
    }
#ifdef _OPENMP
#pragma omp critical(tdt_feature_merge)
#endif
    {
      for (int c = 0; c < width; ++c)
        for (int v = 0; v < 256; ++v) global[c][v] += local[c][v];  // integer sums: order-free
      sampled_values += local_values;
    }
  }
  fm.sampled_values = sampled_values;
  const double t1 = detail::now_seconds();

  const double inv = 1.0 / static_cast<double>(sampled_values);
  for (int c = 0; c < width; ++c) {
    auto& row = fm.raw[static_cast<std::size_t>(c)];
    double sum = 0.0, mx = -std::numeric_limits<double>::infinity(),
           mn = std::numeric_limits<double>::infinity();
    for (std::size_t s = 0; s < m; ++s) {
      const double e = entropies[s * static_cast<std::size_t>(width) + static_cast<std::size_t>(c)];
      sum += e;
      mx = std::max(mx, e);
      mn = std::min(mn, e);
    }
    const double mean = sum / static_cast<double>(m);
    double sq = 0.0;
    for (std::size_t s = 0; s < m; ++s) {
      const double t = entropies[s * static_cast<std::size_t>(width) + static_cast<std::size_t>(c)] - mean;
      sq += t * t;
    }
    const double sd = std::sqrt(sq / static_cast<double>(m));  // population std, as numpy.std
    // numpy.std of the 256 normalised byte frequencies (legacy "Frequency").
    auto frequency_std = [&]() {
      double fmean = 0.0;
      for (int v = 0; v < 256; ++v) fmean += static_cast<double>(global[c][v]) * inv;
      fmean /= 256.0;
      double fsq = 0.0;
      for (int v = 0; v < 256; ++v) {
        const double t = static_cast<double>(global[c][v]) * inv - fmean;
        fsq += t * t;
      }
      return std::sqrt(fsq / 256.0);
    };
    switch (cfg.feature_set) {
      case FeatureSet::Paper260:
        row[0] = mean, row[1] = sd, row[2] = mx, row[3] = mn;
        for (int v = 0; v < 256; ++v)
          row[static_cast<std::size_t>(4 + v)] = static_cast<double>(global[c][v]) * inv;
        break;
      case FeatureSet::Legacy5:
        row[0] = mean, row[1] = sd, row[2] = mx, row[3] = mn;
        row[4] = frequency_std();
        break;
      case FeatureSet::LegacyFrequency: row[0] = frequency_std(); break;
      case FeatureSet::LegacyEntropy: {
        double h = 0.0;
        for (int v = 0; v < 256; ++v) {
          if (!global[c][v]) continue;
          const double p = static_cast<double>(global[c][v]) * inv;
          h -= p * std::log2(p);
        }
        row[0] = h;
        break;
      }
      case FeatureSet::LegacyEntropyMean: row[0] = mean; break;
      case FeatureSet::LegacyEntropyStd: row[0] = sd; break;
      case FeatureSet::LegacyEntropyMax: row[0] = mx; break;
      case FeatureSet::LegacyEntropyMin: row[0] = mn; break;
    }
  }

  if (cfg.standardize) {
    standardize_features(fm);
  } else {
    fm.x = fm.raw;
    fm.informative_dims = 0;
    for (int d = 0; d < fm.dim; ++d) {
      bool varies = false;
      for (int i = 1; i < fm.n; ++i)
        varies |= fm.raw[static_cast<std::size_t>(i)][static_cast<std::size_t>(d)] !=
                  fm.raw[0][static_cast<std::size_t>(d)];
      fm.informative_dims += varies ? 1 : 0;
    }
  }
  const double t2 = detail::now_seconds();
  fm.sample_seconds = t1 - t0;
  fm.feature_seconds = t2 - t1;
  return fm;
}

}  // namespace tdt
