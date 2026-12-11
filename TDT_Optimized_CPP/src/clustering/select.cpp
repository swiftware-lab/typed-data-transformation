// Grouping selection (Algorithm 1 lines 2-9, paper Section 3.3.2).
#include <cmath>
#include <limits>
#include <string>

#include "tdt/clustering.hpp"
#include "util/internal.hpp"

namespace tdt {

Metric parse_metric(const std::string& s) {
  if (s == "ch" || s == "calinski-harabasz" || s == "calinski_harabasz") return Metric::CalinskiHarabasz;
  if (s == "db" || s == "dbi" || s == "davies-bouldin" || s == "davies_bouldin") return Metric::DaviesBouldin;
  if (s == "silhouette" || s == "sil") return Metric::Silhouette;
  if (s == "gap") return Metric::Gap;
  throw Error("unknown metric '" + s + "' (expected ch, db, silhouette or gap)");
}

const char* to_string(Metric m) noexcept {
  switch (m) {
    case Metric::CalinskiHarabasz: return "calinski_harabasz";
    case Metric::DaviesBouldin: return "davies_bouldin";
    case Metric::Silhouette: return "silhouette";
    case Metric::Gap: return "gap";
  }
  return "?";
}

SingletonCriterion parse_singleton_criterion(const std::string& s) {
  if (s == "none" || s == "off" || s == "disabled") return SingletonCriterion::Disabled;
  if (s == "absolute") return SingletonCriterion::Absolute;
  if (s == "rms-ratio") return SingletonCriterion::RmsRatio;
  if (s == "max-ratio") return SingletonCriterion::MaxRatio;
  throw Error("unknown singleton criterion '" + s + "' (none, absolute, rms-ratio, max-ratio)");
}

const char* to_string(SingletonCriterion c) noexcept {
  switch (c) {
    case SingletonCriterion::Disabled: return "none";
    case SingletonCriterion::Absolute: return "absolute";
    case SingletonCriterion::RmsRatio: return "rms-ratio";
    case SingletonCriterion::MaxRatio: return "max-ratio";
  }
  return "?";
}

Selection select_grouping(const FeatureMatrix& fm, const SelectionConfig& cfg) {
  const int n = fm.n;
  if (n != 2 && n != 4 && n != 8) throw Error("select_grouping: unsupported number of components");
  Selection sel;
  sel.scores.fill(std::numeric_limits<double>::quiet_NaN());

  const double t0 = detail::now_seconds();
  sel.distances = pairwise_distances(fm);
  sel.linkage = complete_linkage(sel.distances);
  const double t1 = detail::now_seconds();
  sel.linkage_seconds = t1 - t0;

  double max_d = 0.0, sum_sq = 0.0;
  for (int i = 0; i < n; ++i)
    for (int j = i + 1; j < n; ++j) {
      const double d = sel.distances.d[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)];
      max_d = d > max_d ? d : max_d;
      sum_sq += d * d;
    }
  const double d_rms = std::sqrt(sum_sq / (n * (n - 1) / 2));
  const double h1 = sel.linkage.merges[0].height;
  if (cfg.singleton != SingletonCriterion::Disabled && std::isnan(cfg.singleton_threshold))
    throw Error("select_grouping: a singleton criterion needs an explicit singleton_threshold");
  bool stop_before_first_merge = false;
  switch (cfg.singleton) {
    case SingletonCriterion::Disabled: break;
    case SingletonCriterion::Absolute:
      sel.singleton_statistic = h1;
      stop_before_first_merge = h1 > cfg.singleton_threshold;
      break;
    case SingletonCriterion::RmsRatio:
      sel.singleton_statistic = d_rms > 0.0 ? h1 / d_rms : 0.0;
      stop_before_first_merge = sel.singleton_statistic >= cfg.singleton_threshold;
      break;
    case SingletonCriterion::MaxRatio:
      sel.singleton_statistic = max_d > 0.0 ? h1 / max_d : 0.0;
      stop_before_first_merge = sel.singleton_statistic >= cfg.singleton_threshold;
      break;
  }

  auto finish = [&](const Grouping& g, int k, double score, SelectionRule rule) {
    sel.grouping = g;
    sel.k = k;
    sel.score = score;
    sel.rule = rule;
    sel.metric_seconds = detail::now_seconds() - t1;
    return sel;
  };

  // Two components (float16): no cut with 2 <= k < n exists, so no validation
  // metric can be evaluated. Each byte forms its own cluster (paper Section
  // 5.2 item 2 and Section 5.4 item 13; the earlier implementation used the
  // same fixed grouping [[0],[1]]). This holds for every configuration.
  if (n == 2)
    return finish(Grouping::singletons(n), n, std::numeric_limits<double>::quiet_NaN(),
                  SelectionRule::TooFewComponents);

  // All components have the same feature vector (e.g. constant input): there
  // is nothing to separate, keep the element layout as a single group.
  if (max_d <= 1e-12)
    return finish(Grouping::single(n), 1, std::numeric_limits<double>::quiet_NaN(),
                  SelectionRule::Degenerate);

  // k = n: optional distance-based stopping rule (off unless configured).
  if (stop_before_first_merge)
    return finish(Grouping::singletons(n), n, sel.singleton_statistic, SelectionRule::Singleton);

  const bool minimise = cfg.metric == Metric::DaviesBouldin;
  int best_k = 0;
  double best = minimise ? std::numeric_limits<double>::infinity()
                         : -std::numeric_limits<double>::infinity();
  Labels best_labels{};
  for (int k = 2; k < n; ++k) {
    const Labels labels = cut_linkage(sel.linkage, k);
    double s = 0.0;
    switch (cfg.metric) {
      case Metric::CalinskiHarabasz:
        s = calinski_harabasz_score(fm, labels, k, cfg.ch_zero_dispersion == ChZeroDispersion::Infinite);
        break;
      case Metric::DaviesBouldin: s = davies_bouldin_score(fm, labels, k); break;
      case Metric::Silhouette: s = silhouette_score(sel.distances, labels, k); break;
      case Metric::Gap: s = gap_statistic(fm, labels, k, cfg.gap_refs, cfg.gap_seed); break;
    }
    sel.scores[static_cast<std::size_t>(k)] = s;
    if (std::isnan(s)) continue;
    // Strict comparison while k ascends: ties resolve to the smaller k.
    if (minimise ? s < best : s > best) {
      best = s;
      best_k = k;
      best_labels = labels;
    }
  }
  if (best_k == 0)
    return finish(Grouping::single(n), 1, std::numeric_limits<double>::quiet_NaN(),
                  SelectionRule::Degenerate);
  return finish(Grouping::from_labels(best_labels.data(), n), best_k, best, SelectionRule::Metric);
}

}  // namespace tdt
