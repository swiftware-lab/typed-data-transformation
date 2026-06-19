#include "clustering_pick.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <omp.h>
#include <string>
#include <vector>

#include "clustering_features.hpp"
#include "clustering_metrics.hpp"

namespace {

using Clock = std::chrono::high_resolution_clock;

std::string labels_to_clustering_json(const ClusterLabels& labels) {
  std::map<int, std::vector<int>> groups;

  for (size_t i = 0; i < labels.size(); ++i) {
    groups[labels[i]].push_back(static_cast<int>(i));
  }

  std::string result = "[";

  bool first_group = true;
  for (const auto& entry : groups) {
    if (!first_group) {
      result += ",";
    }
    first_group = false;

    result += "[";
    for (size_t i = 0; i < entry.second.size(); ++i) {
      if (i != 0) {
        result += ",";
      }
      result += std::to_string(entry.second[i]);
    }
    result += "]";
  }

  result += "]";
  return result;
}

std::vector<std::vector<int>>
labels_to_clusters(const ClusterLabels& labels) {
  std::map<int, std::vector<int>> groups;

  for (size_t i = 0; i < labels.size(); ++i) {
    groups[labels[i]].push_back(static_cast<int>(i));
  }

  std::vector<std::vector<int>> clusters;
  clusters.reserve(groups.size());

  for (const auto& entry : groups) {
    clusters.push_back(entry.second);
  }

  return clusters;
}

double euclidean_distance(
    const std::vector<double>& a,
    const std::vector<double>& b
) {
  if (a.size() != b.size()) {
    return std::numeric_limits<double>::infinity();
  }

  double sum = 0.0;
  for (size_t i = 0; i < a.size(); ++i) {
    const double d = a[i] - b[i];
    sum += d * d;
  }

  return std::sqrt(sum);
}

double complete_linkage_distance(
    const FeatureMatrix& features,
    const std::vector<int>& a,
    const std::vector<int>& b
) {
  double maximum = 0.0;

  for (const int i : a) {
    for (const int j : b) {
      maximum = std::max(
          maximum,
          euclidean_distance(
              features[static_cast<size_t>(i)],
              features[static_cast<size_t>(j)]
              )
      );
    }
  }

  return maximum;
}

ClusterLabels clusters_to_labels(
    const std::vector<std::vector<int>>& clusters,
    size_t point_count
) {
  ClusterLabels labels(point_count, 0);

  for (size_t cluster_index = 0;
       cluster_index < clusters.size();
       ++cluster_index) {
    for (const int point : clusters[cluster_index]) {
      labels[static_cast<size_t>(point)] =
          static_cast<int>(cluster_index + 1);
    }
  }

  return labels;
}

/*
 * Builds the complete-linkage hierarchy once.
 *
 * snapshots[k] contains the labels obtained when the hierarchy has k clusters.
 * Since FP32 has only 4 points and FP64 only 8, this implementation is both
 * simple and inexpensive. It avoids rebuilding the hierarchy for every k.
 */
std::vector<ClusterLabels> build_complete_linkage_snapshots(
    const FeatureMatrix& features
) {
  const size_t n = features.size();

  std::vector<ClusterLabels> snapshots(n + 1);
  std::vector<std::vector<int>> clusters;
  clusters.reserve(n);

  for (size_t i = 0; i < n; ++i) {
    clusters.push_back({static_cast<int>(i)});
  }

  snapshots[n] = clusters_to_labels(clusters, n);

  while (clusters.size() > 1) {
    size_t best_a = 0;
    size_t best_b = 1;
    double best_distance =
        std::numeric_limits<double>::infinity();

    for (size_t a = 0; a < clusters.size(); ++a) {
      for (size_t b = a + 1; b < clusters.size(); ++b) {
        const double distance =
            complete_linkage_distance(features, clusters[a], clusters[b]);

        if (distance < best_distance) {
          best_distance = distance;
          best_a = a;
          best_b = b;
        }
      }
    }

    clusters[best_a].insert(
        clusters[best_a].end(),
        clusters[best_b].begin(),
        clusters[best_b].end()
    );

    std::sort(clusters[best_a].begin(), clusters[best_a].end());
    clusters.erase(clusters.begin() + static_cast<std::ptrdiff_t>(best_b));

    std::sort(
        clusters.begin(),
        clusters.end(),
        [](const std::vector<int>& left,
           const std::vector<int>& right) {
          return left.front() < right.front();
        }
    );

    snapshots[clusters.size()] =
        clusters_to_labels(clusters, n);
  }

  return snapshots;
}

void interval_sample_byte_groups(
    const uint8_t* raw,
    size_t n_rows,
    size_t k_rows,
    int lane_width,
    size_t block_rows,
    std::vector<std::vector<uint8_t>>& byte_groups
) {
  if (
      raw == nullptr ||
      n_rows == 0 ||
      k_rows == 0 ||
      (lane_width != 4 && lane_width != 8)
  ) {
    byte_groups.clear();
    return;
  }

  const size_t width = static_cast<size_t>(lane_width);

  k_rows = std::min(k_rows, n_rows);
  block_rows = std::max<size_t>(1, block_rows);

  if (byte_groups.size() != width) {
    return;
  }

  for (const auto& group : byte_groups) {
    if (group.size() != k_rows) {
      return;
    }
  }

  if (k_rows == n_rows) {
#pragma omp parallel for schedule(static) if(k_rows >= 1000000)
    for (size_t row = 0; row < n_rows; ++row) {
      const size_t base = row * width;

      for (size_t lane = 0; lane < width; ++lane) {
        byte_groups[lane][row] = raw[base + lane];
      }
    }
    return;
  }

  const size_t num_blocks =
      (k_rows + block_rows - 1) / block_rows;

#pragma omp parallel for schedule(static) if(k_rows >= 1000000)
  for (size_t block = 0; block < num_blocks; ++block) {
    const size_t output_begin = block * block_rows;
    const size_t current_length =
        std::min(block_rows, k_rows - output_begin);

    size_t source_begin = 0;

    if (num_blocks == 1) {
      source_begin = (n_rows - current_length) / 2;
    } else {
      const size_t latest_start = n_rows - current_length;
      source_begin =
          (block * latest_start) / (num_blocks - 1);
    }

    for (size_t local_row = 0;
         local_row < current_length;
         ++local_row) {
      const size_t output_row = output_begin + local_row;
      const size_t source_row = source_begin + local_row;
      const size_t base = source_row * width;

      for (size_t lane = 0; lane < width; ++lane) {
        byte_groups[lane][output_row] = raw[base + lane];
      }
    }
  }
}

void set_fallback_result(
    TdtClusterPickResult& out,
    int lane_width,
    double sample_seconds,
    double feature_seconds,
    double hierarchical_seconds,
    double metric_seconds,
    const Clock::time_point& total_start
) {
  ClusterLabels labels(static_cast<size_t>(lane_width), 1);

  out.clusters = labels_to_clusters(labels);
  out.clustering_json = labels_to_clustering_json(labels);
  out.k = 1;
  out.score = -1.0;
  out.sample_seconds = sample_seconds;
  out.feature_seconds = feature_seconds;
  out.hierarchical_seconds = hierarchical_seconds;
  out.metric_seconds = metric_seconds;
  out.cluster_seconds =
      std::chrono::duration<double>(Clock::now() - total_start).count();
}

} // namespace

bool feature_matrix_degenerate(
    const FeatureMatrix& feature_matrix
) {
  if (feature_matrix.size() < 2) {
    return true;
  }

  for (size_t row = 1; row < feature_matrix.size(); ++row) {
    if (feature_matrix[row].size() != feature_matrix[0].size()) {
      return false;
    }

    for (size_t column = 0;
         column < feature_matrix[row].size();
         ++column) {
      if (std::abs(
              feature_matrix[row][column] -
              feature_matrix[0][column]
              ) > 1e-12) {
        return false;
      }
    }
  }

  return true;
}

TdtClusterPickResult pick_clustering(
    const uint8_t* raw,
    size_t num_bytes,
    int lane_width
) {
  const auto total_start = Clock::now();

  TdtClusterPickResult out;

  if (
      raw == nullptr ||
      num_bytes == 0 ||
      (lane_width != 4 && lane_width != 8)
  ) {
    out.metric = "invalid";
    return out;
  }

  const bool use_gap = lane_width == 8;
  out.metric = use_gap ? "gap" : "davies_bouldin";

  constexpr double kSampleFraction = 0.01;
  constexpr size_t kSampleBlockRows = 16384;

  const size_t n_rows =
      num_bytes / static_cast<size_t>(lane_width);

  if (n_rows == 0) {
    out.metric = "invalid";
    return out;
  }

  const size_t k_rows = std::min(
      n_rows,
      std::max(
          size_t{1},
          static_cast<size_t>(
              static_cast<double>(n_rows) * kSampleFraction
              )
              )
  );

  double sample_seconds = 0.0;
  double feature_seconds = 0.0;
  double hierarchical_seconds = 0.0;
  double metric_seconds = 0.0;

  /*
   * Allocate the output buffers before starting the sampling timer.
   * sample_seconds therefore measures only source-row selection,
   * byte-lane extraction, and writes into byte_groups.
   *
   * The allocation is still included in cluster_seconds, which remains
   * the true end-to-end configuration-selection cost.
   */
  std::vector<std::vector<uint8_t>> byte_groups(
      static_cast<size_t>(lane_width),
      std::vector<uint8_t>(k_rows)
  );

  auto stage_start = Clock::now();

  interval_sample_byte_groups(
      raw,
      n_rows,
      k_rows,
      lane_width,
      kSampleBlockRows,
      byte_groups
  );

  sample_seconds =
      std::chrono::duration<double>(
          Clock::now() - stage_start
          ).count();

  if (byte_groups.size() != static_cast<size_t>(lane_width)) {
    out.metric = "invalid";
    set_fallback_result(
        out,
        lane_width,
        sample_seconds,
        0.0,
        0.0,
        0.0,
        total_start
    );
    return out;
  }

  stage_start = Clock::now();

  FeatureMatrix feature_matrix(
      static_cast<size_t>(lane_width)
  );

#pragma omp parallel for schedule(static)
  for (int lane = 0; lane < lane_width; ++lane) {
    const auto& group =
        byte_groups[static_cast<size_t>(lane)];

    if (lane_width == 4) {
      feature_matrix[static_cast<size_t>(lane)] =
          extract_frequency(group);
    } else {
      feature_matrix[static_cast<size_t>(lane)] =
          extract_all_features(group);
    }
  }

  feature_seconds =
      std::chrono::duration<double>(
          Clock::now() - stage_start
          ).count();

  if (
      feature_matrix.size() < 2 ||
      feature_matrix_degenerate(feature_matrix)
  ) {
    set_fallback_result(
        out,
        lane_width,
        sample_seconds,
        feature_seconds,
        0.0,
        0.0,
        total_start
    );
    return out;
  }

  stage_start = Clock::now();

  const std::vector<ClusterLabels> snapshots =
      build_complete_linkage_snapshots(feature_matrix);

  hierarchical_seconds =
      std::chrono::duration<double>(
          Clock::now() - stage_start
          ).count();

  ClusterLabels best_labels;
  double best_score =
      use_gap
          ? -std::numeric_limits<double>::infinity()
          : std::numeric_limits<double>::infinity();

  const int point_count =
      static_cast<int>(feature_matrix.size());

  /*
   * k == point_count is excluded because every point would be a singleton.
   */
  for (int k = 2; k < point_count; ++k) {
    const ClusterLabels& labels =
        snapshots[static_cast<size_t>(k)];

    if (labels.empty()) {
      continue;
    }

    stage_start = Clock::now();

    if (use_gap) {
      const double score =
          compute_gap_statistic(feature_matrix, labels, k);

      metric_seconds +=
          std::chrono::duration<double>(
              Clock::now() - stage_start
              ).count();

      if (std::isfinite(score) && score > best_score) {
        best_score = score;
        best_labels = labels;
      }
    } else {
      const double score =
          davies_bouldin_score(feature_matrix, labels);

      metric_seconds +=
          std::chrono::duration<double>(
              Clock::now() - stage_start
              ).count();

      if (
          std::isfinite(score) &&
          score >= 0.0 &&
          score < best_score
      ) {
        best_score = score;
        best_labels = labels;
      }
    }
  }

  if (best_labels.empty()) {
    set_fallback_result(
        out,
        lane_width,
        sample_seconds,
        feature_seconds,
        hierarchical_seconds,
        metric_seconds,
        total_start
    );
    return out;
  }

  out.clusters = labels_to_clusters(best_labels);
  out.clustering_json =
      labels_to_clustering_json(best_labels);
  out.k = static_cast<int>(out.clusters.size());
  out.score = best_score;

  out.sample_seconds = sample_seconds;
  out.feature_seconds = feature_seconds;
  out.hierarchical_seconds = hierarchical_seconds;
  out.metric_seconds = metric_seconds;
  out.cluster_seconds =
      std::chrono::duration<double>(
          Clock::now() - total_start
          ).count();

  return out;
}
